"""Dialogue intelligence: pauses, filler words, stutters, repeated takes and suggested keep-ranges.

Rule for every cut here: nothing is removed unless the speaker says it again. Lists ("You've got radio. You've got
newspaper."), corrected numbers, refrains and chants stay in; what only might be a retake is reported, not cut.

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
# Words that carry no content of their own: losing only these in a cut loses nothing. No negations and no numbers.
FUNCTION_WORDS = set("""a an the this that these those and or but so then than as if of to in on at by for from with into
about i you he she it we they me him her us them my your his its our their i'm you're he's she's it's we're they're
i've you've we've they've i'll you'll he'll she'll it'll we'll they'll i'd you'd he'd she'd we'd they'd that's there's
there here who which what when where how is are was were be been being am do does did have has had can could will would
should shall may might just really like well okay ok now yeah right uh""".split())
# For a FINISHED sentence even "he"/"she" or "to"/"from" is content; only these may go missing.
LIGHT_WORDS = set("a an the this that just really like so and but well okay ok now yeah right uh".split())
NEGATIONS = {"no", "not", "never", "none", "nothing", "without", "cannot"}
EMPHASIS = {"very", "really", "so", "many", "much", "way", "far", "long", "big", "more", "super", "no", "never", "yeah",
            "yes", "now", "that", "had", "go", "bye", "ha", "wow", "wait", "please"}      # said twice on purpose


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
    """A word said twice by accident ("the the house", "this, this podcast"). Chants and emphasis stay: "go, go, go",
    "very very", "20 20", and any content word with a comma or full stop in between."""
    toks = [norm_token(w["text"]) for w in words]
    res = []
    for i in range(len(toks) - 1):
        t, raw = toks[i], words[i]["text"].strip()
        if not t or t != toks[i + 1] or t in EMPHASIS or any(c.isdigit() for c in t) or raw[-1] in ".!?":
            continue
        chant = t in (toks[i - 1] if i else "", toks[i + 2] if i + 2 < len(toks) else "")       # three or more in a row
        if t in FUNCTION_WORDS or (raw[-1].isalnum() and not chant):
            res.append({"word_indices": [i], "text": words[i]["text"], "start": words[i]["start"],
                        "end": words[i]["end"]})
    return res


def find_pauses(words: list[dict], min_pause: float = 0.35) -> list[dict]:
    return [{"after_word": i, "start": a["end"], "end": b["start"], "duration": round(b["start"] - a["end"], 3)}
            for i, (a, b) in enumerate(zip(words, words[1:])) if b["start"] - a["end"] >= min_pause]


# A finished sentence said again is cut only after a real pause and when it is long enough to be a second take:
# "That's right. That's right." and "Do it. Do it." are the speaker's rhythm.
RETAKE_PAUSE, RETAKE_WORDS = 1.0, 6
EXPAND = {"i'm": "i am", "you're": "you are", "he's": "he is", "she's": "she is", "it's": "it is", "we're": "we are",
          "they're": "they are", "that's": "that is", "there's": "there is", "i've": "i have", "you've": "you have",
          "we've": "we have", "they've": "they have", "i'll": "i will", "you'll": "you will", "we'll": "we will"}


def _lost(a: list[str], b: list[str], light: set[str] = FUNCTION_WORDS) -> list[str]:
    """Content words of `a` that are not said in `b`, in order: what the viewer would never hear if `a` was cut."""
    keep = {k for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()
            for k in range(m.a, m.a + m.size)}
    return [t for k, t in enumerate(a) if k not in keep and t not in light]


def _find_takes(words: list[dict], sents: list[list[int]], lookahead: int, threshold: float) -> tuple[list, list]:
    toks = [[norm_token(words[i]["text"]) for i in s] for s in sents]
    toks = [[x for t in ts if t and t not in FILLERS_HIGH for x in EXPAND.get(t, t).split()] for ts in toks]
    # "So this home is..." restarted as "This home is listed..." - leading discourse words don't count
    for ts in toks:
        while len(ts) > 1 and ts[0] in DISCOURSE_LEAD:
            ts.pop(0)

    def unfinished(s: list[int]) -> bool:
        """Broken off: no full stop, trailing dash or dots, or it stops on a filler or a word like "the"."""
        raw = words[s[-1]]["text"].strip()
        last = norm_token(raw)
        return (not SENTENCE_END.search(raw) or raw.endswith(("..", "-.", "\u2014."))
                or last in FILLERS_HIGH or last in {"a", "an", "the", "and", "or", "of", "my", "your", "our", "their"})

    cut, maybe = [], []
    for i in range(len(sents)):
        a = toks[i]
        if len(a) < 2:
            continue
        for j in range(i + 1, min(len(sents), i + 1 + lookahead)):
            b = toks[j]
            if len(b) < 2:
                continue
            ratio = SequenceMatcher(None, a, b, autojunk=False).ratio()
            prefix = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            head = SequenceMatcher(None, a, b[:len(a) + 1], autojunk=False).ratio()
            lost = _lost(a, b)
            pause = max(words[sents[k + 1][0]]["start"] - words[sents[k][-1]]["end"] for k in range(i, j))
            false_start = len(a) <= len(b) and prefix >= max(2, round(0.8 * len(a)))
            broken = unfinished(sents[i])
            row = {"sentence": i, "superseded_by": j, "similarity": round(ratio, 3),
                   "kind": "false-start" if broken else "repeat", "pause": round(pause, 2),
                   "start": words[sents[i][0]]["start"], "end": words[sents[i][-1]]["end"],
                   "text": " ".join(words[k]["text"] for k in sents[i]),
                   "again": " ".join(words[k]["text"] for k in sents[j])}
            if broken and not lost and (false_start or (len(a) >= 3 and head >= 0.7)):
                cut.append(row)
                break
            same = not _lost(a, b, LIGHT_WORDS) and not any(t in NEGATIONS or t.endswith("n't") for t in _lost(b, a, set()))
            if ratio >= 0.8 and same and len(a) >= RETAKE_WORDS and pause >= RETAKE_PAUSE:
                cut.append(row)
                break
            if (ratio >= threshold or false_start) and (broken or (pause >= 0.6 and len(a) >= 4)):
                maybe.append({**row, "only_here": lost})
                break
    # a refrain is not a retake: a finished sentence goes only when everything between the two takes
    # goes as well or is itself part of the second take (a whole passage said again)
    while True:
        gone = {r["sentence"] for r in cut} | {r["superseded_by"] for r in cut}
        stay = [r for r in cut if r["kind"] == "repeat"
                and any(k not in gone for k in range(r["sentence"] + 1, r["superseded_by"]))]
        if not stay:
            break
        cut = [r for r in cut if r not in stay]
        maybe += [{**r, "only_here": []} for r in stay]
    return cut, sorted(maybe, key=lambda r: r["sentence"])


def find_retakes(words: list[dict], sents: list[list[int]], lookahead: int = 3,
                 threshold: float = 0.6) -> list[dict]:
    """Takes that are safe to cut, the LAST one is kept: a broken-off start that is said again, or a whole sentence
    repeated after a pause. Never one whose words (a list item, a number, a "not") aren't in the later take."""
    return _find_takes(words, sents, lookahead, threshold)[0]


