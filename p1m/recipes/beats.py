"""Beat sheet: the editorial judgement of an edit (which words are heroes, how words group into lines), kept
separate from the mechanics (how a hero looks and moves), which live in the caption/style recipes.

In a job, Claude writes the beat sheet from the transcript (premium-reel §0: one row per phrase) and passes it
with `p1m recipe --beats beats.json`. Without one, `auto_beats` picks heroes heuristically - good enough for
preview loops and a first draft, never a substitute for reading the transcript.

beats.json
{"heroes": [{"word": 3, "text": "EYES", "until": 4.1, "width": 0.56, "accent": true, "hold": false}, ...],
 "lines": [[0, 1, 2], [4, 5, 6], ...],          # optional; default = auto grouping of the non-hero words
 "extra": {...}}                                # style-specific (e.g. Page Cuts sections)
`until` is a timeline time (or omit it: next phrase boundary); `word` is the index into ctx.words."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .context import Ctx

# Light / Balanced / Energetic (Step 4 "Intensity") -> premium-reel modes D / B / A
INTENSITY = {
    "light": {"mode": "D", "hero_gap": 4.5, "punch": 1.06, "transition": 0.4, "tap_db": -16.0, "impact_db": -22.0,
              "line_words": 3, "whoosh_db": -19.0, "effects_per_10s": 1.0},
    "balanced": {"mode": "B", "hero_gap": 2.8, "punch": 1.10, "transition": 0.3, "tap_db": -12.0, "impact_db": -18.0,
                 "line_words": 3, "whoosh_db": -15.0, "effects_per_10s": 2.0},
    "energetic": {"mode": "A", "hero_gap": 1.8, "punch": 1.15, "transition": 0.22, "tap_db": -12.0,
                  "impact_db": -16.0, "line_words": 2, "whoosh_db": -13.0, "effects_per_10s": 3.5},
}

STOP = set("""a an the and or but if so to of in on at for with from by as is are was were be been being am i you he
she it we they me him her us them my your his its our their this that these those there here what which who whom
whose when where why how not no yes do does did done have has had just very really also too then than now gonna
wanna gotta like um uh okay ok yeah oh well let lets let's im i'm you're we're they're it's that's don't can't
won't isn't aren't didn't doesn't i'll you'll we'll i've you've can will would should could may might must say
said get got one two going go""".split())


def clean(text: str) -> str:
    """Strip punctuation but keep what belongs to the word: $9,997 / 4.5 / 100% / don't."""
    t = re.sub(r"[^\w'%$&,.\-]", "", text)
    t = re.sub(r"(?<!\d)[,.]|[,.](?!\d)", "", t)
    return t.strip("'-")


@dataclass
class Hero:
    word: int
    text: str
    until: float
    width: float = 0.8
    accent: bool = True
    hold: bool = False


@dataclass
class Beats:
    heroes: list[Hero]
    lines: list[list[int]]
    extra: dict = field(default_factory=dict)

    def hero_at(self, i: int) -> Hero | None:
        return next((h for h in self.heroes if h.word == i), None)


def _phrase_ends(ctx: Ctx) -> set[int]:
    """Indices of words that end a phrase: punctuation, or a pause >= 0.35 s, or a cut right after."""
    out = set()
    W = ctx.words
    for i, w in enumerate(W):
        nxt = W[i + 1]["start"] if i + 1 < len(W) else ctx.end
        if w.get("stop") or re.search(r"[.,!?;:]$", w["text"]) or nxt - w["end"] >= 0.35 or any(w["end"] <= c <= nxt for c in ctx.cuts):
            out.add(i)
    return out


phrase_ends = _phrase_ends          # public name for style modules


def _width_for(text: str) -> float:
    n = len(text)
    return 0.46 if n <= 3 else 0.56 if n <= 4 else 0.66 if n <= 6 else 0.80 if n <= 9 else 0.90


