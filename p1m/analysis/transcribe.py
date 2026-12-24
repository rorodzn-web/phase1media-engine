"""Speech transcription with word-level timestamps.

Backends are pluggable. The default is faster-whisper (MIT, local, CTranslate2). Results are cached per
(file fingerprint, backend, model, options) so re-running analysis never re-transcribes unchanged media.

Normalised transcript format (transcripts/<source>.json):
{
  "source": "<id>", "language": "en", "backend": "faster-whisper", "model": "small.en",
  "duration": 12.3,
  "review": [{"start": 9.1, "end": 9.3, "heard": "deal", "alt": "do", "why": "...", "status": "open"}],
  "segments": [{"id": 0, "start": 0.0, "end": 2.1, "text": "...",
                "words": [{"text": "Hello", "start": 0.0, "end": 0.32, "prob": 0.98}, ...]}]
}
"""
from __future__ import annotations

import difflib
import importlib.util
import os
import re
import tempfile
import wave
from pathlib import Path
from typing import Protocol

from ..util import P1MError, cached_json, ffmpeg_base, fingerprint, params_key, read_json, run


class Transcriber(Protocol):
    name: str
    model: str

    def transcribe(self, wav_path: Path, language: str | None) -> dict: ...


def extract_speech_wav(src: Path, dst: Path) -> Path:
    """16 kHz mono PCM: the input format whisper-family models expect."""
    run(ffmpeg_base() + ["-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(dst)])
    return dst


def read_speech_wav(path: Path):
    """The samples of a file made by `extract_speech_wav`, as whisper wants them (-1..1). Read here, not with
    faster-whisper's decode_audio: that one breaks with newer PyAV versions (Modal, 2026-12-24)."""
    import numpy as np
    with wave.open(str(path), "rb") as w:
        if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, 16000):
            raise P1MError(f"{path} isn't 16 kHz mono 16-bit audio")
        return np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0


class FasterWhisperTranscriber:
    name = "faster-whisper"

    # Whisper tends to "clean up" disfluencies. A disfluent prompt nudges it to keep um/uh so the
    # dialogue analyser can find and cut them.
    VERBATIM_PROMPT = "Umm, so, uh, let me think, like, hmm. Okay, here's what I'm, like, thinking."

    def __init__(self, model: str = "small.en", device: str = "auto", compute_type: str = "default",
                 beam_size: int = 5, vad: bool = True, initial_prompt: str | None = VERBATIM_PROMPT,
                 second_listen: bool = False):
        if importlib.util.find_spec("faster_whisper") is None:
            raise P1MError("faster-whisper is not installed. Run scripts/setup.sh, or import an existing "
                           "transcript with: p1m transcribe <project> --import file.json")
        self.model, self.device, self.compute_type = model, device, compute_type
        self.beam_size, self.vad, self.initial_prompt = beam_size, vad, initial_prompt
        self.second_listen = second_listen
        self._model = None

    def options(self) -> dict:
        return {"model": self.model, "beam": self.beam_size, "vad": self.vad, "prompt": self.initial_prompt,
                "tail_pad": TAIL_PAD, "second_listen": self.second_listen}

    def transcribe(self, wav_path: Path, language: str | None) -> dict:
        from ..env.gpu import ensure_cuda_dlls
        ensure_cuda_dlls()  # Windows: expose torch's bundled cuBLAS/cuDNN to CTranslate2
        from faster_whisper import WhisperModel  # type: ignore
        if self._model is None:
            from ..project import ENGINE_ROOT
            # models live next to the engine (big data drive), not in the user-profile HF cache on C:
            root = os.environ.get("P1M_MODELS_DIR") or str(ENGINE_ROOT / "models")
            self._model = WhisperModel(self.model, device=self.device, compute_type=self.compute_type,
                                       download_root=str(Path(root) / "whisper"))
        import numpy as np
        audio = read_speech_wav(wav_path)
        duration = len(audio) / 16000
        # A clip that stops right on its last word is misheard ("will do" -> "will deal"): the model needs a little
        # silence after the speech (measured 2026-12-19 on three clips).
        audio = np.concatenate([audio, np.zeros(int(TAIL_PAD * 16000), dtype=audio.dtype)])
        out = self._listen(audio, language, duration, self.vad, self.initial_prompt)
        if self.second_listen:
            alt = self._listen(audio, language, duration, False, None)
            out["review"] = review_words(_words(out), _words(alt))
        else:
            out["review"] = review_words(_words(out), None)
        return out

    def _listen(self, audio, language: str | None, duration: float, vad: bool, prompt: str | None) -> dict:
        segments, info = self._model.transcribe(
            audio, language=language, beam_size=self.beam_size, word_timestamps=True,
            vad_filter=vad, initial_prompt=prompt,
            condition_on_previous_text=False,  # reduces hallucinated repeats on retakes
        )
        out = {"language": info.language, "duration": duration, "segments": []}
        for seg in segments:
            out["segments"].append({
                "start": seg.start, "end": seg.end, "text": seg.text,
                "words": [{"text": w.word, "start": w.start, "end": w.end, "prob": w.probability}
                          for w in (seg.words or [])],
            })
        return drop_tail_ghosts(out, duration)


TAIL_PAD = 1.5          # seconds of silence added after the speech before listening
DOUBT_PROB = 0.35       # a word below this is listed for review even when both listens agree
_FILLER = {"um", "umm", "uh", "uhh", "hmm", "like", "so", "er", "ah"}


def drop_tail_ghosts(raw: dict, duration: float) -> dict:
    """Remove what the model invents in the added silence ("Thank you."), and the half word of a clip that was cut
    into the next sentence: a doubtful last word after a full stop in the last half second."""
    segs = []
    for s in raw["segments"]:
        ws = [{**w, "end": min(w["end"], duration)} for w in s["words"] if w["start"] < duration - 0.02]
        if ws or (not s["words"] and s["start"] < duration - 0.02):
            segs.append({**s, "end": min(s["end"], duration), "words": ws,
                         "text": "".join(w["text"] for w in ws) if len(ws) != len(s["words"]) else s["text"]})
    flat = [w for s in segs for w in s["words"]]
    if len(flat) >= 2 and flat[-1]["prob"] < 0.4 and duration - flat[-1]["start"] < 0.5 \
            and re.search(r"[.!?]$", flat[-2]["text"].strip()):
        last = segs[-1]
        last["words"] = last["words"][:-1]
        last["text"] = "".join(w["text"] for w in last["words"])
        segs = [s for s in segs if s["words"]]
    return {**raw, "segments": segs}


def _words(raw: dict) -> list[dict]:
    return [w for s in raw["segments"] for w in s["words"]]


def _bare(t: str) -> str:
    return re.sub(r"[^a-z0-9$%']", "", t.lower())


def review_words(words: list[dict], second: list[dict] | None) -> list[dict]:
    """Words that may be wrong on screen: the two listens disagree, or the model itself was unsure. The editor
    settles every entry (`p1m words <project>`) before the captions are drawn."""
    out: list[dict] = []

    def add(ws, alt, why):
        out.append({"start": round(float(ws[0]["start"]), 3), "end": round(float(ws[-1]["end"]), 3),
                    "heard": " ".join(w["text"].strip() for w in ws), "alt": alt, "why": why, "status": "open"})

    seen: set[int] = set()
    if second is not None:
        a, b = [_bare(w["text"]) for w in words], [_bare(w["text"]) for w in second]
        for op, i0, i1, j0, j1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
            if op == "equal" or re.sub("'", "", "".join(a[i0:i1])) == re.sub("'", "", "".join(b[j0:j1])):
                continue
            if set(a[i0:i1]) <= _FILLER and set(b[j0:j1]) <= _FILLER:
                continue                                      # um / uh: cut or kept by the pacing rules, not a mishearing
            alt = " ".join(w["text"].strip() for w in second[j0:j1])
            if i0 == i1:                                      # only the second listen heard something here
                if not words:
                    continue
                i0, i1 = (i0 - 1, i0) if i0 else (0, 1)
                alt = f"{words[i0]['text'].strip()} {alt}" if j0 else f"{alt} {words[i0]['text'].strip()}"
            seen.update(range(i0, i1))
            add(words[i0:i1], alt, "two listens disagree")
    for i, w in enumerate(words):
        if i not in seen and w["prob"] < DOUBT_PROB:
            add([w], None, f"unsure ({w['prob']:.0%})")
    return sorted(out, key=lambda r: r["start"])


# Whisper tokenises numbers into several "words": "$1" ".2" "million", "1" ",250" "sq", "4" "%". Captions and the
# dialogue analyser must see "$1.2", "1,250", "4%" — otherwise a price reads "$1 .2 million" on screen.
_NUM_CONT = re.compile(r"^(?:[.,]\d+|%)")


def _merge_numeric_fragments(words: list[dict]) -> list[dict]:
    out: list[dict] = []
    for w in words:
        if out and out[-1]["text"][-1:].isdigit() and _NUM_CONT.match(w["text"]):
            p = out[-1]
            out[-1] = {**p, "text": p["text"] + w["text"], "end": max(p["end"], w["end"]),
                       "prob": min(p["prob"], w["prob"])}
        else:
            out.append(w)
    return out


def normalize(raw: dict) -> dict:
    """Accepts faster-whisper / openai-whisper / WhisperX style JSON and returns the engine format."""
    segs = raw.get("segments", [])
    norm = []
    for i, s in enumerate(segs):
        words = []
        for w in s.get("words", []) or []:
            text = (w.get("text") if "text" in w else w.get("word", "")) or ""
            if w.get("start") is None or w.get("end") is None:
                continue  # WhisperX leaves unalignable tokens without times
            text = text.strip()
            if not text:
                continue
            words.append({"text": text, "start": round(float(w["start"]), 3), "end": round(float(w["end"]), 3),
                          "prob": round(float(w.get("prob", w.get("probability", w.get("score", 1.0)))), 3)})
        norm.append({"id": i, "start": round(float(s["start"]), 3), "end": round(float(s["end"]), 3),
                     "text": (s.get("text") or "").strip(), "words": _merge_numeric_fragments(words)})
    out = {"language": raw.get("language"), "duration": raw.get("duration"), "segments": norm}
    if raw.get("review") is not None:
        out["review"] = raw["review"]
    return out


def transcribe_source(src_path: Path, cache_dir: Path, transcriber: Transcriber, language: str | None = "en",
                      force: bool = False) -> tuple[dict, bool]:
    opts = getattr(transcriber, "options", lambda: {})()
    key = params_key(fingerprint(src_path), transcriber.name, transcriber.model, language, opts)
    cache_file = cache_dir / f"transcript_{key}.json"

    def compute() -> dict:
        with tempfile.TemporaryDirectory() as td:
            wav = extract_speech_wav(src_path, Path(td) / "speech.wav")
            raw = transcriber.transcribe(wav, language)
        res = normalize(raw)
        res.update(backend=transcriber.name, model=transcriber.model)
        return res

    return cached_json(cache_file, compute, force)


def import_transcript(path: Path) -> dict:
    res = normalize(read_json(path))
    res.update(backend="imported", model=str(path.name))
    return res


def settle_word(transcript: dict, k: int, text: str | None) -> dict:
    """Settle review entry k: keep what was heard (text None) or write the right words. New words share the time of
    the old ones; the review entry keeps what was decided."""
    tr = {**transcript, "segments": [{**s, "words": [dict(w) for w in s["words"]]} for s in transcript["segments"]],
          "review": [dict(r) for r in transcript.get("review", [])]}
    r = tr["review"][k]
    if text is None:
        r["status"] = "kept"
        return tr
    new = text.split()
    if not new:
        raise P1MError("give the right word(s), or keep the heard one with --keep")
    done = False
    for s in tr["segments"]:
        idx = [i for i, w in enumerate(s["words"]) if r["start"] - 1e-3 <= w["start"] and w["end"] <= r["end"] + 1e-3]
        if not idx:
            continue
        old = s["words"][idx[0]:idx[-1] + 1]
        if done:                                              # a doubt that ran over two segments: written in the first
            repl = []
        elif len(old) == len(new):
            repl = [{**w, "text": t, "prob": 1.0} for w, t in zip(old, new)]
        else:
            a, b = old[0]["start"], old[-1]["end"]
            total = sum(len(t) for t in new)
            repl, at = [], a
            for t in new:
                e = at + (b - a) * len(t) / total
                repl.append({"text": t, "start": round(at, 3), "end": round(e, 3), "prob": 1.0})
                at = e
        s["words"][idx[0]:idx[-1] + 1] = repl
        s["text"] = " ".join(w["text"] for w in s["words"])
        done = True
    if not done:
        raise P1MError(f"no words found at {r['start']:.2f}s")
    r.update(status="fixed", fixed=text)
    return tr


def all_words(transcript: dict) -> list[dict]:
    return [w for s in transcript["segments"] for w in s["words"]]
