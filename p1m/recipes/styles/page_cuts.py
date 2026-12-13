"""Page Cuts = Gold Page Cutaway (skill gold-page-cutaway), the owner-approved EyeFly edit (v12, 2026-11-30) as a
reusable style. Two alternating worlds:

- On the speaker: honey-gold League Spartan heroes behind the head (white for names / non-payoff words), white
  Poppins micro words building at the chest, an optional small white support line above the head and a minimal
  gold numbered list (01-04) - the `gold_heroes` caption preset plus the tiers below. Camera punches on heroes.
- On the page: a full-frame light paper texture (library/textures/paper_light.jpg) whooshes in from the right over
  every jump cut, carries the sentence as ink (#141414) and deep-gold (#E0A21C -> #B97409) type with one simple
  build diagram (steps, pulse dot, bars, hub), then slides out left; the last page may hold to the end.

Everything is in `after` (pages sit over the captions): plate captions spoken during a page are removed (words) or
trimmed to the page start (lines/heroes held into it), exactly as the approved plan never drew plate type under a
page; their taps go too and the page words get their own (-14 dB). Heroes under a page are dropped from the beat
sheet so the camera does not punch invisibly under paper. With pages present, transition effects are skipped (the
page wipe is this style's only transition; ctx.notes says so).

Beat sheet extras (all optional; times are timeline seconds, word = index into ctx.words)
---------------------------------------------------------------------------------------
beats.extra["pages"] = [                      # omit -> auto pages over the jump cuts (see auto_pages)
  {"start": 2.38, "end": 5.22,                # page starts sliding in / is fully gone
   "hold": false,                             # true: no slide-out, holds to `end` (default ctx.end) - the finale
   "lead": 0.18,                              # page words start >= start + lead (never before the page lands)
   "why": "how to build a successful coaching practice",
   "blocks": [                                # omit -> auto layout of the words spoken in [start, end)
     {"type": "line", "words": [7, 8, 9, 10], "y": 0.165, "size": 0.062, "weight": 500},
     {"type": "hero", "word": 11, "text": "BUILD", "y": 0.257, "width": 0.80, "gold": false, "impact": true,
      "enter": "zoom_through"},               # enter: zoom_through|rise|drop|slide_left|slide_right|stretch|mv dict
     {"type": "hero", "words": [130, 131, 132], ...},     # multi-word hero (text defaults to the spoken words)
     {"type": "mark", "text": "?", "on": 50, "y": 0.69, "size": 0.42, "opacity": 0.12},   # faint giant glyph
     {"type": "steps", "on": 11, "arrow": 13, "gold": 15},                 # 3 rising blocks + arrow + gold top
     {"type": "pulse", "on": 43, "rings": [43, 44, 45], "y": 0.62},        # you-are-here dot + pulse rings
     {"type": "bars", "bars": [{"label": [95, 96], "y": 0.52, "width": 0.52},
                               {"label": [97, 98], "y": 0.65, "width": 0.76, "gold": true}]},
     {"type": "hub", "labels": ["BUSINESS", "HEALTH", "RELATIONSHIP", "PARENTING"], "pop": 125, "lines": 129,
      "centre": 130, "y": 0.665}]}]           # labels: spoken words (strings or word indices)
  Every block takes "until" (leave before the page does, e.g. a page with two screens) and "exit": "hold".
beats.extra["support"] = [{"words": [0, 1, 2], "until": 2.38, "tap": false}, ...]  # small white line above the
                                              # head (Poppins 500); the words leave the chest lines
beats.extra["list"] = [{"word": 99, "until": 25.84}, ...]   # gold 01, 02, ... above the support line from word's
                                              # onset (the spoken list items are ordinary heroes)
The support/list tiers belong to the `gold_heroes` captions; with another caption choice they are skipped (noted).

Auto pages (no beats.extra["pages"]): one page over every jump cut (starting on the cut, like PG2/PG4), 2.8-4.3 s
(target 3.5 s), ending just before the next spoken word after the best pause; >= 2.4 s of speaker between pages
(closer cuts extend the previous page); plate stretches longer than 6.9 s get an extra page at a pause (the opening
one by ~2.4 s, the hook rule); a page that would leave < 2.4 s of speaker at the end holds to the end. Auto pages lay
the spoken words out as ink lines + 1-4 heroes (last per screen in deep gold), and draw a diagram only when a word
names one (build/grow -> steps, here/now -> pulse dot); bars and hubs need an editor (beats). A single uncut take
gets no pages (noted).

Plate (16:9 sources): `make_plate(project, source)` writes projects/<p>/plates/<source>_vplate.mp4 (face-tracked
760/1080-height crop, headroom extended upward without AI). A job runs it BEFORE the edit when ctx.notes says the
plate step is needed:
    from p1m.recipes.styles.page_cuts import make_plate
    plate = make_plate("my-job")                 # needs `p1m analyze` on the 16:9 source (face track)
    # then: p1m init my-job-plate; p1m ingest my-job-plate <plate>; transcribe; analyze; plan; p1m recipe ...
"""
from __future__ import annotations

import re
from pathlib import Path

from ...project import LIBRARY_ROOT
from .. import captions as cap
from .. import kit
from ..beats import INTENSITY, STOP, Beats, clean
from ..context import Ctx
from ..effects import TRANSITIONS
from .base import Selection, StyleSpec

