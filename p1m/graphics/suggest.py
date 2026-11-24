"""Context-aware graphics: propose registry effects from what is actually SAID (timeline words), never invent.

Each suggestion carries the evidence (words + times), a confidence and whether it is safe to auto-apply:
  auto=True   numbers stated in the dialogue -> data graphics (counter, percentage, price, property stats)
              hook keyword -> text behind subject (only when the source has a subject track)
  auto=False  needs a human or more data: feature callouts (need a point track), media cards (need owner
              B-roll), locations (proper nouns may be mis-heard)
Spacing: at most one major graphic at a time; suggestions overlapping existing graphics are dropped."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..captions.build import words_on_timeline
from ..timeline.schema import Timeline

SMALL = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
         "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
         "hundred": 100}
MULT = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9}
COUNT_NOUNS = {"followers", "follower", "subscribers", "views", "clients", "homes", "families", "listings", "deals",
               "transactions", "people", "buyers", "sellers", "reviews"}
PRICE_CUES = {"listed", "list", "price", "priced", "asking", "sold", "offer", "offered", "for", "at", "under", "budget"}
FEATURES = {"kitchen", "island", "pool", "fireplace", "patio", "deck", "backyard", "garage", "staircase", "view", "views",
            "porch", "primary", "suite", "closet", "shower", "bathtub", "countertops", "cabinets", "windows", "lake", "dock"}
GROWTH = {"grow", "grew", "growing", "growth", "brand", "built", "build", "building", "scale", "scaled"}


@dataclass
class Suggestion:
    effect: str
    params: dict
    start: float
    end: float
    evidence: str
    confidence: float
    auto: bool
    reason: str
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return self.__dict__.copy()


def _clean(t: str) -> str:
    return re.sub(r"[^\w$%.,'-]", "", t.lower()).strip(".,")


def parse_number(tokens: list[str]) -> tuple[float, int] | None:
    """Parse a number starting at tokens[0]: '6,000' | '$1.2' 'million' | '74%' | 'four' | 'five' 'million'.
    Returns (value, tokens consumed) or None."""
    if not tokens:
        return None
    t0 = _clean(tokens[0]).lstrip("$")
    val, used = None, 1
    m = re.fullmatch(r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)(%|k|m)?", t0)
    if m:
        val = float(m.group(1).replace(",", ""))
        if m.group(2) in ("k", "m"):
            val *= MULT[m.group(2)]
    elif t0 in SMALL:
        val = float(SMALL[t0])
    if val is None:
        return None
    if len(tokens) > 1 and _clean(tokens[1]) in MULT:
        val *= MULT[_clean(tokens[1])]
        used = 2
    return val, used


def suggest(tl: Timeline, transcripts: dict[str, dict], has_track: bool = False, broll: list[dict] | None = None,
            max_gap: float = 0.4) -> list[Suggestion]:
    words = words_on_timeline(tl, transcripts)
    toks = [w["text"] for w in words]
    out: list[Suggestion] = []
    i = 0
    while i < len(words):
        num = parse_number(toks[i:i + 2])
        if not num:
            i += 1
            continue
        val, used = num
        nxt = [_clean(t) for t in toks[i + used:i + used + 3]]
        prev = [_clean(t) for t in toks[max(0, i - 3):i]]
        raw = toks[i]
        w0, w1 = words[i], words[min(len(words) - 1, i + used - 1)]
        ev = " ".join(toks[max(0, i - 3):i + used + 3])
        span_end = min(tl.duration, w1["end"] + 2.5)
        start = max(0.0, w0["start"] - 0.15)
        if "%" in raw or (nxt and nxt[0] in ("percent", "%")):
            out.append(Suggestion("percentage", {"start": start, "end": span_end, "value": val}, start, span_end, ev, 0.9,
                                  True, f"speaker states {val:g}%"))
        elif "$" in raw or (prev and prev[-1] in PRICE_CUES and val >= 50000):
            out.append(Suggestion("price_display", {"start": start, "end": span_end, "price": val}, start, span_end, ev,
                                  0.85 if "$" in raw else 0.6, "$" in raw, f"speaker states a price of ${val:,.0f}"))
        elif nxt and nxt[0] in COUNT_NOUNS:
            p = {"start": start, "end": span_end, "value_to": val, "label": nxt[0]}
            icon = "users" if nxt[0] in ("followers", "follower", "subscribers", "people", "clients", "families") else "home"
            p["icon"] = icon
            out.append(Suggestion("counter_pill", p, start, span_end, ev, 0.9, True, f"speaker states {val:,.0f} {nxt[0]}"))
            sent = {_clean(t) for t in toks[max(0, i - 8):i + 6]}
            if sent & GROWTH:
                out.append(Suggestion("neon_arc", {"start": start, "end": span_end, "progress": 0.85, "y": 0.3,
                                                   "layer": "behind_subject" if has_track else "foreground"},
                                      start, span_end, ev, 0.6, has_track, "growth context next to the count",
                                      notes=[] if has_track else ["no subject track: arc would sit in front of the face"]))
        elif nxt and (nxt[0].startswith("bedroom") or nxt[0].startswith("bed") or nxt[0].startswith("bath")
                      or nxt[:2] == ["square", "feet"] or nxt[0] in ("sq", "sqft")):
            pass  # handled by the property-stats pass below (groups beds/baths/sqft said close together)
        i += used
    out += _property_stats(words, toks, tl)
    out += _features(words, toks)
    if broll:
        out += _growth_cards(words, toks, broll, tl)
    return _space(out, tl)


def _property_stats(words, toks, tl) -> list[Suggestion]:
    found: dict[str, tuple[float, dict]] = {}
    for i in range(len(words)):
        num = parse_number(toks[i:i + 2])
        if not num:
            continue
        val, used = num
        nxt = [_clean(t) for t in toks[i + used:i + used + 2]]
        key = None
        if nxt and nxt[0].startswith("bed"):
            key = "beds"
        elif nxt and nxt[0].startswith("bath"):
            key = "baths"
        elif nxt[:2] == ["square", "feet"] or (nxt and nxt[0] in ("sq", "sqft", "square-foot")):
            key = "sqft"
        if key and key not in found:
            found[key] = (val, words[i])
    if not found:
        return []
    t0 = min(w["start"] for _, w in found.values()) - 0.1
    t1 = min(tl.duration, max(w["end"] for _, w in found.values()) + 2.5)
    params = {"start": max(0.0, t0), "end": t1, **{k: v for k, (v, _) in found.items()}}
    ev = ", ".join(f"{k}={v:g}@{w['start']:.2f}s" for k, (v, w) in found.items())
    return [Suggestion("property_stats", params, max(0.0, t0), t1, ev, 0.9, True, "listing facts stated in the dialogue")]


def _features(words, toks) -> list[Suggestion]:
    out = []
    for i, t in enumerate(toks):
        c = _clean(t)
        if c in FEATURES:
            w = words[i]
            out.append(Suggestion("feature_callout", {"start": w["start"], "end": w["end"] + 2.5, "text": t.strip(".,!?")},
                                  w["start"], w["end"] + 2.5, " ".join(toks[max(0, i - 3):i + 3]), 0.5, False,
                                  f"speaker names a feature: '{c}'",
                                  notes=["needs the feature's position: p1m track-point <project> <source> <id> "
                                         "--t ... --x ... --y ..., then params target='point:<id>'"]))
    return out


def _growth_cards(words, toks, broll, tl) -> list[Suggestion]:
    for i, t in enumerate(toks):
        if _clean(t) in GROWTH:
            w = words[i]
            e = min(tl.duration, w["end"] + 2.5)
            return [Suggestion("card_stack", {"start": w["start"], "end": e, "srcs": broll[:3]}, w["start"], e,
                               " ".join(toks[max(0, i - 3):i + 3]), 0.6, False, "speaker talks about growth / their work",
                               notes=["uses the owner-supplied B-roll listed in the project"])]
    return []


MIN_SHOW = 1.2  # seconds a data graphic needs to be read


def _space(sugs: list[Suggestion], tl: Timeline) -> list[Suggestion]:
    """One major graphic at a time, in speaking order: when two overlap, the earlier one hands off to the next
    (trimmed to end where the next begins) if it still gets MIN_SHOW seconds; otherwise the lower-confidence one is
    dropped. Never collides with graphics already in the timeline. Companions (arc with its counter) ride along."""
    existing = [(g.start, g.end) for g in tl.graphics]
    companions = [s for s in sugs if s.effect == "neon_arc"]
    majors = sorted([s for s in sugs if s.effect != "neon_arc"], key=lambda s: (s.start, -s.confidence))
    out: list[Suggestion] = []
    for s in majors:
        if any(a < s.end and b > s.start for a, b in existing):
            continue
        if out and out[-1].end > s.start:
            prev = out[-1]
            if s.start - prev.start < MIN_SHOW - 1e-6 and s.end - (prev.start + MIN_SHOW) >= MIN_SHOW:
                # said in one breath: let the first graphic be read, then bring the next one in
                s.start = s.params["start"] = round(prev.start + MIN_SHOW, 3)
                s.notes.append(f"delayed so {prev.effect} stays readable")
            if s.start - prev.start >= MIN_SHOW - 1e-6:
                prev.end = round(s.start - 0.05, 3)
                prev.params["end"] = prev.end
                prev.notes.append(f"trimmed to hand off to {s.effect}")
            elif s.confidence > prev.confidence:
                out[-1] = s
                continue
            else:
                continue
        out.append(s)
    for c in companions:
        host = next((o for o in out if o.effect == "counter_pill" and abs(o.start - c.start) < 0.01), None)
        if host:
            c.end = c.params["end"] = host.end
            out.append(c)
    return sorted(out, key=lambda s: s.start)
