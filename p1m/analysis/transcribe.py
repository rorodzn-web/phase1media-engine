"""Speech transcription with word-level timestamps.

Backends are pluggable. The default is faster-whisper (MIT, local, CTranslate2). Results are cached per
(file fingerprint, backend, model, options) so re-running analysis never re-transcribes unchanged media.

Normalised transcript format (transcripts/<source>.json):
{
  "source": "<id>", "language": "en", "backend": "faster-whisper", "model": "small.en",
  "duration": 12.3,
  "segments": [{"id": 0, "start": 0.0, "end": 2.1, "text": "...",
                "words": [{"text": "Hello", "start": 0.0, "end": 0.32, "prob": 0.98}, ...]}]
}
"""
from __future__ import annotations

import importlib.util
import os
import re
import tempfile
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


class FasterWhisperTranscriber:
    name = "faster-whisper"

    # Whisper tends to "clean up" disfluencies. A disfluent prompt nudges it to keep um/uh so the
    # dialogue analyser can find and cut them.
    VERBATIM_PROMPT = "Umm, so, uh, let me think, like, hmm. Okay, here's what I'm, like, thinking."

    def __init__(self, model: str = "small.en", device: str = "auto", compute_type: str = "default",
                 beam_size: int = 5, vad: bool = True, initial_prompt: str | None = VERBATIM_PROMPT):
        if importlib.util.find_spec("faster_whisper") is None:
            raise P1MError("faster-whisper is not installed. Run scripts/setup.sh, or import an existing "
                           "transcript with: p1m transcribe <project> --import file.json")
        self.model, self.device, self.compute_type = model, device, compute_type
        self.beam_size, self.vad, self.initial_prompt = beam_size, vad, initial_prompt
        self._model = None

    def options(self) -> dict:
        return {"model": self.model, "beam": self.beam_size, "vad": self.vad, "prompt": self.initial_prompt}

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
        segments, info = self._model.transcribe(
            str(wav_path), language=language, beam_size=self.beam_size, word_timestamps=True,
            vad_filter=self.vad, initial_prompt=self.initial_prompt,
            condition_on_previous_text=False,  # reduces hallucinated repeats on retakes
        )
        out = {"language": info.language, "duration": info.duration, "segments": []}
        for seg in segments:
            out["segments"].append({
                "start": seg.start, "end": seg.end, "text": seg.text,
                "words": [{"text": w.word, "start": w.start, "end": w.end, "prob": w.probability}
                          for w in (seg.words or [])],
            })
        return out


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
    return {"language": raw.get("language"), "duration": raw.get("duration"), "segments": norm}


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


def all_words(transcript: dict) -> list[dict]:
    return [w for s in transcript["segments"] for w in s["words"]]