# ------------------------------------------------------------------ approved v12 tokens
PAPER = str((LIBRARY_ROOT / "textures" / "paper_light.jpg").resolve())   # == projects/eyefly-reel/assets copy
WHOOSH = str(kit.REAL / "swoosh_air_qubodup.mp3")                          # peak at 0.10 s
DEEP_GOLD = {"colors": ["#E0A21C", "#B97409"], "angle": 90}
INK = "#141414"
SH_PAPER = {"x": 0, "y": 4, "blur": 14, "color": "rgba(0,0,0,0.14)"}
OUT = kit.mv("slide_left", 0.12, "in_expo", dist=0.14)                    # page type leaves with the page
FADE_OUT = kit.mv("fade", 0.1, "in_cubic")
PAGE_ENTERS = {"zoom_through": kit.mv("zoom_through", 0.2), "rise": kit.mv("rise", 0.18, dist=0.06),
               "drop": kit.mv("drop", 0.18, dist=0.06), "slide_left": kit.mv("slide_left", 0.18, dist=0.1),
               "slide_right": kit.mv("slide_right", 0.18, dist=0.1), "stretch": kit.mv("stretch", 0.2)}
TAP_PAGE, WHOOSH_DB, IMPACT_PAGE = -14.0, -15.0, -20.0
TOP_Y, SUPPORT_GAP, NUMBER_GAP = 0.165, 0.076, 0.053
PAGE_MIN, PAGE_TARGET, PAGE_MAX, PLATE_MIN, PLATE_MAX = 2.8, 3.5, 4.3, 2.4, 6.9

STEP_WORDS = {"build", "building", "built", "grow", "growing", "growth", "scale", "scaling", "climb", "climbing",
              "step", "steps", "level", "levels"}
HERE_WORDS = {"here", "now", "today"}


# =================================================================== helpers
def _onset(ctx: Ctx, i: int, floor: float) -> float:
    return max(ctx.T(i), floor)


def _move(m) -> dict:
    if isinstance(m, dict):
        return m
    return PAGE_ENTERS[m or "zoom_through"]


def _ptext(ctx: Ctx, words: list[int]) -> str:
    return " ".join(clean(ctx.words[i]["text"]) for i in words).upper().replace(",", "").strip(".,")


def _pspan(text, size, font, weight, color=None, grad=None, shadow=True) -> dict:
    sp = {"text": text, "font": font, "weight": weight, "size": size, "tracking": -0.02}
    if shadow:
        sp["shadow"] = SH_PAPER
    if grad:
        sp["gradient"] = grad
    else:
        sp["color"] = color
    return sp


def ptext(ctx: Ctx, text, start, end, x, y, size, *, font=kit.HERO_F, weight=900, gold=False, color=INK, z=12,
          enter=None, exit=OUT, opacity=1.0, shadow=True, why="page word") -> dict:
    """Ink / deep-gold type on the paper (faint paper shadow, z above the page)."""
    return kit.element(ctx, "text", start, end, why, layer="foreground", z=z, x=round(x, 4), y=round(y, 4),
                       opacity=opacity,
                       props={"spans": [_pspan(text, size, font, weight, None if gold else color,
                                               DEEP_GOLD if gold else None, shadow)],
                              "align": "center", "line_height": 1.25},
                       enter=enter or kit.mv("blur", 0.12, blur=14), exit=exit)


def pword(ctx: Ctx, text, start, end, y, width, *, gold=False, enter=None, size=None, impact=False, x=0.5,
          exit=OUT) -> dict:
    """Page hero: League Spartan 900 caps fitted to `width`, ink or deep gold (v12 `pword`)."""
    e = ptext(ctx, text, start, end, x, y, size or kit.fit(text, width), gold=gold,
              enter=enter or kit.mv("zoom_through", 0.2), exit=exit, why=f"page: {text}")
    if impact:
        e["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": IMPACT_PAGE}]
    return e


def pline(ctx: Ctx, idx: list[int], y, size, end, floor, *, weight=500, exit=OUT, tap=TAP_PAGE,
          why="page: small ink words") -> list[dict]:
    """Spoken words on one centred ink line, each on its own onset (never before the page lands: `floor`)."""
    texts = [ctx.words[i]["text"] for i in idx]
    t0s = [_onset(ctx, i, floor) for i in idx]
    sp = kit.text_w(" ", size, kit.MICRO_F, weight)
    ws = [kit.text_w(t, size, kit.MICRO_F, weight) for t in texts]
    total = sum(ws) + sp * (len(ws) - 1)
    k = min(1.0, 0.92 / total) if total > 0 else 1.0
    size, ws, sp = size * k, [w * k for w in ws], sp * k
    x = 0.5 - (sum(ws) + sp * (len(ws) - 1)) / 2
    out = []
    for t, t0, wd in zip(texts, t0s, ws):
        out.append(ptext(ctx, t, max(0.0, t0 - 0.02), end, x + wd / 2, y, size, font=kit.MICRO_F, weight=weight,
                         exit=exit, why=f"{why}: '{t}' on its onset"))
        x += wd + sp
    if tap is not None:
        ctx.taps.extend((t0, tap) for t0 in t0s)
    return out


def rect(ctx: Ctx, t0, t1, x, y, w, h, why, *, grad=None, enter=None, z=11) -> dict:
    st = {"gradient": {"colors": grad["colors"], "angle": 180}} if grad else {
        "fill": INK, "shadow": {"x": 0, "y": 10, "blur": 24, "color": "rgba(0,0,0,0.18)"}}
    return kit.element(ctx, "shape", t0, t1, why, layer="foreground", z=z, x=x, y=round(y, 4), width=w, height=h,
                       props={"kind": "rect"}, style=st, enter=enter or kit.mv("wipe_up", 0.2, "out_expo"),
                       exit=FADE_OUT)


# =================================================================== page placement
def _gap_before(ctx: Ctx, j: int) -> float:
    return ctx.T(j) - ctx.E(j - 1) if j > 0 else ctx.T(j)


