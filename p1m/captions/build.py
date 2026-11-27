"""Turn transcript words into timed caption pages that follow the edit (cuts remove their words)."""
from __future__ import annotations

import re

from ..timeline.schema import CaptionItem, CaptionStyle, CaptionWord, Timeline

DEFAULT_EMPHASIS = {"luxury", "price", "priced", "sold", "listed", "million", "free", "new", "now", "exclusive",
                    "never", "best", "secret", "mistake", "stop", "dream", "views", "acres", "pool", "waterfront"}
_NUMERIC = re.compile(r"[$€£]|\d")
# words that belong to the number before them: never leave "$1.2" and "million" on different caption pages
UNIT_WORDS = {"million", "billion", "thousand", "hundred", "k", "m", "percent", "%", "sq", "square", "ft", "feet",
              "foot", "acre", "acres", "bed", "beds", "bedroom", "bedrooms", "bath", "baths", "bathroom", "bathrooms",
              "car", "dollars", "bucks", "units", "doors", "stories", "storey", "minutes", "miles", "years", "days",
              "months", "weeks", "homes", "offers"}
_STRIP = re.compile(r"^[\"'“”‘’(\[]+|[\"'“”‘’)\],.;:]+$")


def display_text(t: str) -> str:
    return _STRIP.sub("", t.strip())


def words_on_timeline(tl: Timeline, transcripts: dict[str, dict]) -> list[dict]:
    out = []
    for clip, cstart in zip(tl.clips, tl.clip_starts()):
        tr = transcripts.get(clip.source)
        if not tr:
            continue
        for seg in tr["segments"]:
            for w in seg["words"]:
                mid = (w["start"] + w["end"]) / 2
                if clip.src_in <= mid < clip.src_out:
                    s = cstart + clip.tau_at(max(w["start"], clip.src_in))   # speed-aware (P4)
                    e = cstart + clip.tau_at(min(w["end"], clip.src_out))
                    out.append({"text": w["text"], "start": round(s, 3), "end": round(max(e, s + 0.04), 3),
                                "source": clip.source, "src_start": w["start"], "src_end": w["end"],
                                "clip": clip.id})
    return out


def is_emphasis(text: str, keywords: set[str]) -> bool:
    t = display_text(text)
    bare = re.sub(r"[^a-z0-9]", "", t.lower())
    return bool(_NUMERIC.search(t)) or bare in keywords or (len(t) > 2 and t.isupper())


def build_items(words: list[dict], style: CaptionStyle, keywords: set[str] | None = None,
                max_gap: float = 0.5, hold: float = 0.25, min_dur: float = 0.35,
                timeline_end: float | None = None) -> list[CaptionItem]:
    keywords = DEFAULT_EMPHASIS if keywords is None else keywords
    max_words = 1 if style.mode == "word" else style.max_words
    pages: list[list[dict]] = []
    cur: list[dict] = []
    for w in words:
        txt = display_text(w["text"])
        if not txt:
            continue
        chars = sum(len(display_text(x["text"])) + 1 for x in cur) + len(txt)
        full = bool(cur) and (len(cur) >= max_words or chars > style.max_chars)
        hard = bool(cur) and (w["start"] - cur[-1]["end"] > max_gap or
                              w.get("source") != cur[-1].get("source") or
                              w.get("src_start", w["start"]) - cur[-1].get("src_end", cur[-1]["end"]) > 0.6 or
                              bool(re.search(r"[.!?,;:]$", cur[-1]["text"].strip())))
        if full and not hard and len(cur) > 1 and max_words > 1 \
                and _NUMERIC.search(display_text(cur[-1]["text"])) and txt.lower() in UNIT_WORDS:
            pages.append(cur[:-1])  # carry the number over so it stays with its unit
            cur = cur[-1:]
        elif full or hard:
            pages.append(cur)
            cur = []
        cur.append(w)
        if style.end_page_on_emphasis and is_emphasis(w["text"], keywords) and not _NUMERIC.search(txt):
            # (numbers excluded: "$1.2" must stay with "million")
            pages.append(cur)  # the keyword is the payoff line of its page
            cur = []
    if cur:
        pages.append(cur)
    items: list[CaptionItem] = []
    for i, pg in enumerate(pages):
        start = pg[0]["start"]
        nxt = pages[i + 1][0]["start"] if i + 1 < len(pages) else (timeline_end or pg[-1]["end"] + hold)
        end = min(max(pg[-1]["end"] + hold, start + min_dur), nxt)
        if timeline_end is not None:
            end = min(end, timeline_end)
        if end - start < 0.05:
            continue
        cw = [CaptionWord(text=display_text(w["text"]), start=w["start"], end=w["end"],
                          emphasis=is_emphasis(w["text"], keywords)) for w in pg]
        items.append(CaptionItem(id=f"cap{i:03d}", start=round(start, 3), end=round(end, 3), words=cw))
    return items


def rebuild_captions(tl: Timeline, transcripts: dict[str, dict], keywords: set[str] | None = None) -> Timeline:
    words = words_on_timeline(tl, transcripts)
    data = tl.model_dump()
    data["captions"]["items"] = [it.model_dump() for it in
                                 build_items(words, tl.captions.style, keywords, timeline_end=tl.duration)]
    return Timeline.model_validate(data)


# ------------------------------------------------------------------ sidecar caption exports
def _ts(t: float, sep: str) -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def to_srt(items: list[CaptionItem]) -> str:
    return "\n".join(f"{i}\n{_ts(it.start, ',')} --> {_ts(it.end, ',')}\n{' '.join(w.text for w in it.words)}\n"
                     for i, it in enumerate(items, 1))


def to_vtt(items: list[CaptionItem]) -> str:
    return "WEBVTT\n\n" + "\n".join(f"{_ts(it.start, '.')} --> {_ts(it.end, '.')}\n"
                                    f"{' '.join(w.text for w in it.words)}\n" for it in items)