def auto_beats(ctx: Ctx, intensity: str = "balanced") -> Beats:
    cfg = INTENSITY[intensity]
    W = ctx.words
    ends = _phrase_ends(ctx)
    cands = []
    for i, w in enumerate(W):
        c = clean(w["text"])
        if len(c) < 3 or c.lower() in STOP:
            continue
        score = len(c) + (4 if i in ends else 0) + (3 if re.search(r"\d", c) else 0) + (2 if c[:1].isupper() else 0)
        cands.append((score, i))
    chosen: list[int] = []
    for score, i in sorted(cands, reverse=True):
        t = W[i]["start"]
        if t < 0.15 or t > ctx.end - 0.6:
            continue
        same = [j for j in chosen if clean(W[j]["text"]).lower() == clean(W[i]["text"]).lower()]
        if all(abs(t - W[j]["start"]) >= cfg["hero_gap"] for j in chosen) and \
                all(abs(t - W[j]["start"]) >= 8.0 for j in same):     # don't repeat a hero word within 8 s
            chosen.append(i)
    chosen.sort()
    heroes = []
    for k, i in enumerate(chosen):
        nxt_hero = W[chosen[k + 1]]["start"] - 0.06 if k + 1 < len(chosen) else ctx.end
        # hold to the end of the phrase, 0.9-2.2 s, never into the next hero
        j = i
        while j + 1 < len(W) and j not in ends:
            j += 1
        until = min(max(W[j]["end"] + 0.25, W[i]["start"] + 0.9), W[i]["start"] + 2.2, nxt_hero)
        text = clean(W[i]["text"]).upper()
        heroes.append(Hero(word=i, text=text, until=round(until, 3), width=_width_for(text), accent=(k % 2 == 0)))
    if heroes:
        heroes[-1].accent = True                                      # land the last idea in the accent colour
    return Beats(heroes=heroes, lines=auto_lines(ctx, {h.word for h in heroes}, cfg["line_words"]))


def auto_lines(ctx: Ctx, skip: set[int], max_words: int = 3) -> list[list[int]]:
    """Group the non-hero words into lines of <= max_words, breaking at phrase ends, cuts and hero words."""
    ends = _phrase_ends(ctx)
    lines, cur = [], []
    for i in range(len(ctx.words)):
        if i in skip:
            if cur:
                lines.append(cur)
            cur = []
            continue
        cur.append(i)
        if i in ends or len(cur) >= max_words:
            lines.append(cur)
            cur = []
    if cur:
        lines.append(cur)
    return lines


def line_end(ctx: Ctx, line: list[int], beats: Beats) -> float:
    """A line stays until the next line or hero starts (minus a 20 ms gap), at most 1.2 s after its last word."""
    last = line[-1]
    nxt = [ctx.T(j) for j in range(last + 1, len(ctx.words))][:1]
    lim = nxt[0] - 0.02 if nxt else ctx.end
    return round(min(lim, ctx.E(last) + 1.2, ctx.end), 3)


def load_beats(ctx: Ctx, data: dict | None, intensity: str = "balanced") -> Beats:
    if not data:
        return auto_beats(ctx, intensity)
    heroes = []
    for h in data.get("heroes", []):
        i = int(h["word"])
        text = h.get("text") or clean(ctx.words[i]["text"]).upper()
        until = float(h["until"]) if h.get("until") is not None else min(ctx.T(i) + 1.6, ctx.end)
        heroes.append(Hero(word=i, text=text, until=until, width=float(h.get("width", _width_for(text))),
                           accent=bool(h.get("accent", True)), hold=bool(h.get("hold", False))))
    lines = data.get("lines") or auto_lines(ctx, {h.word for h in heroes}, INTENSITY[intensity]["line_words"])
    return Beats(heroes=heroes, lines=[list(map(int, ln)) for ln in lines], extra=data.get("extra", {}))


def to_json(b: Beats) -> dict:
    return {"heroes": [h.__dict__ for h in b.heroes], "lines": b.lines, "extra": b.extra}