def possible_retakes(words: list[dict], sents: list[list[int]], lookahead: int = 3,
                     threshold: float = 0.6) -> list[dict]:
    """Similar sentences that stay in the cut: someone has to listen and decide. `only_here` = words only said there."""
    return _find_takes(words, sents, lookahead, threshold)[1]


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
        "possible_retakes": possible_retakes(words, sents),
        "untranscribed_sounds": untranscribed_sounds(words, audio_db),
        "dropped_words": {str(k): v for k, v in sorted(drop.items())},
        "keep_ranges": ranges,
        "kept_duration": round(kept_dur, 3),
        "source_speech_span": round(words[-1]["end"] - words[0]["start"], 3) if words else 0.0,
    }


def cut_lines(report: dict) -> list[str]:
    """What the first cut removed and what it left for a person to decide, one readable line each."""
    out = [f"CUT  {r['start']:.2f}-{r['end']:.2f}s  \"{r['text']}\"  (said again: \"{r['again']}\")"
           for r in report.get("retakes", []) if "again" in r
           and any(v.startswith("retake") for v in report.get("dropped_words", {}).values())]
    drop = [v for v in report.get("dropped_words", {}).values() if not v.startswith("retake")]
    if drop:
        out.append(f"CUT  {len(drop)} filler or stutter word(s)")
    for r in report.get("possible_retakes", []):
        only = f"; only said there: {', '.join(r['only_here'])}" if r["only_here"] else ""
        out.append(f"KEPT {r['start']:.2f}-{r['end']:.2f}s  \"{r['text']}\"  maybe a retake of \"{r['again']}\" "
                   f"(pause {r['pause']:.1f} s{only})")
    return out
