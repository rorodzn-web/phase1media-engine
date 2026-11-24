"""Dialogue intelligence: pauses, filler words, stutters, repeated takes and suggested keep-ranges.

All times are SOURCE times (seconds in the original clip)."""
from __future__ import annotations

import re
from difflib import SequenceMatcher

import numpy as np

FILLERS_HIGH = {"um", "umm", "uh", "uhh", "uhm", "erm", "er", "ah", "ahh", "hmm", "mm", "mhm"}
FILLERS_LOW_1 = {"like", "basically", "literally", "actually", "so"}
FILLERS_LOW_2 = {("you", "know"), ("i", "mean"), ("kind", "of"), ("sort", "of")}
SENTENCE_END = re.compile(r"[.!?]$")
DISCOURSE_LEAD = {"so", "and", "but", "okay", "ok", "alright", "well", "now", "yeah", "right"}


def norm_token(t: str) -> str:
    return re.sub(r"[^a-z0-9$%']+", "", t.lower())


def sentences(words: list[dict], pause_split: float = 0.8) -> list[list[int]]:
    """Group word indices into sentences using punctuation and long pauses."""
    out, cur = [], []
    for i, w in enumerate(words):
        if cur and w["start"] - words[cur[-1]]["end"] >= pause_split:
            out.append(cur)
            cur = []
        cur.append(i)
        if SENTENCE_END.search(w["text"]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def find_fillers(words: list[dict]) -> list[dict]:
    res = []
    toks = [norm_token(w["text"]) for w in words]
    for i, t in enumerate(toks):
        if t in FILLERS_HIGH:
            res.append({"word_indices": [i], "text": words[i]["text"], "start": words[i]["start"],
                        "end": words[i]["end"], "confidence": "high"})
        elif t in FILLERS_LOW_1:
            res.append({"word_indices": [i], "text": words[i]["text"], "start": words[i]["start"],
                        "end": words[i]["end"], "confidence": "low"})
        if i + 1 < len(toks) and (t, toks[i + 1]) in FILLERS_LOW_2:
            res.append({"word_indices": [i, i + 1], "text": f"{words[i]['text']} {words[i + 1]['text']}",
                        "start": words[i]["start"], "end": words[i + 1]["end"], "confidence": "low"})
    return res


def find_stutters(words: list[dict]) -> list[dict]:
    toks = [norm_token(w["text"]) for w in words]
    res = []
    for i in range(len(toks) - 1):
        if toks[i] and toks[i] == toks[i + 1] and toks[i] not in ("that", "had", "very"):
            res.append({"word_indices": [i], "text": words[i]["text"], "start": words[i]["start"],
                        "end": words[i]["end"]})
    return res


def find_pauses(words: list[dict], min_pause: float = 0.35) -> list[dict]:
    return [{"after_word": i, "start": a["end"], "end": b["start"], "duration": round(b["start"] - a["end"], 3)}
            for i, (a, b) in enumerate(zip(words, words[1:])) if b["start"] - a["end"] >= min_pause]


def find_retakes(words: list[dict], sents: list[list[int]], lookahead: int = 3,
                 threshold: float = 0.6) -> list[dict]:
    """A sentence is a superseded take if a later nearby sentence repeats it (similar text) or completes it
    (false start: the earlier one is a prefix of the later one). Convention: the LAST take is kept."""
    toks = [[norm_token(words[i]["text"]) for i in s] for s in sents]
    toks = [[t for t in ts if t and t not in FILLERS_HIGH] for ts in toks]
    # "So this home is..." restarted as "This home is listed..." - leading discourse words don't count
    for ts in toks:
        while len(ts) > 1 and ts[0] in DISCOURSE_LEAD:
            ts.pop(0)
    res = []
    for i in range(len(sents)):
        a = toks[i]
        if len(a) < 2:
            continue
        for j in range(i + 1, min(len(sents), i + 1 + lookahead)):
            b = toks[j]
            if len(b) < 2:
                continue
            ratio = SequenceMatcher(None, a, b).ratio()
            # leading run of identical tokens: "the house is" vs "the house is listed at ..."
            prefix = 0
            for x, y in zip(a, b):
                if x != y:
                    break
                prefix += 1
            false_start = len(a) <= len(b) and prefix >= max(2, round(0.8 * len(a)))
            if ratio >= threshold or false_start:
                res.append({"sentence": i, "superseded_by": j, "similarity": round(ratio, 3),
                            "kind": "false-start" if false_start and ratio < threshold else "repeat",
                            "start": words[sents[i][0]]["start"], "end": words[sents[i][-1]]["end"],
                            "text": " ".join(words[k]["text"] for k in sents[i])})
                break
    return res


def untranscribed_sounds(words: list[dict], audio_db: np.ndarray | None, hop_s: float = 0.02,
                         min_dur: float = 0.2, speech_db: float | None = None) -> list[dict]:
    """Voiced regions inside word gaps (often fillers that the ASR dropped, breaths or mouth noises)."""
    if audio_db is None or len(audio_db) == 0 or not words:
        return []
    speech_db = speech_db if speech_db is not None else float(np.percentile(audio_db, 75)) - 12.0
    out = []
    for a, b in zip(words, words[1:]):
        s, e = int((a["end"] + 0.05) / hop_s), int((b["start"] - 0.05) / hop_s)
        if e - s <= 0:
            continue
        seg = audio_db[s:e] > speech_db
        if seg.sum() * hop_s >= min_dur:
            out.append({"start": round(a["end"], 3), "end": round(b["start"], 3),
                        "voiced_seconds": round(float(seg.sum() * hop_s), 3)})
    return out


def keep_ranges(words: list[dict], drop: set[int], max_gap: float = 0.45, pad_in: float = 0.08,
                pad_out: float = 0.12, source_duration: float | None = None) -> list[dict]:
    """Turn kept words into contiguous source ranges. A new range starts whenever dropped words or a gap
    longer than `max_gap` sit between kept words; pads never overlap neighbouring speech."""
    kept = [i for i in range(len(words)) if i not in drop]
    if not kept:
        return []
    groups, cur = [], [kept[0]]
    for prev, i in zip(kept, kept[1:]):
        contiguous = (i == prev + 1)
        if contiguous and words[i]["start"] - words[prev]["end"] <= max_gap:
            cur.append(i)
        else:
            groups.append(cur)
            cur = [i]
    groups.append(cur)
    ranges = []
    for g in groups:
        first, last = g[0], g[-1]
        lo_limit = words[first - 1]["end"] if first > 0 else 0.0
        hi_limit = words[last + 1]["start"] if last + 1 < len(words) else (source_duration or words[last]["end"] + 1)
        start = max(words[first]["start"] - pad_in, (lo_limit + words[first]["start"]) / 2 if first > 0 else 0.0)
        end = min(words[last]["end"] + pad_out, (words[last]["end"] + hi_limit) / 2 if last + 1 < len(words)
                  else hi_limit)
        ranges.append({"start": round(start, 3), "end": round(end, 3), "words": [first, last]})
    return ranges


def analyze_dialogue(transcript: dict, audio_db: np.ndarray | None = None, *, cut_fillers: bool = True,
                     cut_low_conf_fillers: bool = False, cut_retakes: bool = True, max_gap: float = 0.45,
                     source_duration: float | None = None) -> dict:
    words = [w for s in transcript["segments"] for w in s["words"]]
    sents = sentences(words)
    fillers = find_fillers(words)
    stutters = find_stutters(words)
    retakes = find_retakes(words, sents)
    drop: dict[int, str] = {}
    if cut_fillers:
        for f in fillers:
            if f["confidence"] == "high" or cut_low_conf_fillers:
                for i in f["word_indices"]:
                    drop[i] = f"filler:{f['text']}"
        for s in stutters:
            for i in s["word_indices"]:
                drop[i] = "stutter"
    if cut_retakes:
        for r in retakes:
            for i in sents[r["sentence"]]:
                drop[i] = f"retake(superseded by sentence {r['superseded_by']})"
    ranges = keep_ranges(words, set(drop), max_gap=max_gap, source_duration=source_duration)
    kept_dur = sum(r["end"] - r["start"] for r in ranges)
    return {
        "word_count": len(words),
        "sentences": [{"index": i, "start": words[s[0]]["start"], "end": words[s[-1]]["end"],
                       "text": " ".join(words[k]["text"] for k in s)} for i, s in enumerate(sents)],
        "pauses": find_pauses(words),
        "fillers": fillers, "stutters": stutters, "retakes": retakes,
        "untranscribed_sounds": untranscribed_sounds(words, audio_db),
        "dropped_words": {str(k): v for k, v in sorted(drop.items())},
        "keep_ranges": ranges,
        "kept_duration": round(kept_dur, 3),
        "source_speech_span": round(words[-1]["end"] - words[0]["start"], 3) if words else 0.0,
    }