def _pause_score(ctx: Ctx, j: int) -> float:
    """How good a place word j's onset is to start / end a page: a pause or punctuation before it."""
    s = min(_gap_before(ctx, j), 0.6)
    if j > 0 and re.search(r"[.,!?;:]$", ctx.words[j - 1]["text"]):
        s += 0.3
    return s


def _prefer_pauses(ctx: Ctx, cands: list[int]) -> list[int]:
    """Phrase starts (a pause >= 80 ms or punctuation before the word) when there are any, else every word."""
    good = [j for j in cands if _gap_before(ctx, j) >= 0.08 or
            (j > 0 and re.search(r"[.,!?;:]$", ctx.words[j - 1]["text"]))]
    return good or cands


def _end_after(ctx: Ctx, start: float) -> tuple[float, bool]:
    """Page end for a page starting at `start`: just before the next spoken word after the best pause in
    [start + 2.8, start + 4.3] (closest to 3.5 s). Returns (end, hold)."""
    cands = _prefer_pauses(ctx, [j for j, w in enumerate(ctx.words)
                                 if PAGE_MIN <= w["start"] - 0.02 - start <= PAGE_MAX])
    if not cands:
        if ctx.end - start <= PAGE_MAX + PLATE_MIN or not any(w["start"] > start + PAGE_MAX for w in ctx.words):
            return ctx.end, True
        return round(start + PAGE_TARGET, 3), False
    j = max(cands, key=lambda j: (_pause_score(ctx, j) - 0.15 * abs(ctx.T(j) - 0.02 - start - PAGE_TARGET), -j))
    end = round(ctx.T(j) - 0.02, 3)
    if ctx.end - end < PLATE_MIN:
        return ctx.end, True
    return end, False


def _start_near(ctx: Ctx, target: float, lo: float, hi: float) -> float | None:
    """Best word onset to start a page near `target` inside [lo, hi] (a pause / punctuation before it)."""
    cands = _prefer_pauses(ctx, [j for j, w in enumerate(ctx.words) if lo <= w["start"] <= hi])
    if not cands:
        return None
    j = max(cands, key=lambda j: (_pause_score(ctx, j) - 0.15 * abs(ctx.T(j) - target), -abs(ctx.T(j) - target)))
    return ctx.T(j)


def auto_pages(ctx: Ctx) -> list[dict]:
    if not ctx.cuts:
        return []
    pages: list[dict] = []
    for c in sorted(ctx.cuts):
        if c >= ctx.end - 0.2:
            continue
        if pages and pages[-1]["start"] <= c < pages[-1]["end"]:
            continue                                           # already under the previous page
        if pages and c - pages[-1]["end"] < PLATE_MIN:         # too little speaker in between: extend that page
            prev = pages[-1]
            end, hold = _end_after(ctx, c - PAGE_MIN + 0.8)
            prev.update(end=max(end, round(c + 0.8, 3)), hold=hold)
            prev["why"] += f" + covers the cut at {c:.2f}s"
            continue
        end, hold = _end_after(ctx, c)
        pages.append({"start": c, "end": end, "hold": hold, "why": f"covers the jump cut at {c:.2f}s"})
    # fill plate stretches longer than 6.9 s (and give the hook its first page by ~2.4 s)
    filled, rounds = True, 0
    while filled and rounds < 50:
        filled, rounds = False, rounds + 1
        edges = [0.0] + [x for p in pages for x in (p["start"], p["end"])] + [ctx.end]
        for a, b in zip(edges[0::2], edges[1::2]):
            if b - a <= PLATE_MAX:
                continue
            last = b >= ctx.end - 1e-6
            n = 1
            while (b - a - n * PAGE_TARGET) / (n + 1 if not last else n) > PLATE_MAX:
                n += 1
            stretch = (b - a - n * PAGE_TARGET) / (n + 1 if not last else n)
            target = 2.4 if a == 0.0 else a + stretch
            lo = a + PLATE_MIN if a > 0 else 2.0
            hi = min(b - PLATE_MIN - PAGE_MIN, target + 1.2) if not last else b - PAGE_MIN
            s = _start_near(ctx, target, lo, hi)
            if s is None:
                continue
            end, hold = _end_after(ctx, s)
            if not last:                                       # never run into the next page
                hold, end = False, round(min(end, b - PLATE_MIN), 3)
                if end - s < 2.0:
                    continue
            pages.append({"start": s, "end": end, "hold": hold,
                          "why": "hook: first page by ~2.4 s" if a == 0.0 else "speaker stretch > 6.9 s"})
            pages.sort(key=lambda p: p["start"])
            filled = True
            break
    for p in pages:
        if not any(p["start"] <= w["start"] < p["end"] for w in ctx.words):
            p["why"] += " (no speech under it)"
    return pages


# =================================================================== auto page layout
def _content(ctx: Ctx, i: int) -> bool:
    c = clean(ctx.words[i]["text"])
    return len(c) >= 3 and c.lower() not in STOP


def _hero_width(text: str) -> float:
    n = len(text)
    return 0.58 if n <= 4 else 0.76 if n <= 7 else 0.84 if n <= 9 else 0.88


def _auto_blocks(ctx: Ctx, idx: list[int]) -> list[dict]:
    if not idx:
        return []
    low = {i: clean(ctx.words[i]["text"]).lower() for i in idx}
    diagram = None
    trig = next((i for i in idx if low[i] in STEP_WORDS), None)
    if trig is not None:
        diagram = {"type": "steps", "on": trig}
    else:
        trig = next((i for i in idx if low[i] in HERE_WORDS), None)
        if trig is not None:
            diagram = {"type": "pulse", "on": trig, "rings": [j for j in idx if j >= trig][:3]}
    bottom = 0.58                                   # type stays in the upper bands (v12: <= 0.56)
    cands = sorted((i for i in idx if _content(ctx, i) or i == trig),
                   key=lambda i: -(len(clean(ctx.words[i]["text"])) + (3 if re.search(r"\d", ctx.words[i]["text"])
                                                                        else 0) + (6 if i == trig else 0)))
    n_h = max(1, min(4, round(len(idx) / 4))) if cands else 0
    heroes = set(cands[:n_h])
    # rows in spoken order: runs of small words (<= 5 per line) and single heroes
    rows, cur = [], []
    for i in idx:
        if i in heroes:
            if cur:
                rows.append(("line", cur))
                cur = []
            rows.append(("hero", [i]))
        else:
            cur.append(i)
            if len(cur) >= 5 or re.search(r"[.,!?;:]$", ctx.words[i]["text"]):
                rows.append(("line", cur))
                cur = []
    if cur:
        rows.append(("line", cur))
    hpx = ctx.width / ctx.height
    screens, scr, y = [], [], None
    for kind, ws in rows:
        if kind == "hero":
            text = clean(ctx.words[ws[0]]["text"]).upper()
            width = _hero_width(text)
            size = min(kit.fit(text, width), 0.30)
            h = size * 0.7 * hpx                       # cap height
            row = {"type": "hero", "word": ws[0], "text": text, "size": size}
        else:
            first = not scr
            small = len(ws) <= 2 and not first
            size, weight = (0.075, 700) if small else (0.062, 500)
            h = size * 1.25 * hpx
            row = {"type": "line", "words": ws, "size": size, "weight": weight}
        if y is None:
            y = TOP_Y - h / 2
        if scr and y + h > bottom:                      # page is full: next screen restarts at the top
            screens.append(scr)
            scr, y = [], TOP_Y - h / 2
            if row["type"] == "line" and row["weight"] == 700:
                row.update(size=0.062, weight=500)
                h = 0.062 * 1.25 * hpx
                y = TOP_Y - h / 2
        row["y"] = round(y + h / 2, 4)
        scr.append(row)
        y += h + 0.016                                  # v12 rows: 0.078-0.105 apart
    if scr:
        screens.append(scr)
    blocks, n_enter = [], 0
    enters = list(PAGE_ENTERS)
    for k, scr in enumerate(screens):
        until = None
        if k + 1 < len(screens):
            nxt = screens[k + 1][0]
            until = round(ctx.T(nxt.get("word", (nxt.get("words") or [0])[0])) - 0.06, 3)
        hs = [r for r in scr if r["type"] == "hero"]
        for r in scr:
            if until is not None:
                r["until"] = until
            if r["type"] == "hero":
                r["gold"] = r is hs[-1]
                r["impact"] = r is hs[0]
                r["enter"] = enters[n_enter % len(enters)]
                n_enter += 1
            blocks.append(r)
        scr_words = [i for r in scr for i in (r.get("words") or [r.get("word")])]
        if diagram and diagram["on"] in scr_words:
            d = dict(diagram)
            if until is not None:
                d["until"] = until
            if d["type"] == "steps":
                after = [i for i in scr_words if i > d["on"]]
                d["arrow"] = after[1] if len(after) > 1 else (after[0] if after else None)
                gold = [r["word"] for r in hs if r["gold"] and r["word"] > d["on"]]
                d["gold"] = gold[0] if gold else None
            blocks.append(d)
        if any(ctx.words[i]["text"].endswith("?") for i in scr_words) and not (diagram and diagram["on"] in scr_words):
            q = next(i for i in scr_words if ctx.words[i]["text"].endswith("?"))
            blocks.append({"type": "mark", "text": "?", "on": q, "y": 0.69, "size": 0.42, "opacity": 0.12,
                           **({"until": until} if until is not None else {})})
    return blocks


# =================================================================== drawing one page
def _draw_page(ctx: Ctx, pg: dict) -> None:
    t0, t1 = round(float(pg["start"]), 3), round(float(pg.get("end", ctx.end)), 3)
    hold = bool(pg.get("hold", False))
    if hold and "end" not in pg:
        t1 = ctx.end
    why = pg.get("why") or "page cutaway"
    lead = float(pg.get("lead", 0.18))
    floor = round(t0 + lead, 3)
    # the page itself: x 1.5 -> 0.5 in 0.2 s out_expo, 0.5 -> -0.5 in the last 0.18 s in_expo (v12 `page`)
    keys = [{"t": 0, "x": 1.5, "easing": "out_expo"}, {"t": 0.2, "x": 0.5}]
    if not hold:
        keys += [{"t": round(t1 - t0 - 0.18, 3), "x": 0.5, "easing": "in_expo"}, {"t": round(t1 - t0, 3), "x": -0.5}]
    kit.element(ctx, "media", t0, t1, f"cutaway page: {why}", layer="foreground", z=10, x=0.5, y=0.5, width=1.0,
                height=1.0, props={"src": PAPER, "kind": "image", "fit": "cover", "radius": 0},
                style={"shadow": {"x": 0, "y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}}, enter=kit.NONE,
                exit=kit.NONE, keyframes=keys)
    ctx.S("add_sfx", f"whoosh: page in ({why})", path=WHOOSH, at=round(max(0.0, t0 - 0.08), 3), gain_db=WHOOSH_DB,
          tag="whoosh")
    if not hold:
        ctx.S("add_sfx", f"whoosh: page out ({why})", path=WHOOSH, at=round(t1 - 0.18, 3), gain_db=WHOOSH_DB,
              tag="whoosh")
    pe = round(t1 - 0.16, 3) if not hold else t1
    blocks = pg.get("blocks")
    if blocks is None:
        blocks = _auto_blocks(ctx, [w["i"] for w in ctx.words if t0 <= w["start"] < t1])
    for b in blocks:
        _BLOCKS[b["type"]](ctx, b, floor, pe, hold)


def _until(b, pe) -> float:
    return round(min(float(b["until"]), pe), 3) if b.get("until") is not None else pe


def _exit(b, hold) -> dict:
    return kit.NONE if hold or b.get("exit") == "hold" else OUT


def _b_line(ctx, b, floor, pe, hold):
    pline(ctx, b["words"], b.get("y", TOP_Y), b.get("size", 0.062), _until(b, pe), floor,
          weight=b.get("weight", 500), exit=_exit(b, hold), why=b.get("why", "page: small ink words"))


def _b_hero(ctx, b, floor, pe, hold):
    ws = b.get("words") or [b["word"]]
    text = b.get("text") or _ptext(ctx, ws)
    start = max(ctx.T(ws[0]) - 0.04, floor)
    pword(ctx, text, start, _until(b, pe), b.get("y", 0.26), b.get("width", _hero_width(text)),
          gold=b.get("gold", False), enter=_move(b.get("enter")), size=b.get("size"), impact=b.get("impact", False),
          x=b.get("x", 0.5), exit=_exit(b, hold))


def _b_mark(ctx, b, floor, pe, hold):
    t = max(ctx.T(b["on"]), floor)
    ptext(ctx, b.get("text", "?"), t, _until(b, pe), 0.5, b.get("y", 0.69), b.get("size", 0.42), z=11,
          opacity=b.get("opacity", 0.12), shadow=False, enter=kit.mv("zoom_through", 0.24), exit=_exit(b, hold),
          why=f"page: big faint '{b.get('text', '?')}'")


def _b_steps(ctx, b, floor, pe, hold):
    """Three ink blocks rise on the word that names the growth, an arrow climbs them, the top turns deep gold."""
    end = _until(b, pe)
    base, bw = b.get("y", 0.79), 0.2
    t_on = max(ctx.T(b["on"]), floor)
    for i, (x, h) in enumerate(((0.28, 0.07), (0.5, 0.125), (0.72, 0.18))):
        rect(ctx, t_on + i * 0.12, end, x, base - h / 2, bw, h, f"diagram step {i + 1} rises (build)")
    t_gold = ctx.T(b["gold"]) - 0.02 if b.get("gold") is not None else t_on + 0.6
    if t_gold < end - 0.15:
        rect(ctx, max(t_gold, floor), end, 0.72, base - 0.09, bw, 0.18, "diagram: top step turns gold",
             grad=DEEP_GOLD, enter=kit.mv("wipe_up", 0.18, "out_expo"))
    t_arrow = ctx.T(b["arrow"]) - 0.02 if b.get("arrow") is not None else t_on + 0.3
    if t_arrow < end - 0.15:
        kit.element(ctx, "line", max(t_arrow, floor), end, "diagram: arrow climbs the steps", layer="foreground",
                    z=13, x=0.14, y=round(base - 0.078, 4),
                    props={"points": [[0, 0], [0.24, -0.066], [0.46, -0.146], [0.72, -0.226]], "arrow": True},
                    style={"color": INK, "width": 9, "cap": "round"}, enter=kit.mv("draw", 0.42, "in_out_cubic"),
                    exit=FADE_OUT)


def _b_pulse(ctx, b, floor, pe, hold):
    """You-are-here: a deep-gold dot lands on the word, ink rings pulse out of it (scale 1 -> 4.2, fade)."""
    end = _until(b, pe)
    y = b.get("y", 0.62)
    kit.element(ctx, "shape", max(ctx.T(b["on"]), floor), end, "diagram: you-are-here dot", layer="foreground", z=12,
                x=0.5, y=y, width=0.07, height=round(0.07 * ctx.width / ctx.height, 4), props={"kind": "circle"},
                style={"gradient": {"colors": DEEP_GOLD["colors"], "angle": 180}},
                enter=kit.mv("pop", 0.2, "out_back"), exit=FADE_OUT)
    for k, i in enumerate(b.get("rings") or [b["on"]]):
        t = max(ctx.T(i) + 0.05, floor)
        if t >= end - 0.12:
            break
        kit.element(ctx, "shape", t, min(t + 0.9, end), f"diagram: pulse ring {k + 1}", layer="foreground", z=11,
                    x=0.5, y=y, width=0.1, height=round(0.1 * ctx.width / ctx.height, 4), props={"kind": "ring"},
                    style={"stroke": {"width": 5, "color": INK}}, enter=kit.mv("fade", 0.06), exit=FADE_OUT,
                    keyframes=[{"t": 0, "scale": 1.0, "opacity": 0.9, "easing": "out_cubic"},
                               {"t": 0.85, "scale": 4.2, "opacity": 0.0}])


def _b_bars(ctx, b, floor, pe, hold):
    """Comparison: each spoken label slides in, its bar wipes right on the label's last word (no numbers)."""
    end = _until(b, pe)
    lx = b.get("x", 0.12)
    for k, bar in enumerate(b["bars"]):
        ws = bar["label"]
        label = bar.get("text") or _ptext(ctx, ws)
        sz = bar.get("size", 0.068)
        lw = kit.text_w(label, sz, kit.HERO_F, 900)
        y = bar.get("y", 0.52 + 0.13 * k)
        ptext(ctx, label, max(ctx.T(ws[0]) - 0.04, floor - 0.02), end, lx + lw / 2, y, sz,
              enter=kit.mv("slide_right", 0.16, dist=0.08), exit=_exit(b, hold), why=f"page: bar label {label}")
        bw = bar.get("width", 0.52 + 0.24 * k)
        st = {"gradient": {"colors": DEEP_GOLD["colors"], "angle": 90}} if bar.get("gold") else {"fill": INK}
        kit.element(ctx, "shape", max(ctx.T(ws[-1]) - 0.02, floor), end, f"diagram: bar for {label} grows",
                    layer="foreground", z=11, x=lx + bw / 2, y=round(y + 0.055, 4), width=bw, height=0.04,
                    props={"kind": "rect"}, style=st, enter=kit.mv("wipe_right", 0.36, "out_cubic"), exit=FADE_OUT)


def _b_hub(ctx, b, floor, pe, hold):
    """Connection: spoken labels pop as satellites, lines draw into a deep-gold centre that pops with a pulse."""
    end = _until(b, pe)
    fin = _exit(b, hold) if not hold else kit.NONE
    cx, cy = b.get("x", 0.5), b.get("y", 0.665)
    labels = [lab if isinstance(lab, str) else _ptext(ctx, [lab]) for lab in b["labels"]]
    if len(labels) == 4:
        pos = [(0.24, cy - 0.105), (0.76, cy - 0.105), (0.24, cy + 0.11), (0.76, cy + 0.11)]
    else:
        import math
        pos = [(cx + 0.27 * math.cos(2 * math.pi * k / len(labels) - math.pi / 2),
                cy + 0.12 * math.sin(2 * math.pi * k / len(labels) - math.pi / 2)) for k in range(len(labels))]
    t_pop = max(ctx.T(b["pop"]), floor)
    t_lines = max(ctx.T(b.get("lines", b["pop"])), floor)
    for k, (lab, (x, y)) in enumerate(zip(labels, pos)):
        ptext(ctx, lab, t_pop + k * 0.15, end, x, y, b.get("size", 0.056), z=13,
              enter=kit.mv("pop", 0.18, "out_back"), exit=fin, why=f"hub satellite: {lab}")
        dx, dy = cx - x, (cy - y) * ctx.height / ctx.width                              # line offsets are in frame-WIDTH units
        sx, sy = x + dx * 0.36, y + (cy - y) * 0.36
        kit.element(ctx, "line", t_lines + k * 0.06, end, f"hub line {lab} -> centre", layer="foreground", z=12,
                    x=round(sx, 4), y=round(sy, 4),
                    props={"points": [[0, 0], [round(dx * 0.42, 4), round(dy * 0.42, 4)]]},
                    style={"color": INK, "width": 7, "cap": "round"}, enter=kit.mv("draw", 0.3, "in_out_cubic"),
                    exit=fin)
    t_c = max(ctx.T(b.get("centre", b["pop"])) - 0.02, floor)
    kit.element(ctx, "shape", t_c, end, "hub centre: deep-gold circle", layer="foreground", z=13, x=cx, y=cy,
                width=0.18, height=round(0.18 * ctx.width / ctx.height, 4), props={"kind": "circle"},
                style={"gradient": {"colors": DEEP_GOLD["colors"], "angle": 180},
                       "shadow": {"x": 0, "y": 10, "blur": 30, "color": "rgba(185,116,9,0.35)"}},
                enter=kit.mv("pop", 0.24, "out_back"), exit=fin)
    kit.element(ctx, "shape", t_c + 0.12, end, "hub centre pulse ring", layer="foreground", z=12, x=cx, y=cy,
                width=0.18, height=round(0.18 * ctx.width / ctx.height, 4), props={"kind": "ring"},
                style={"stroke": {"width": 5, "color": "#B97409"}}, enter=kit.mv("fade", 0.06), exit=fin,
                keyframes=[{"t": 0, "scale": 1.0, "opacity": 0.9, "easing": "out_cubic"},
                           {"t": 1.0, "scale": 2.4, "opacity": 0.0}])


_BLOCKS = {"line": _b_line, "hero": _b_hero, "mark": _b_mark, "steps": _b_steps, "pulse": _b_pulse,
           "bars": _b_bars, "hub": _b_hub}


# =================================================================== plate captions under a page
def _clear_under_pages(ctx: Ctx, beats: Beats, pages: list[dict], upto: int) -> None:
    """Plate type spoken during a page is removed (the page carries it); type held into a page ends at the page
    start - as the approved plan never drew plate type under a page. Their taps go too."""
    spans = [(float(p["start"]), float(p.get("end", ctx.end))) for p in pages]

    def under(t):
        return any(a <= t < b for a, b in spans)
    keep = []
    for k, s in enumerate(ctx.steps):
        if k < upto and s["op"] == "add_graphic":
            e = s["args"]["element"]
            if under(e["start"] + 0.06):          # ~ the spoken onset (words lead by 0.02, heroes by 0.06)
                continue
            for a, _ in spans:
                if e["start"] < a < e["end"]:
                    e["end"] = round(a, 3)
        keep.append(s)
    ctx.steps[:] = keep
    ctx.taps[:] = [(t, g) for t, g in ctx.taps if not under(t)]
    beats.heroes = [h for h in beats.heroes if not under(ctx.T(h.word))]


# =================================================================== style hooks
def _before(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    kit.texture(ctx, 0.16, 0.07)                          # grain also textures the paper pages
    out_ar = ctx.width / ctx.height
    for sid in dict.fromkeys(c.source for c in ctx.tl.clips):
        w, h = ctx._dims(sid)
        if w and h and abs(w / h - out_ar) > 0.02:
            ctx.notes.append(f"Source '{sid}' is {w}x{h} but the output is {ctx.width}x{ctx.height}: the Page Cuts "
                             f"plate step is needed first (p1m.recipes.styles.page_cuts.make_plate(project, "
                             f"'{sid}') -> face-tracked 9:16 plate with extended headroom), then edit the plate.")


def _support_y(ctx: Ctx, beats: Beats, a: float, b: float) -> float:
    """Support line above the head and clear of the concurrent hero's top edge (v12: 0.158 over a 0.25 hero)."""
    h = ctx.head_mean(a, b, n=3)
    y = h.top - SUPPORT_GAP
    hpx = ctx.height / ctx.width
    for hero in beats.heroes:
        if ctx.T(hero.word) - 0.06 < b and hero.until > a:
            width = min(round(hero.width * 1.15, 3), 0.92) if hero.accent else hero.width
            size = kit.fit(hero.text, width)
            half = size * 0.7 / hpx / 2
            hy = min(max(h.top, max(0.10, kit.SAFE_TOP * 0.9) + half), 0.30) if hero.accent else \
                min(max(h.top + 0.035, 0.17), 0.30)
            y = min(y, hy - half - 0.03)
    return round(y, 4)


def gold_heroes_tiers(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """`gold_heroes` + the Gold Page plate tiers from beats.extra: support line above the head, gold list
    numbers above it. Without extras it is exactly captions.gold_heroes."""
    sup = beats.extra.get("support") or []
    lst = beats.extra.get("list") or []
    cfg = INTENSITY[intensity]
    taken = {i for s in sup for i in (s["words"] if isinstance(s, dict) else s)}
    base = Beats(heroes=beats.heroes, lines=[[i for i in ln if i not in taken] for ln in beats.lines],
                 extra=beats.extra)
    base.lines = [ln for ln in base.lines if ln]
    cap.gold_heroes(ctx, base, intensity)
    sup_y = {}
    for s in sup:
        s = s if isinstance(s, dict) else {"words": s}
        ws = s["words"]
        a = ctx.T(ws[0])
        until = s.get("until")
        if until is None:
            nxt = [h.until for h in beats.heroes if a <= ctx.T(h.word) <= ctx.E(ws[-1]) + 1.5]
            until = nxt[0] if nxt else min(ctx.E(ws[-1]) + 1.2, ctx.end)
        y = _support_y(ctx, beats, a, float(until))
        if y < kit.SAFE_TOP * 0.9:
            ctx.notes.append(f"Support line '{_ptext(ctx, ws).lower()}' would sit in the top bar (head too high); "
                             "it stays at the chest instead.")
            kit.micro_line(ctx, ws, float(until), y=cap.chest_y(ctx, ws), tap_db=cfg["tap_db"])
            continue
        size = 0.062 if len(ws) <= 4 else 0.058
        kit.micro_line(ctx, ws, float(until), y=y, size=size, weight=500,
                       tap_db=cfg["tap_db"] if s.get("tap", True) else None, why="support line above the head")
        sup_y[ws[0]] = y
    for k, it in enumerate(lst):
        i = int(it["word"])
        until = float(it.get("until") or min(ctx.T(i) + 1.6, ctx.end))
        y = sup_y.get(i, _support_y(ctx, beats, ctx.T(i), until)) - NUMBER_GAP
        if y < 0.06:
            ctx.notes.append(f"List number {k + 1:02d} skipped: no room above the head.")
            continue
        kit.word(ctx, it.get("text") or f"{k + 1:02d}", ctx.T(i) - 0.02, until, 0.5, y, 0.068, font=kit.HERO_F,
                 weight=900, grad=kit.GOLD, enter=kit.mv("drop", 0.14, dist=0.05),
                 exit=kit.mv("fade", 0.08, "in_cubic"), why=f"list number {k + 1:02d}")


def _after(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    cid = sel.captions or SPEC.captions_default
    if cid != "gold_heroes" and (beats.extra.get("support") or beats.extra.get("list")):
        ctx.notes.append("The support line and list numbers belong to the Gold Heroes captions; skipped with "
                         f"'{cid}'.")
    explicit = beats.extra.get("pages")
    if explicit is not None:
        pages = sorted((dict(p) for p in explicit), key=lambda p: float(p["start"]))
        for p in pages:
            if p.get("hold") and "end" not in p:
                p["end"] = ctx.end
        for c in ctx.cuts:
            if not any(float(p["start"]) - 0.05 <= c < float(p.get("end", ctx.end)) for p in pages):
                ctx.notes.append(f"The jump cut at {c:.2f}s is not under a page (this style covers every cut).")
    else:
        pages = auto_pages(ctx)
        if not ctx.cuts:
            ctx.notes.append("One continuous take: no jump cuts to cover, so no paper pages (Gold Page without "
                             "pages, like IMG_5039).")
    if not pages:
        return
    _clear_under_pages(ctx, beats, pages, len(ctx.steps))
    for p in pages:
        _draw_page(ctx, p)
    dropped = [e for e in sel.effects if e in TRANSITIONS]
    if dropped:
        sel.effects = [e for e in sel.effects if e not in TRANSITIONS]
        ctx.notes.append(f"Page Cuts uses the paper-page wipe as its only transition; {', '.join(dropped)} "
                         "skipped.")


SPEC = StyleSpec(
    id="page_cuts", label="Page Cuts", skill="gold-page-cutaway",
    captions_default="gold_heroes",
    captions_allowed=["gold_heroes", "behind_subject", "bold_pop", "custom", "none"],
    effects_default=["subtle_zoom"],
    before=_before, after=_after,
    own_captions={"gold_heroes": gold_heroes_tiers},
    punch_scale=1.14, texture=(0.16, 0.07),
)


# =================================================================== 16:9 -> 9:16 plate
def make_plate(project, source: str | None = None, *, seconds: float | None = None, crop: float = 760 / 1080,
               out_size: tuple[int, int] = (1080, 1920), smooth_s: float = 1.6, seed: int = 7) -> Path:
    """Port of reference_build/make_plate.py: a face-tracked vertical crop of a 16:9 talking head with the
    headroom extended upward WITHOUT AI (each column's backdrop falloff continued from a median of 23 frames,
    decay 120 rows, clamp >= 0.42 of the top value, per-frame brightness match, 18-row feather, light grain).
    Crop width = crop x source height (760 px on 1080p, scale 1.421), smoothed ~1.6 s so it never jitters.

    Reads the original source (never modified) and the face track from `p1m analyze`
    (analysis/<source>.report.json); writes ONLY projects/<p>/plates/<source>_vplate.mp4 (+ original audio) and
    returns its path. Works on smooth studio backdrops; on busy backgrounds ask the owner (outpaint is paid)."""
    import json
    import subprocess

    import cv2
    import numpy as np

    from ...project import Project
    from ...util import P1MError, require_tool
    proj = project if isinstance(project, Project) else Project.open(project)
    sources = proj.meta.get("sources", {})
    sid = source or next(iter(sources), None)
    if sid not in sources:
        raise P1MError(f"unknown source {sid!r} in {proj.root.name}")
    meta = sources[sid]
    src = Path(meta.get("linked") or meta["original"])
    rep = proj.dir("analysis") / f"{sid}.report.json"
    if not rep.exists():
        raise P1MError(f"no face track for {sid}: run `p1m analyze {proj.root.name}` first")
    samples = [s for s in (json.loads(rep.read_text(encoding="utf-8")).get("track") or {}).get("samples", [])
               if s.get("face")]
    if not samples:
        raise P1MError(f"the analysis of {sid} has no face samples to track")
    w_out, h_out = out_size
    cap_ = cv2.VideoCapture(str(src))
    fps = cap_.get(cv2.CAP_PROP_FPS) or 30.0
    n_all = int(cap_.get(cv2.CAP_PROP_FRAME_COUNT))
    sw, sh = int(cap_.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap_.get(cv2.CAP_PROP_FRAME_HEIGHT))
    if abs(sw / sh - w_out / h_out) < 0.02:
        raise P1MError(f"{sid} is already {sw}x{sh}: no plate needed")
    k = sh / 1080.0                                       # constants were tuned on 1080p
    cw = int(round(sh * crop))
    scale = w_out / cw
    ext_rows = int(round(h_out / scale - sh))
    n = min(n_all, int(seconds * fps) + 1) if seconds else n_all
    # smoothed face x (source px)
    t = np.array([s["t"] for s in samples])
    x = np.array([s["face"]["x"] for s in samples]) * sw
    xi = np.interp(np.arange(n) / fps, t, x)
    kk = int(fps * smooth_s) | 1
    g = cv2.getGaussianKernel(kk, kk / 5).ravel()
    xs = np.clip(np.convolve(np.pad(xi, (kk // 2, kk // 2), mode="edge"), g, mode="valid"), cw / 2, sw - cw / 2)
    # presenter-free top band -> backdrop extension
    band, r6, r50, r70 = int(90 * k), max(1, int(6 * k)), int(50 * k), int(70 * k)
    frames = []
    for s in np.linspace(0, n_all / fps - 0.5, 23):
        cap_.set(cv2.CAP_PROP_POS_FRAMES, int(s * fps))
        ok, f = cap_.read()
        if ok:
            frames.append(f[:band].astype(np.float32))
    med = np.median(np.stack(frames), 0)
    v0, v1 = med[:r6].mean(0), med[r50:r70].mean(0)
    slope = cv2.GaussianBlur(np.clip((v1 - v0) / (54.0 * k), 0.0, 0.25 / k), (0, 0), 30 * k)
    rows = np.arange(ext_rows, 0, -1, dtype=np.float32)[:, None, None]
    decay = 120.0 * k
    ext = v0[None] - slope[None] * decay * (1 - np.exp(-rows / decay))
    ext = np.maximum(ext, v0[None] * 0.42)
    ext = cv2.GaussianBlur(ext, (0, 0), sigmaX=24 * k, sigmaY=6 * k)
    top_ref = v0
    rng = np.random.default_rng(seed)
    grain = [rng.normal(0, 0.9, (ext_rows, sw, 1)).astype(np.float32) for _ in range(6)]
    out_dir = proj.root / "plates"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{sid}_vplate.mp4"
    rate = ((meta.get("probe") or {}).get("video") or {}).get("fps_fraction") or f"{fps:.5f}"
    ff = subprocess.Popen([
        require_tool("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w_out}x{h_out}",
        "-r", str(rate), "-i", "-", "-i", str(src), "-map", "0:v", "-map", "1:a?", "-t", f"{n / fps:.3f}",
        "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
        "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
        str(out)], stdin=subprocess.PIPE)
    feather = max(2, int(18 * k))
    blend = np.linspace(0, 1, feather, dtype=np.float32)[:, None, None]
    cap_.set(cv2.CAP_PROP_POS_FRAMES, 0)
    try:
        for i in range(n):
            ok, f = cap_.read()
            if not ok:
                break
            f = f.astype(np.float32)
            off = cv2.GaussianBlur(f[:r6].mean(0, keepdims=True) - top_ref[None], (0, 0), 40 * k)
            e = ext + off + grain[i % 6]
            e[-feather:] = e[-feather:] * (1 - blend) + f[:1] * blend
            canvas = np.vstack([e, f])
            x0 = int(round(xs[i] - cw / 2))
            frame = cv2.resize(canvas[:, x0:x0 + cw], (w_out, h_out), interpolation=cv2.INTER_LANCZOS4)
            ff.stdin.write(np.clip(frame, 0, 255).astype(np.uint8).tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
        cap_.release()
    if ff.returncode != 0:
        raise P1MError(f"ffmpeg failed writing the plate {out}")
    return out
