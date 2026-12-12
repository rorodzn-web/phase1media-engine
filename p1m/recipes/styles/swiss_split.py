"""Swiss Split (skill swiss-split; owner-approved EyeFly v2, projects/eyefly-swiss): the speaker sits in a rounded card
across the bottom third with the head breaking out of its top edge on every frame; one spoken word at a time sits
above the card; the top two thirds are a Swiss-minimal stage of flat colour fields (near-black, warm grey, cobalt,
orange) with titles typed letter by letter in Inter 450 + 700, an orange caret that ends in an orange full stop,
hairline guides, Space Grotesk corner labels, dotted circles, a word wheel and 3D roll swaps; interface sounds only
(key clicks per typed letter at -22 dB = the owner's "+3 dB", mouse clicks on flips/swaps/wheel steps, UI clicks on
pop-ins, one bass boom on the biggest reveal). Short personal lines cut to the full-screen 9:16 plate (small push,
x1.08 ease_out_back); the split layout is never zoomed. No grade/texture, no music, no taps, no whooshes.

The look is a fixed caption system (`swiss_typed`, the only caption preset this style allows) plus the stage.

## Pipeline (a job runs these in order)
1. `prepare(project, beats=None, version=None)` (in `_swiss_prep.py`, re-exported here) - ONCE per project, after
   ingest/transcribe/analyze/plan (the pacing cut): writes `<project>/swiss_split/schedule.json` (the split/full
   layout), renders the card-only plate + the 9:16 full-screen plate into `<project>/swiss_split/`, ingests and
   tracks them, writes the field / dotted-circle PNGs to `<project>/assets/`, and saves the two-source base timeline
   (card scenes from the card plate, full-screen lines from the full plate, so SAM 2 never tracks across a layout
   cut and the head breaks out on EVERY card frame). Returns {"base_version", "card_source", "full_source", ...}.
2. `make_plan(project, {"style": "swiss_split"}, beats, version=<base_version>)` -> apply with `apply_batch` and
   save. Without preparation the plan still builds (for previews/validation) but `ctx.notes` says the render needs
   the preparation step first.
3. `finalize(project)` - pins the subject masks (choke 0.4, feather 0.6, edge 1.4: clean hair edge on the light
   fields) and sets `export.true_peak_db = -1.5` (the louder key clicks pushed the AAC true peak to -0.4 dBTP);
   saves a new version. (No batch op can set masks/export yet, so this is a separate step.)

## Beat sheet: beats.extra (judgement), everything else is mechanics
```
{"extra": {
  "series": "MASTERCLASS",     # left corner label on every card scene (a spoken topic word); false = none;
                               #   default: the first card scene's key word
  "counter": true,             # right corner "01 / 09" section counter (default: on with explicit scenes, off in
                               #   auto mode so every word on screen was said)
  "layout": {"full_head_top": 0.234},   # optional: head top on the full plate (camera push anchor); default measured
  "scenes": [                  # tile the timeline: each scene ends where the next starts; the first starts at 0
    {"start_word": 7 | "start": 2.38,     # word index (scene starts on that word) or timeline seconds
     "mode": "split" | "full",            # default split
     "field": "black|grey|cobalt|orange", # split only; default: rotation (orange for scenes < 1.2 s)
     "push": 19 | false,                  # full only: word index of the push (default: the strongest word)
     "title": {"setup": [i, j], "key": [i, j], "bold": [k, ...], "support": [i, j], "decor": "guides|dots|none"},
                                          # shortcut: a typed title from spoken word ranges (key line ends in the
                                          #   orange full stop + caret); omit title AND stage = auto-picked from words
     "stage": [<component>, ...]}         # full control (drawn after the title shortcut, if any)
  ]}}
```
Time refs in components: seconds | {"w": i, "edge": "start"|"end", "off": dt} | {"scene": "start"|"end", "off": dt}.
`at` defaults to the scene start, `until` to the scene end. Colours: text/accent follow the field automatically
(white on black/cobalt, ink #121619 on grey/orange; accent orange, white on the orange field); "fill"/"color" may
be "text", "accent", "ink", "white" or a hex.
Components ({"type": ...}; defaults = the approved EyeFly v2 values):
- typed:   spans ["How to ", {"b": "build"}] (str = Inter 450, {"b": ..} = Inter 700), at, to (end of typing; or
           "dur"), y, size, x=0.5 | left, dot (orange "." last), caret, hold=0.5 (caret blink after the last letter),
           gain=-22 (key clicks per letter; the "." lands 4 dB firmer), until, exit "fade", shrink [t_from, t_to]
           (section close: scale 1 -> 0.32 + a mouse click), boom (bass boom peaking at the end of typing)
- label:   text (Space Grotesk 500 caps, tracking 0.18), x, y, size=0.022, anchor center|left|right, opacity=0.75,
           at, until, typed (typewriter + `clicks` key clicks over 0.25 s at `click_db`)
- guides:  y [y0, y1], nodes [x, ...], at, until, color          (hairlines drawn on, node squares pop in)
- dots:    x, y, d, opacity=0.35, color white|ink (default by field), at, until      (dotted-circle PNG)
- rect:    x, y, w, h, fill, at, until, enter [preset, dur, easing], z, ui (UI click on pop-in)
- line:    x, y, points, arrow, color, width, opacity, at, until, draw [dur, easing], z
- steps:   rising 3-step diagram: at, highlight (top step turns accent), arrow (arrow draws up), base=0.47
- swap:    3D roll word swap: words [{"text"|"w", "at", "dot"}], y, size, x       (mouse click per swap)
- divider: hairline divider with an accent node: y, at, x0=0.1, x1=0.9
- bars:    items [{"w": [a, b] | "text", "y", "fill", "accent"}], x0=0.12, x1=0.88  (typed label, track, fill)
- wheel:   word wheel: items [{"text", "at"}] (steps on each spoken item), leads [{"text", "at"}], x=0.43, y=0.36,
           lead_x=0.385   (one element per option, keyframed y/scale/opacity per slot; click + tick per step)
- circles: dotted circles that pop in with labels: items ["BUSINESS", ...] (2-4), at, x=0.5, y=0.435, d=0.34
- click / ui / boom: a single sound at `at` (gain optional)
Never put words on screen that were not said (labels are spoken words or technical marks such as step numbers).

## Auto mode (no beats.extra.scenes)
Layout: a prepared base -> its clip runs (card source = split, full source = full) and the schedule's fields;
otherwise full-screen scenes start on every dialogue jump cut (until the phrase ends, 0.4-4 s) plus short first-person
lines (I / I'm / me ...), card scenes fill the rest and split at phrase ends (~1.8-4.5 s). Each card scene gets a
typed title from its own spoken words: the strongest word (beat-sheet heroes first) as the bold key line with the
orange caret and full stop, the words before it as the setup line, the rest of its phrase as a support line;
hairline guides / dotted circle alternate; the last card scene's key line carries the boom.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field as dc_field
from pathlib import Path

from ...graphics.effects import _text_w
from ...project import LIBRARY_ROOT
from ..beats import STOP, Beats, _phrase_ends, clean
from ..captions import _hide_burn_in
from ..context import Ctx
from .base import Selection, StyleSpec

# ------------------------------------------------------------------ tokens (board p1m-swiss-split + EyeFly v2 plan)
REAL = LIBRARY_ROOT / "sfx" / "real"
KEYS = [REAL / f"mech_key_mccreery_0{i}.wav" for i in range(1, 9)]
MOUSE = [REAL / f"mouse_click_masgame_0{i}.wav" for i in range(1, 5)]
UI = REAL / "ui_click_ranner.mp3"
BOOM = REAL / "bass_boom_lordhannes_hit.wav"          # swell peaks ~0.40 s into the file
BOOM_PEAK = 0.40

INTER, MONO = "Inter", "Space Grotesk"
REG, BOLD = 450, 700
ORANGE, INK, WHITE = "#E6905C", "#121619", "#FFFFFF"
FIELDS = {"black": "#121619", "grey": "#E4E1DC", "cobalt": "#12679E", "orange": "#E6915B"}
TEXT_ON = {"black": WHITE, "cobalt": WHITE, "grey": INK, "orange": INK}
ACCENT_ON = {"black": ORANGE, "cobalt": ORANGE, "grey": ORANGE, "orange": WHITE}
DOTS_ON = {"black": "white", "cobalt": "white", "grey": "ink", "orange": "ink"}
FIELD_ROTATION = ("black", "grey", "cobalt")
CARD = {"x0": 0.067, "x1": 0.934, "y0": 0.735, "y1": 0.918, "radius_w": 0.028}
STAGE = "foreground"           # the stage ends at y 0.62; the head tops out ~0.70, so no matte is needed for it
STAGE_Y1 = 0.62

KEY_DB, FLIP_DB, UI_DB, BOOM_DB = -22.0, -15.0, -1.0, -14.0    # key clicks: owner "a LITTLE louder" (+3 dB)
CAP_Y, CAP_Y_FULL, CAP_SIZE, LEAD = 0.655, 0.74, 0.052, 0.1    # spoken word above the card / over the chest
CAP_SHADOW = {"x": 0, "y": 3, "blur": 12, "color": "rgba(0,0,0,0.45)"}
TYPE_S = 0.065                  # seconds per typed letter (board)
SHRINK = 0.32
HEAD_TOP_FULL, HEAD_TARGET = 0.234, 0.021          # EyeFly full plate head top; push keeps it 0.021 lower
NONE = {"preset": "none", "duration": 0}
NO_SHADOW = {"x": 0, "y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}
FIRST_PERSON = {"i", "i'm", "me", "i'll", "i've", "i'd", "myself"}
ALLOWED_EFFECTS = {"speed_ramp"}   # no zoom on the card, hard cuts only (layout switches + colour flips)


def mv(preset, dur, ease="out_expo", **kw) -> dict:
    m = {"preset": preset, "duration": dur, "easing": ease}
    m.update(kw)
    return m


# ------------------------------------------------------------------ state shared by the hooks of one build
@dataclass
class Scene:
    start: float
    end: float
    mode: str                     # split | full
    field: str | None = None
    spec: dict = dc_field(default_factory=dict)       # the beat-sheet entry (title / stage / push), {} = auto
    idx: int = 0                  # 1-based card-scene number (corner counter)


@dataclass
class _State:
    scenes: list[Scene]
    prepared: bool
    series: str | None
    counter: bool
    explicit: bool
    head_top: float | None = None
    auto_series: bool = False     # series label = the first card scene's key word (auto mode)
    ki: int = 0                   # key-click rotation
    mi: int = 0                   # mouse-click rotation


def _state(ctx: Ctx, beats: Beats) -> _State:
    st = getattr(ctx, "_swiss", None)
    if st is None:
        st = _resolve(ctx, beats)
        ctx._swiss = st                                   # read by the caption preset and the after hook
    return st


# ------------------------------------------------------------------ low-level builders (ported from make_plan.py)
def _el(ctx: Ctx, kind, start, end, why, **kw) -> dict:
    e = {"id": ctx.next_id("sw"), "type": kind, "start": round(max(0.0, start), 3),
         "end": round(min(end, ctx.end), 3), "reason": why}
    e.update(kw)
    ctx.S("add_graphic", why, element=e)
    return e


def _sfx(ctx: Ctx, path, at, gain, tag, why) -> None:
    ctx.S("add_sfx", why, path=str(path), at=round(max(0.0, at), 3), gain_db=gain, tag=tag)


def _key(ctx: Ctx, st: _State, at, gain=KEY_DB) -> None:
    _sfx(ctx, KEYS[st.ki % len(KEYS)], at, gain, "tick", "key click: typed letter")
    st.ki += 1


def _click(ctx: Ctx, st: _State, at, gain=FLIP_DB, why="mouse click: colour flip") -> None:
    _sfx(ctx, MOUSE[st.mi % len(MOUSE)], at, gain, "click", why)
    st.mi += 1


def _ui(ctx: Ctx, at, why="ui click: pop-in", gain=UI_DB) -> None:
    _sfx(ctx, UI, at, gain, "click", why)


def _ar(ctx: Ctx) -> float:
    return ctx.width / ctx.height


def _width(spans, size) -> float:
    return sum(_text_w(t, f, wt, size) for t, f, wt, _ in spans)


def _typed(ctx: Ctx, st: _State, spans, t0, t1, y, size, *, x=0.5, left=None, end=None, caret=None, caret_hold=0.5,
           exit=None, keys=None, why="typed title", z=6, gain=KEY_DB, tracking=-0.01):
    """spans = [(text, font, weight, color)]. Typewriter over t0..t1 (letters evenly spaced), a key click per letter,
    optional caret that follows the letters and blinks for caret_hold s after the last one."""
    end = ctx.end if end is None else end
    AR = _ar(ctx)
    tw = _width(spans, size)
    cx = left + tw / 2 if left is not None else x
    lx = cx - tw / 2
    chars = [(ch, f, wt) for t, f, wt, _ in spans for ch in t]
    solid = [i for i, (ch, _, _) in enumerate(chars) if ch.strip()]
    nn = max(1, len(solid))
    dur = max(0.05, t1 - t0)
    step = dur / nn
    e = _el(ctx, "text", t0, end, why, layer=STAGE, z=z, x=round(cx, 4), y=round(y, 4),
            props={"spans": [{"text": t, "font": f, "weight": wt, "size": size, "color": c, "tracking": tracking}
                             for t, f, wt, c in spans], "align": "center", "line_height": 1.0},
            enter=mv("typewriter", round(dur, 3), "linear", unit="char"), exit=exit or NONE,
            **({"keyframes": keys} if keys else {}))
    times = []
    for k, ci in enumerate(solid):
        tk = t0 + k * step
        times.append(tk)
        _key(ctx, st, tk, gain if (chars[ci][0] != "." or k < nn - 1) else gain + 4)   # the "." lands firmer
    if caret and solid:
        cw, ch = 0.0055, size * 0.95 * AR
        kf = []
        for k, ci in enumerate(solid):
            pre = "".join(c for c, _, _ in chars[:ci + 1])
            acc, idx = 0.0, 0
            for t, f, wt, _ in spans:
                part = pre[idx:idx + len(t)]
                acc += _text_w(part, f, wt, size) if part else 0
                idx += len(t)
                if idx >= len(pre):
                    break
            xk = lx + acc + 0.012
            tk = times[k] - t0
            if kf:
                kf.append({"t": round(max(tk - 0.001, kf[-1]["t"]), 4), "x": kf[-1]["x"], "easing": "linear"})
            kf.append({"t": round(tk, 4), "x": round(xk, 4), "easing": "linear"})
        last = kf[-1]
        t_end = times[-1] - t0 + caret_hold
        tt, on = last["t"], True
        while tt + 0.25 < t_end:                 # blink
            tt += 0.25
            on = not on
            kf.append({"t": round(tt - 0.001, 4), "x": last["x"], "opacity": 0.0 if on else 1.0, "easing": "linear"})
            kf.append({"t": round(tt, 4), "x": last["x"], "opacity": 1.0 if on else 0.0, "easing": "linear"})
        _el(ctx, "shape", t0, min(t0 + t_end, end), f"{why}: caret follows the letters", layer=STAGE, z=z + 1,
            x=kf[0]["x"], y=round(y + size * 0.04 * AR, 4), width=cw, height=round(ch, 4), props={"kind": "rect"},
            style={"fill": caret}, enter=NONE, exit=NONE, keyframes=kf)
    return e, lx, lx + tw


def _label(ctx: Ctx, text, x, y, color, t0, t1, *, size=0.022, anchor="center", opacity=0.75, why="corner label",
           typed_in=False) -> dict:
    tw = _text_w(text, MONO, 500, size) * 1.18
    cx = x if anchor == "center" else (x + tw / 2 if anchor == "left" else x - tw / 2)
    return _el(ctx, "text", t0, t1, why, layer=STAGE, z=5, x=round(cx, 4), y=round(y, 4), opacity=opacity,
               props={"spans": [{"text": text, "font": MONO, "weight": 500, "size": size, "color": color,
                                 "tracking": 0.18}], "align": "center", "line_height": 1.0},
               enter=mv("typewriter", 0.25, "linear", unit="char") if typed_in else mv("fade", 0.12), exit=NONE)


def _asset(ctx: Ctx, name: str) -> str:
    return str((Path(ctx.project.root) / "assets" / name).resolve())


def _field(ctx: Ctx, sc: Scene) -> None:
    """Whole scene on the background layer: the SAM 2 subject layer puts the head on top -> it breaks out of the
    card on every frame (the two-source base keeps the masks inside one layout)."""
    _el(ctx, "media", sc.start, sc.end, f"colour field {sc.field} with the speaker-card hole (head breaks out)",
        layer="background", z=1, x=0.5, y=0.5, width=1.0, height=1.0,
        props={"src": _asset(ctx, f"field_{sc.field}.png"), "kind": "image", "fit": "cover", "radius": 0},
        style={"shadow": NO_SHADOW}, enter=NONE, exit=NONE)


def _guides(ctx: Ctx, y0, y1, t0, t1, color, nodes=(), why="hairline guides") -> None:
    AR = _ar(ctx)
    for y in (y0, y1):
        _el(ctx, "line", t0, t1, why, layer=STAGE, z=3, x=0.0, y=round(y, 4), opacity=0.45,
            props={"points": [[0, 0], [1.0, 0]]}, style={"color": color, "width": 2, "cap": "butt"},
            enter=mv("draw", 0.4, "out_cubic"), exit=NONE)
        for nx in nodes:
            _el(ctx, "shape", t0 + 0.25, t1, "guide node square", layer=STAGE, z=3, x=round(nx, 4), y=round(y, 4),
                width=0.011, height=round(0.011 * AR, 4), props={"kind": "rect"}, style={"fill": color},
                opacity=0.8, enter=mv("pop", 0.15, "out_back"), exit=NONE)


def _dots(ctx: Ctx, cx, cy, d, t0, t1, color="white", opacity=0.35, why="dotted circle") -> dict:
    return _el(ctx, "media", t0, t1, why, layer=STAGE, z=2, x=round(cx, 4), y=round(cy, 4), width=d,
               height=round(d * _ar(ctx), 4), opacity=opacity,
               props={"src": _asset(ctx, f"dots_{color}.png"), "kind": "image", "fit": "contain", "radius": 0},
               style={"shadow": NO_SHADOW}, enter=mv("scale", 0.3, "out_cubic"), exit=NONE)


def _rect(ctx: Ctx, t0, t1, x, y, w, h, fill, why, enter=None, z=4, opacity=1.0) -> dict:
    return _el(ctx, "shape", t0, t1, why, layer=STAGE, z=z, x=round(x, 4), y=round(y, 4), width=round(w, 4),
               height=round(h, 4), props={"kind": "rect"}, style={"fill": fill}, opacity=opacity,
               enter=enter or mv("wipe_up", 0.22, "out_expo"), exit=NONE)


def _line(ctx: Ctx, t0, t1, why, x, y, points, color, *, width=2, cap="butt", opacity=None, arrow=False,
          draw=(0.35, "out_cubic"), z=3) -> dict:
    kw = {} if opacity is None else {"opacity": opacity}
    props = {"points": points}
    if arrow:
        props["arrow"] = True
    return _el(ctx, "line", t0, t1, why, layer=STAGE, z=z, x=round(x, 4), y=round(y, 4), props=props,
               style={"color": color, "width": width, "cap": cap}, enter=mv("draw", draw[0], draw[1]), exit=NONE,
               **kw)


# ------------------------------------------------------------------ scene resolution (judgement in, scenes out)
def _clip_runs(ctx: Ctx):
    starts = ctx.tl.clip_starts()
    return [(c, s, s + c.duration) for c, s in zip(ctx.tl.clips, starts)]


def _schedule(ctx: Ctx) -> dict | None:
    p = Path(ctx.project.root) / "swiss_split" / "schedule.json"
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    except (OSError, ValueError):
        return None


def _plate_sources(ctx: Ctx, sched: dict | None) -> tuple[str | None, str | None]:
    """(card source id, full source id) of a prepared base: from the schedule, else by the plate naming of the
    hand-built EyeFly v2 (`*_cardplate` / `*_vplate`)."""
    if sched and sched.get("card_source"):
        return sched["card_source"], sched.get("full_source")
    srcs = {c.source for c in ctx.tl.clips}
    card = next((s for s in srcs if s.endswith("_cardplate")), None)
    full = next((s for s in srcs if s.endswith(("_vplate", "_fullplate"))), None)
    return card, full


def _jump_cuts(ctx: Ctx) -> list[float]:
    """Dialogue jump cuts = clip boundaries where source time jumps (a layout switch of a prepared base is
    continuous in source time and is not a jump cut)."""
    out = []
    runs = _clip_runs(ctx)
    for (a, _, e), (b, _, _) in zip(runs, runs[1:]):
        if abs(a.src_out - b.src_in) > 0.02:
            out.append(round(e, 3))
    return out


def _bounds(ctx: Ctx) -> set[int]:
    """Words that end a phrase (punctuation / pause / cut, beats._phrase_ends) or a sentence: transcripts without
    punctuation still start sentences with a capital after a short breath (not I / I'm; a capital with no gap is
    usually a name)."""
    out = set(_phrase_ends(ctx))
    W = ctx.words
    for i in range(len(W) - 1):
        nxt = W[i + 1]["text"]
        if (nxt[:1].isupper() and clean(nxt).lower() not in FIRST_PERSON
                and W[i + 1]["start"] - W[i]["end"] >= 0.12):
            out.add(i)
    return out


def _word_after(ctx: Ctx, t: float) -> int | None:
    return next((w["i"] for w in ctx.words if w["start"] >= t - 1e-6), None)


def _phrase_last(ctx: Ctx, i: int, ends: set[int]) -> int:
    j = i
    while j not in ends and j + 1 < len(ctx.words):
        j += 1
    return j


def _next_start(ctx: Ctx, j: int) -> float:
    return ctx.words[j + 1]["start"] if j + 1 < len(ctx.words) else ctx.end


def _auto_full(ctx: Ctx) -> list[list[float]]:
    """Full-screen scenes: on every dialogue jump cut (hides it) + short first-person lines, 0.4-4 s each."""
    W, ends = ctx.words, _bounds(ctx)
    full = []
    for c in _jump_cuts(ctx):
        i = _word_after(ctx, c - 0.05)
        if i is None:
            continue
        e = _next_start(ctx, _phrase_last(ctx, i, ends))
        if e - c > 2.5:                       # long phrase: end on the word start nearest 1.5 s in
            e = min((w["start"] for w in W if c + 0.4 <= w["start"] <= c + 2.5), key=lambda t: abs(t - c - 1.5),
                    default=c + 1.5)
        if e - c < 0.4:
            e = next((w["start"] for w in W if w["start"] >= c + 0.4), ctx.end)
        full.append([c, min(e, ctx.end)])
    # personal lines (premium judgement stays with the beat sheet; this keeps auto drafts alternating)
    i = 0
    while i < len(W):
        j = _phrase_last(ctx, i, ends)
        a, b = W[i]["start"], _next_start(ctx, j)
        said = {clean(W[k]["text"]).lower() for k in range(i, j + 1)}
        if (said & FIRST_PERSON and 0.8 <= b - a <= 4.0 and a >= 3.0
                and all(b + 5.0 <= f0 or a >= f1 + 5.0 for f0, f1 in full)):
            full.append([a, b])
        i = j + 1
    full.sort()
    return full


def _split_run(ctx: Ctx, a: float, b: float) -> list[list[float]]:
    """Split a card run into scenes at phrase boundaries, ~1.8-4.5 s each (long phrases split near the middle)."""
    ends = _bounds(ctx)
    cands = sorted({_next_start(ctx, j) for j in ends})
    cands = [c for c in cands if a + 1.5 < c < b - 1.0]
    out, s = [], a
    for k, cb in enumerate(cands):
        if cb - s < 1.8:
            continue
        nxt = next((c for c in cands[k + 1:] if c > cb), b)
        if cb - s >= 3.0 or nxt - s > 4.5:
            out.append([s, cb])
            s = cb
    out.append([s, b])
    res = []
    for s0, s1 in out:                        # no phrase end for > 6 s: cut at the word start nearest the middle
        stack = [[s0, s1]]
        while stack:
            x0, x1 = stack.pop(0)
            if x1 - x0 > 6.0:
                mid = (x0 + x1) / 2
                ws = [w["start"] for w in ctx.words if x0 + 1.5 < w["start"] < x1 - 1.5]
                if ws:
                    m = min(ws, key=lambda t: abs(t - mid))
                    stack[:0] = [[x0, m], [m, x1]]
                    continue
            res.append([x0, x1])
    return res


def _fields(scenes: list[Scene]) -> None:
    prev, k = None, 0
    for sc in scenes:
        if sc.mode != "split" or sc.field:
            prev = sc.field or prev
            continue
        if sc.end - sc.start < 1.2 and prev != "orange":
            sc.field = "orange"
        else:
            f = FIELD_ROTATION[k % 3]
            if f == prev:
                k += 1
                f = FIELD_ROTATION[k % 3]
            sc.field = f
            k += 1
        prev = sc.field


def _runs_to_scenes(ctx: Ctx, runs: list[tuple[float, float, str]]) -> list[Scene]:
    out = []
    for a, b, mode in runs:
        if mode == "full":
            out.append(Scene(a, b, "full"))
        else:
            out += [Scene(x0, x1, "split") for x0, x1 in _split_run(ctx, a, b)]
    return out


def auto_layout(ctx: Ctx) -> list[Scene]:
    """Layout for footage without a beat-sheet layout and without a prepared base (also used by prepare())."""
    full = _auto_full(ctx)
    runs, t = [], 0.0
    for a, b in full:
        if a - t >= 0.6:
            runs.append((t, a, "split"))
        elif runs:                                  # tiny card gap: give it to the previous scene
            runs[-1] = (runs[-1][0], a, runs[-1][2])
        elif a > 0:
            a = 0.0
        runs.append((a, b, "full"))
        t = b
    if ctx.end - t >= 0.6 or not runs:
        runs.append((t, ctx.end, "split"))
    else:
        runs[-1] = (runs[-1][0], ctx.end, runs[-1][2])
    if runs[0][2] == "full" and len(runs) > 1:      # hook: open on the full split layout
        runs[0] = (runs[0][0], runs[0][1], "split")
    scenes = _runs_to_scenes(ctx, runs)
    _fields(scenes)
    return scenes


def _tref(ctx: Ctx, ref, sc: Scene | None = None, default: float | None = None) -> float | None:
    if ref is None:
        return default
    if isinstance(ref, (int, float)) and not isinstance(ref, bool):
        return float(ref)
    if isinstance(ref, str):
        if ref in ("start", "end") and sc is not None:
            return sc.start if ref == "start" else sc.end
        raise ValueError(f"bad time reference {ref!r}")
    if isinstance(ref, dict):
        off = float(ref.get("off", 0.0))
        if "w" in ref:
            w = ctx.words[int(ref["w"])]
            return (w["end"] if ref.get("edge") == "end" else w["start"]) + off
        if "scene" in ref and sc is not None:
            return (sc.start if ref["scene"] == "start" else sc.end) + off
    raise ValueError(f"bad time reference {ref!r}")


def _from_beats(ctx: Ctx, specs: list[dict]) -> list[Scene]:
    scenes = []
    for k, s in enumerate(specs):
        if k == 0:
            a = 0.0
        elif s.get("start") is not None:
            a = float(s["start"])
        else:
            a = ctx.T(int(s["start_word"]))
        scenes.append(Scene(round(a, 3), ctx.end, s.get("mode", "split"), s.get("field"), s))
    for x, y in zip(scenes, scenes[1:]):
        x.end = y.start
    if specs and specs[-1].get("end") is not None:
        scenes[-1].end = min(float(specs[-1]["end"]), ctx.end)
    scenes = [sc for sc in scenes if sc.end - sc.start > 1e-3]
    _fields(scenes)
    return scenes


def _from_prepared(ctx: Ctx, card: str, sched: dict | None) -> list[Scene]:
    """Layout read off a prepared base (clip runs of the card / full plates); fields from the schedule when its
    scenes still match, else re-derived."""
    runs = []
    for c, a, b in _clip_runs(ctx):
        mode = "split" if c.source == card else "full"
        if runs and runs[-1][2] == mode and abs(runs[-1][1] - a) < 1e-3:
            runs[-1] = (runs[-1][0], b, mode)
        else:
            runs.append((round(a, 3), round(b, 3), mode))
    if sched and sched.get("scenes"):
        sc = [Scene(float(s["start"]), float(s["end"]), s["mode"], s.get("field")) for s in sched["scenes"]]
        if _layout_matches(sc, runs):
            return sc
    scenes = _runs_to_scenes(ctx, runs)
    _fields(scenes)
    return scenes


def _merge_modes(scenes) -> list[tuple[float, float, str]]:
    out = []
    for sc in scenes:
        a, b, m = (sc.start, sc.end, sc.mode) if isinstance(sc, Scene) else sc
        if out and out[-1][2] == m:
            out[-1] = (out[-1][0], b, m)
        else:
            out.append((a, b, m))
    return out


def _layout_matches(scenes, runs, tol=0.05) -> bool:
    a, b = _merge_modes(scenes), _merge_modes(runs)
    return len(a) == len(b) and all(x[2] == y[2] and abs(x[0] - y[0]) <= tol and abs(x[1] - y[1]) <= tol
                                    for x, y in zip(a, b))


def _resolve(ctx: Ctx, beats: Beats) -> _State:
    ex = beats.extra or {}
    sched = _schedule(ctx)
    card, full = _plate_sources(ctx, sched)
    prepared = bool(card) and {c.source for c in ctx.tl.clips} <= {card, full}
    explicit = bool(ex.get("scenes"))
    if explicit:
        scenes = _from_beats(ctx, ex["scenes"])
        if prepared:
            runs = [(round(a, 3), round(b, 3), "split" if c.source == card else "full") for c, a, b in _clip_runs(ctx)]
            if not _layout_matches(scenes, runs):
                ctx.notes.append("The beat sheet's split/full-screen layout differs from the prepared plate: run the "
                                 "Swiss Split preparation again with this beat sheet, or the card and the stage "
                                 "won't line up.")
    elif prepared:
        scenes = _from_prepared(ctx, card, sched)
    else:
        scenes = auto_layout(ctx)
    n = 0
    for sc in scenes:
        if sc.mode == "split":
            n += 1
            sc.idx = n
    series = ex.get("series")
    st = _State(scenes=scenes, prepared=prepared, series=series if series is not False else None,
                counter=bool(ex.get("counter", explicit)), explicit=explicit,
                head_top=(ex.get("layout") or {}).get("full_head_top"))
    st.auto_series = series is None
    if not prepared:
        ctx.notes.append("Swiss Split needs its layout preparation before rendering (the speaker card plate, the "
                         "full-screen plate and the two-source base: p1m.recipes.styles.swiss_split.prepare(project)"
                         "); this plan was built without it, so the card and the head breakout won't show yet.")
    if abs(ctx.width / ctx.height - 9 / 16) > 0.01:
        ctx.notes.append("Swiss Split is a 9:16 layout (card in the bottom third); other aspects look cramped.")
    return st


# ------------------------------------------------------------------ hooks
def before(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    """Layout: one field per card scene (background layer, card-shaped hole) + corner labels, a mouse click on
    every hard cut (colour flip / layout switch). No grade or texture (colour comes from the fields)."""
    drop = [e for e in sel.effects if e not in ALLOWED_EFFECTS]
    if drop:
        sel.effects[:] = [e for e in sel.effects if e in ALLOWED_EFFECTS]
        ctx.notes.append("Swiss Split uses hard cuts only and never zooms the card (its own small pushes sit on the "
                         f"full-screen lines), so these were left out: {', '.join(drop)}.")
    st = _state(ctx, beats)
    total = sum(1 for sc in st.scenes if sc.mode == "split")
    if st.auto_series:
        first = next((sc for sc in st.scenes if sc.mode == "split"), None)
        k = _key_word(ctx, beats, first) if first else None
        st.series = clean(ctx.words[k]["text"]).upper() if k is not None else None
    for k, sc in enumerate(st.scenes):
        if k > 0:
            _click(ctx, st, sc.start - 0.01, FLIP_DB, f"mouse click: hard cut to {sc.mode} {sc.field or ''}")
        if sc.mode == "split":
            _field(ctx, sc)
            c = TEXT_ON[sc.field]
            if st.series:
                _label(ctx, st.series, 0.075, 0.118, c, sc.start, sc.end, anchor="left", why="corner label (left)")
            if st.counter:
                _label(ctx, f"{sc.idx:02d} / {total:02d}", 0.87, 0.118, c, sc.start, sc.end, anchor="right",
                       why="corner label: section counter")


def swiss_typed(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """One spoken word at a time (Inter 700, 0.052 W), hard swap 0.1 s before the word: above the card (field text
    colour) on card scenes, white with a soft shadow over the chest on full-screen lines. Very short words glue to
    the next one (<= 12 letters). No taps."""
    st = _state(ctx, beats)
    _hide_burn_in(ctx)
    W = ctx.words
    T = [w["start"] for w in W]
    n = len(W)
    pages, i = [], 0
    while i < n:
        j, txt = i, W[i]["text"]
        nxt = T[i + 1] if i + 1 < n else ctx.end
        if nxt - T[i] < 0.2 and i + 1 < n and len(txt) + len(W[i + 1]["text"]) <= 12:
            j = i + 1
            txt = f"{txt} {W[j]['text']}"
        p_end = T[j + 1] - LEAD if j + 1 < n else ctx.end
        p_end = min(p_end, W[j].get("end", p_end) + 0.35) if j + 1 < n else ctx.end
        pages.append((T[i] - LEAD, p_end, txt))
        i = j + 1
    for a, b, txt in pages:
        for sc in st.scenes:                  # split a page at scene changes so its colour follows the field
            s0, s1 = max(a, sc.start), min(b, sc.end)
            if s1 - s0 < 0.02:
                continue
            full = sc.mode == "full"
            spn = {"text": txt, "font": INTER, "weight": BOLD, "size": CAP_SIZE,
                   "color": WHITE if full else TEXT_ON[sc.field], "tracking": -0.01}
            if full:
                spn["shadow"] = CAP_SHADOW
            _el(ctx, "text", s0, s1, f"spoken word '{txt}' ({'chest, full screen' if full else 'above the card'})",
                layer="foreground", z=30, x=0.5, y=CAP_Y_FULL if full else CAP_Y,
                props={"spans": [spn], "align": "center", "line_height": 1.0}, enter=NONE, exit=NONE)


def after(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    """Small pushes on the full-screen lines, then each card scene's stage (typed titles + diagrams)."""
    st = _state(ctx, beats)
    for sc in st.scenes:
        if sc.mode == "full":
            _push(ctx, st, beats, sc)
    last_split = max((k for k, sc in enumerate(st.scenes) if sc.mode == "split"), default=-1)
    boom_given = any(c.get("boom") or c.get("type") == "boom" for sc in st.scenes
                     for c in (sc.spec.get("stage") or []) + [sc.spec.get("title") or {}])
    for k, sc in enumerate(st.scenes):
        if sc.mode != "split":
            continue
        comps = []
        if sc.spec.get("title"):
            comps += _title_components(ctx, sc, sc.spec["title"], first=sc.idx == 1,
                                       boom=k == last_split and not boom_given and not st.explicit)
        elif not sc.spec.get("stage"):
            comps += _auto_title(ctx, beats, sc, first=sc.idx == 1, boom=k == last_split and not boom_given)
        comps += sc.spec.get("stage") or []
        for c in comps:
            COMPONENTS[c["type"]](ctx, st, sc, c)


def _push(ctx: Ctx, st: _State, beats: Beats, sc: Scene) -> None:
    p = sc.spec.get("push")
    if p is False:
        return
    if p is None:
        idx = [w["i"] for w in ctx.words if sc.start - 1e-6 <= w["start"] < sc.end]
        if not idx:
            return
        p = _best(ctx, beats, idx)
    a, b = sc.start, sc.end
    if b - a < 0.35:
        return
    hit = min(max(ctx.T(int(p)), a + 0.07), b - 0.25)
    ht = st.head_top
    if ht is None:
        h = ctx.head_mean(a, b, n=3)
        ht = h.top if h.tracked else HEAD_TOP_FULL
    target = ht + HEAD_TARGET

    def K(t, s, e="ease_in_out"):
        an = 0.4 if abs(s - 1) < 1e-6 else (target - ht * s) / (1 - s)
        return {"t": round(t, 3), "scale": s, "anchor": [0.5, round(min(max(an, 0.0), 1.0), 4)], "easing": e}

    word = ctx.words[int(p)]["text"]
    ctx.S("add_camera_move", f"full-screen push on '{word}'", kind="keyframes", start=a, end=b - 0.001,
          keys=[K(a, 1.0), K(hit - 0.06, 1.01), K(hit + 0.2, 1.08, "ease_out_back"), K(b - 0.001, 1.09)])


# ------------------------------------------------------------------ auto titles (only spoken words)
def _score(ctx: Ctx, i: int, heroes: set[int], ends: set[int]) -> float:
    c = clean(ctx.words[i]["text"])
    if len(c) < 3 or c.lower() in STOP:
        return -1.0
    return len(c) + (6 if i in heroes else 0) + (2 if i in ends else 0) + (3 if re.search(r"\d", c) else 0)


def _best(ctx: Ctx, beats: Beats, idx: list[int]) -> int:
    heroes, ends = {h.word for h in beats.heroes}, _bounds(ctx)
    return max(idx, key=lambda i: (_score(ctx, i, heroes, ends), len(ctx.words[i]["text"]), -i))


def _scene_words(ctx: Ctx, sc: Scene) -> list[int]:
    return [w["i"] for w in ctx.words if sc.start - 1e-6 <= w["start"] < sc.end - 0.05]


def _key_word(ctx: Ctx, beats: Beats, sc: Scene) -> int | None:
    t = sc.spec.get("title") or {}
    if t.get("key"):
        return int(t["key"][-1])
    idx = _scene_words(ctx, sc)
    return _best(ctx, beats, idx) if idx else None


def _auto_title(ctx: Ctx, beats: Beats, sc: Scene, *, first: bool, boom: bool) -> list[dict]:
    idx = _scene_words(ctx, sc)
    if not idx:
        return []
    ends = _bounds(ctx)
    k = _best(ctx, beats, idx)
    setup = []
    for i in range(k - 1, idx[0] - 1, -1):              # the words before the key, inside its phrase, <= 5
        if i in ends or len(setup) >= 5:
            break
        setup.insert(0, i)
    support = []
    if k not in ends:
        for i in range(k + 1, idx[-1] + 1):
            support.append(i)
            if i in ends or len(support) >= 5:
                break
    t = {"key": [k, k], "bold": [k], "decor": "both" if first else ("guides" if sc.idx % 2 == 0 else "dots")}
    if setup:
        t["setup"] = [setup[0], setup[-1]]
    if support:
        t["support"] = [support[0], support[-1]]
    return _title_components(ctx, sc, t, first=first, boom=boom)


def _said(ctx: Ctx, i: int) -> str:
    return re.sub(r"^[\"'(\[]+|[\"').,!?;:\]]+$", "", ctx.words[i]["text"])


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _fit(spans_text: list[tuple[str, int]], max_w: float, size: float) -> float:
    w = sum(_text_w(t, INTER, wt, 1.0) for t, wt in spans_text)
    return round(min(size, max_w / max(w, 1e-6)), 4)


def _title_components(ctx: Ctx, sc: Scene, t: dict, *, first: bool, boom: bool) -> list[dict]:
    """The title shortcut -> components: setup line (Inter 450), key line (bold words, orange caret + full stop),
    support line; hook guides / dotted circle. Timing follows the spoken words (0.065 s per letter for the key)."""
    out = []
    ka, kb = t["key"]
    bold = set(t.get("bold") or [kb])
    room = sc.end - 0.05
    key_y = 0.30
    if t.get("setup"):
        a, b = t["setup"]
        text = _cap(" ".join(_said(ctx, i) for i in range(a, b + 1)))
        size = _fit([(text, REG)], 0.84, 0.06)
        out.append({"type": "typed", "spans": [text], "at": {"w": a}, "to": min(ctx.T(b) + 0.1, room), "y": 0.215,
                    "size": size})
    spans, prev_bold, buf = [], None, []
    for i in range(ka, kb + 1):
        wb = i in bold
        if prev_bold is not None and wb != prev_bold:
            spans.append({"b": " ".join(buf) + " "} if prev_bold else " ".join(buf) + " ")
            buf = []
        buf.append(_said(ctx, i))
        prev_bold = wb
    spans.append({"b": " ".join(buf)} if prev_bold else " ".join(buf))
    if not t.get("setup"):
        s0 = spans[0]
        spans[0] = {"b": _cap(s0["b"])} if isinstance(s0, dict) else _cap(s0)
    flat = [(s["b"], BOLD) if isinstance(s, dict) else (s, REG) for s in spans] + [(".", BOLD)]
    size = _fit(flat, 0.84, 0.15 if sc.end - sc.start > 1.2 else 0.16)
    letters = sum(len(s.replace(" ", "")) for s, _ in flat)
    t0 = ctx.T(ka)
    dur = min(max(TYPE_S * letters, 0.25), max(0.2, room - t0))
    out.append({"type": "typed", "spans": spans, "dot": True, "caret": True, "hold": 0.3, "at": {"w": ka},
                "to": round(t0 + dur, 3), "y": key_y, "size": size, "boom": bool(boom or t.get("boom"))})
    if t.get("support"):
        a, b = t["support"]
        text = " ".join(_said(ctx, i) for i in range(a, b + 1))
        sz = _fit([(text, REG)], 0.84, 0.052)
        out.append({"type": "typed", "spans": [text], "at": {"w": a}, "to": min(ctx.T(b) + 0.2, room),
                    "y": 0.40, "size": sz, "gain": -24.0})
    decor = t.get("decor", "both" if first else "dots")
    if decor in ("dots", "both"):              # faint dotted circle under the title (the hook's enters at 0.35 s)
        out.insert(0, {"type": "dots", "x": 0.5, "y": 0.47, "d": 0.62, "opacity": 0.28,
                       "at": {"scene": "start", "off": 0.35} if first else "start"})
    if decor in ("guides", "both"):            # hairline guides around the key line, node squares at the ends
        out.insert(0, {"type": "guides", "y": [key_y - 0.04, key_y + 0.04], "nodes": [0.105, 0.895]})
    return out


# ------------------------------------------------------------------ stage components
def _colors(sc: Scene) -> tuple[str, str]:
    return TEXT_ON[sc.field], ACCENT_ON[sc.field]


def _col(sc: Scene, v, default="text") -> str:
    v = v or default
    text, acc = _colors(sc)
    return {"text": text, "accent": acc, "ink": INK, "white": WHITE, "orange": ORANGE}.get(v, v)


def _spans(sc: Scene, items, dot: bool) -> list[tuple]:
    text, acc = _colors(sc)
    out = []
    for s in items:
        if isinstance(s, str):
            out.append((s, INTER, REG, text))
        elif "b" in s:
            out.append((s["b"], INTER, BOLD, _col(sc, s.get("color"))))
        else:
            out.append((s.get("r", s.get("text", "")), INTER, REG, _col(sc, s.get("color"))))
    if dot:
        out.append((".", INTER, BOLD, acc))
    return out


def c_typed(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    spans = _spans(sc, c["spans"], bool(c.get("dot")))
    t0 = _tref(ctx, c.get("at"), sc, sc.start)
    letters = sum(len(t.replace(" ", "")) for t, *_ in spans)
    t1 = _tref(ctx, c.get("to"), sc, None)
    if t1 is None:
        t1 = t0 + float(c.get("dur", TYPE_S * letters))
    until = _tref(ctx, c.get("until"), sc, sc.end)
    keys = None
    if c.get("shrink"):
        s0, s1 = (_tref(ctx, x, sc) for x in c["shrink"])
        keys = [{"t": 0, "scale": 1.0, "easing": "linear"},
                {"t": round(s0 - t0, 3), "scale": 1.0, "easing": "in_out_cubic"},
                {"t": round(s1 - t0, 3), "scale": SHRINK}]
    ex = mv("fade", 0.15, "in_cubic") if c.get("exit") == "fade" else None
    _typed(ctx, st, spans, t0, t1, float(c["y"]), float(c["size"]), x=float(c.get("x", 0.5)), left=c.get("left"),
           end=until, caret=_colors(sc)[1] if c.get("caret") else None, caret_hold=float(c.get("hold", 0.5)),
           exit=ex, keys=keys, why=c.get("why", "typed title"), gain=float(c.get("gain", KEY_DB)))
    if c.get("shrink"):
        _click(ctx, st, s0, -18.0, "mouse click: title shrinks out (section close)")
    if c.get("boom"):
        _sfx(ctx, BOOM, t1 - BOOM_PEAK, BOOM_DB, "impact", "low boom: the single biggest reveal")


def c_label(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    t0 = _tref(ctx, c.get("at"), sc, sc.start)
    size = float(c.get("size", 0.022))
    _label(ctx, c["text"], float(c["x"]), float(c["y"]), _col(sc, c.get("color")), t0,
           _tref(ctx, c.get("until"), sc, sc.end), size=size, anchor=c.get("anchor", "center"),
           opacity=float(c.get("opacity", 0.75)), why=c.get("why", "label"), typed_in=bool(c.get("typed")))
    if c.get("typed"):
        n = int(c.get("clicks", min(10, len(c["text"].replace(" ", "")) + 1)))
        g = float(c.get("click_db", -26.0 if size >= 0.028 else -27.0))
        for k in range(n):
            _key(ctx, st, t0 + k * 0.25 / n, g)


def c_guides(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    y0, y1 = c["y"]
    _guides(ctx, y0, y1, _tref(ctx, c.get("at"), sc, sc.start), _tref(ctx, c.get("until"), sc, sc.end),
            _col(sc, c.get("color")), nodes=tuple(c.get("nodes", ())), why=c.get("why", "hairline guides"))


def c_dots(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    _dots(ctx, float(c["x"]), float(c["y"]), float(c["d"]), _tref(ctx, c.get("at"), sc, sc.start),
          _tref(ctx, c.get("until"), sc, sc.end), color=c.get("color", DOTS_ON[sc.field]),
          opacity=float(c.get("opacity", 0.35)), why=c.get("why", "dotted circle"))


def c_rect(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    t0 = _tref(ctx, c.get("at"), sc, sc.start)
    ent = mv(*c["enter"]) if c.get("enter") else None
    _rect(ctx, t0, _tref(ctx, c.get("until"), sc, sc.end), float(c["x"]), float(c["y"]), float(c["w"]),
          float(c["h"]), _col(sc, c.get("fill")), c.get("why", "flat block"), enter=ent, z=int(c.get("z", 4)),
          opacity=float(c.get("opacity", 1.0)))
    if c.get("ui"):
        _ui(ctx, t0)


def c_line(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    _line(ctx, _tref(ctx, c.get("at"), sc, sc.start), _tref(ctx, c.get("until"), sc, sc.end),
          c.get("why", "hairline"), float(c["x"]), float(c["y"]), c["points"], _col(sc, c.get("color")),
          width=c.get("width", 2), cap=c.get("cap", "butt"), opacity=c.get("opacity"), arrow=bool(c.get("arrow")),
          draw=tuple(c.get("draw", (0.35, "out_cubic"))), z=int(c.get("z", 3)))


def c_steps(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    """Three steps rise (UI click each, numbered 01-03), the top one turns accent, an arrow draws up the steps."""
    text, acc = _colors(sc)
    base = float(c.get("base", 0.47))
    t_at = _tref(ctx, c.get("at"), sc, sc.start)
    bars = c.get("bars", [[0.3, 0.06], [0.5, 0.11], [0.7, 0.16]])
    for k, (x, h) in enumerate(bars):
        t = t_at + k * 0.12
        _rect(ctx, t, sc.end, x, base - h / 2, 0.16, h, text, f"diagram step {k + 1} rises")
        _ui(ctx, t, "ui click: step rises")
        _label(ctx, f"{k + 1:02d}", x, base + 0.018, text, t, sc.end, size=0.024, why=f"step number {k + 1:02d}")
    if c.get("highlight") is not None:
        t = _tref(ctx, c["highlight"], sc)
        x, h = bars[-1]
        _rect(ctx, t, sc.end, x, base - h / 2, 0.16, h, acc, "top step turns accent", z=5,
              enter=mv("wipe_up", 0.2, "out_expo"))
        _ui(ctx, t, "ui click: top step turns accent")
    if c.get("arrow") is not None:
        _line(ctx, _tref(ctx, c["arrow"], sc), sc.end, "arrow draws up the steps", 0.16, base - 0.04,
              [[0, 0], [0.22, -0.055], [0.44, -0.13], [0.68, -0.21]], text, width=3, cap="round", arrow=True,
              draw=(0.4, "in_out_cubic"), z=6)


def c_swap(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    """3D roll swap: each word rolls in (flip) and the next one rolls it out, a mouse click per roll."""
    text, acc = _colors(sc)
    size, y, x = float(c.get("size", 0.16)), float(c.get("y", 0.36)), float(c.get("x", 0.5))
    ws = c["words"]
    ts = [_tref(ctx, w.get("at"), sc, sc.start) for w in ws]
    for k, w in enumerate(ws):
        word = w.get("text") or clean(ctx.words[int(w["w"])]["text"]).capitalize()
        spans = [{"text": word, "font": INTER, "weight": BOLD, "size": size, "color": text, "tracking": -0.02}]
        if w.get("dot"):
            spans.append({"text": ".", "font": INTER, "weight": BOLD, "size": size, "color": acc})
        last = k == len(ws) - 1
        _el(ctx, "text", ts[k], sc.end if last else ts[k + 1], f"3D roll swap: {word}", layer=STAGE, z=6, x=x, y=y,
            props={"spans": spans, "align": "center", "line_height": 1.0},
            enter=mv("flip", 0.22, "out_cubic"), exit=NONE if last else mv("flip", 0.16, "in_cubic"))
    for t in ts:
        _click(ctx, st, t, -16.0, "mouse click: 3D roll swap")


def c_divider(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    text, acc = _colors(sc)
    t = _tref(ctx, c.get("at"), sc, sc.start)
    y, x0, x1 = float(c.get("y", 0.36)), float(c.get("x0", 0.1)), float(c.get("x1", 0.9))
    _line(ctx, t - 0.04, sc.end, "hairline divider", x0, y, [[0, 0], [round(x1 - x0, 4), 0]], text, opacity=0.6,
          draw=(0.35, "out_cubic"))
    _rect(ctx, t, sc.end, (x0 + x1) / 2, y, 0.014, round(0.014 * _ar(ctx), 4), acc, "accent node on the divider",
          z=4, enter=mv("pop", 0.16, "out_back"))
    _ui(ctx, t, "ui click: divider node")


def c_bars(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    text, acc = _colors(sc)
    x0, x1 = float(c.get("x0", 0.12)), float(c.get("x1", 0.88))
    for k, it in enumerate(c["items"]):
        a, b = it["w"]
        lab = it.get("text") or f"{ctx.words[a]['text'].capitalize()} {ctx.words[b]['text'].strip('.,')}"
        y, fill_to = float(it["y"]), float(it["fill"])
        col = acc if it.get("accent") else text
        _typed(ctx, st, [(lab, INTER, REG, text)], ctx.T(a), ctx.T(b) + 0.12, y, 0.05, left=x0, end=sc.end,
               why=f"bar label typed: {lab}", gain=-24.0)
        _label(ctx, f"{k + 1:02d}", x1, y, text, ctx.T(a), sc.end, size=0.024, anchor="right", why="bar number")
        _line(ctx, ctx.T(a), sc.end, "bar track hairline", x0, y + 0.035, [[0, 0], [x1 - x0, 0]], text,
              opacity=0.35, draw=(0.3, "out_cubic"))
        _rect(ctx, ctx.T(b) - 0.02, sc.end, (x0 + fill_to) / 2, y + 0.035, fill_to - x0, 0.011, col,
              f"bar fill grows on '{ctx.words[b]['text']}'", enter=mv("wipe_right", 0.4, "out_cubic"))
        _ui(ctx, ctx.T(b) - 0.02, "ui click: bar fills")


SLOT = {0: (0.0, 1.0, 1.0), 1: (0.05, 0.86, 0.42), 2: (0.094, 0.74, 0.2), 3: (0.128, 0.64, 0.08)}


def _slot_state(s):
    """(dy, scale, opacity) for a wheel slot; fractional slots interpolate, beyond 3 fades out."""
    a = abs(s)
    if a > 3:
        dy, sc_, op = 0.15, 0.6, 0.0
    else:
        lo, hi = int(a), min(3, int(a) + 1)
        f = a - lo
        dy, sc_, op = (SLOT[lo][j] * (1 - f) + SLOT[hi][j] * f for j in range(3))
    return (dy if s > 0 else -dy), sc_, op


def c_wheel(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    """Word wheel: lead words on the left (roll swaps), the spoken options on a cyclic wheel that steps so the
    spoken item lands on the active line (mouse click 0.16 s before + a tick 0.08 s before each word)."""
    text, acc = _colors(sc)
    wx, wy, lead_r = float(c.get("x", 0.43)), float(c.get("y", 0.36)), float(c.get("lead_x", 0.385))
    leads = c.get("leads") or []
    lts = [_tref(ctx, ld.get("at"), sc, sc.start + 0.02) for ld in leads]
    for k, ld in enumerate(leads):
        txt = ld["text"]
        t1 = lts[k + 1] if k + 1 < len(leads) else sc.end
        tw = _text_w(txt, INTER, REG, 0.045)
        _el(ctx, "text", lts[k], t1, f"wheel lead word: {txt}", layer=STAGE, z=6, x=round(lead_r - tw / 2, 4), y=wy,
            props={"spans": [{"text": txt, "font": INTER, "weight": REG, "size": 0.045, "color": text}],
                   "align": "center", "line_height": 1.0},
            enter=mv("fade", 0.15) if k == 0 else mv("flip", 0.2, "out_cubic"),
            exit=mv("flip", 0.16, "in_cubic") if k + 1 < len(leads) else NONE)
    for t in lts[1:]:
        _click(ctx, st, t, -17.0, "mouse click: lead word rolls")
    if leads:
        _el(ctx, "shape", sc.start + 0.1, sc.end, "accent dot beside the lead word", layer=STAGE, z=6,
            x=round(lead_r + 0.02, 4), y=round(wy + 0.002, 4), width=0.013, height=round(0.013 * _ar(ctx), 4),
            props={"kind": "circle"}, style={"fill": acc}, enter=mv("pop", 0.16, "out_back"), exit=NONE)
    items = [it["text"] for it in c["items"]]
    steps_t = [_tref(ctx, it.get("at"), sc) for it in c["items"]]
    N = len(items)
    seq = [items[(k - 2) % N] for k in range(N + 6)]       # cyclic wheel (spoken items only)
    for k, name in enumerate(seq):
        kf = []
        for step in range(N + 1):    # step 0 = before the first item (wheel parked half a slot early)
            s = k - 1 - step - (0.5 if step == 0 else 0)
            t_rel = 0.0 if step == 0 else steps_t[step - 1] - sc.start
            dy, scl, op = _slot_state(s)
            if step == 0 and abs(s) < 0.6:
                op = min(op, 0.55)
            tw = _text_w(name, INTER, 500, 0.048) * scl
            if step:
                prev = kf[-1]
                kf.append({"t": round(t_rel - 0.16, 3), "x": prev["x"], "y": prev["y"], "scale": prev["scale"],
                           "opacity": prev["opacity"], "easing": "in_out_cubic"})
            kf.append({"t": round(max(0.0, t_rel + (0.14 if step else 0)), 3), "x": round(wx + tw / 2, 4),
                       "y": round(wy + dy, 4), "scale": scl, "opacity": op, "easing": "in_out_cubic"})
        _el(ctx, "text", sc.start + 0.02, sc.end, f"word wheel option: {name}", layer=STAGE, z=6, x=kf[0]["x"],
            y=kf[0]["y"], props={"spans": [{"text": name, "font": INTER, "weight": 500, "size": 0.048,
                                            "color": text}], "align": "center", "line_height": 1.0},
            enter=mv("fade", 0.2), exit=NONE, keyframes=kf)
    for t in steps_t:
        _click(ctx, st, t - 0.16, -17.0, "mouse click: wheel steps to the spoken item")
        _sfx(ctx, MOUSE[3], t - 0.08, -22.0, "click", "wheel tick")


# approved finale: circles top / left / right / bottom of the centre, labels just inside each circle
CIRCLE_POS = {"top": (0, -1, 0.0, -0.15), "left": (-1, 0, -0.28, -0.043), "right": (1, 0, 0.28, -0.043),
              "bottom": (0, 1, 0.0, 0.153)}
CIRCLE_ORDER = {2: ("left", "right"), 3: ("top", "left", "right"), 4: ("top", "left", "right", "bottom")}


def c_circles(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    text, _ = _colors(sc)
    AR = _ar(ctx)
    cx, cy, d, off = float(c.get("x", 0.5)), float(c.get("y", 0.435)), float(c.get("d", 0.34)), float(c.get("off", 0.165))
    t_at = _tref(ctx, c.get("at"), sc, sc.start)
    until = _tref(ctx, c.get("until"), sc, sc.end)
    labs = list(c["items"])[:4]
    for k, (lab, pos) in enumerate(zip(labs, CIRCLE_ORDER.get(len(labs), ("top",)))):
        ux, uy, lx, ly = CIRCLE_POS[pos]
        t = t_at + k * float(c.get("stagger", 0.22))
        _dots(ctx, cx + ux * off, cy + uy * off * AR, d, t, until, color=c.get("color", DOTS_ON[sc.field]),
              opacity=float(c.get("opacity", 0.55)), why=f"circle: {lab}")
        _ui(ctx, t, "ui click: circle pops in")
        _label(ctx, lab, cx + lx, cy + ly, text, t + 0.08, until, size=0.022, why=f"circle label: {lab}")


def c_click(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    _click(ctx, st, _tref(ctx, c.get("at"), sc, sc.start), float(c.get("gain", FLIP_DB)), c.get("why", "mouse click"))


def c_ui(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    _ui(ctx, _tref(ctx, c.get("at"), sc, sc.start), c.get("why", "ui click"), float(c.get("gain", UI_DB)))


def c_boom(ctx: Ctx, st: _State, sc: Scene, c: dict) -> None:
    """Boom whose swell PEAKS at `at`."""
    _sfx(ctx, BOOM, _tref(ctx, c.get("at"), sc, sc.start) - BOOM_PEAK, float(c.get("gain", BOOM_DB)), "impact",
         c.get("why", "low boom: the single biggest reveal"))


COMPONENTS = {"typed": c_typed, "label": c_label, "guides": c_guides, "dots": c_dots, "rect": c_rect,
              "line": c_line, "steps": c_steps, "swap": c_swap, "divider": c_divider, "bars": c_bars,
              "wheel": c_wheel, "circles": c_circles, "click": c_click, "ui": c_ui, "boom": c_boom}


def prepare(project, beats: dict | None = None, version: int | None = None, **kw) -> dict:
    """Layout preparation (plates, assets, two-source base); see _swiss_prep.prepare."""
    from ._swiss_prep import prepare as _prepare
    return _prepare(project, beats, version, **kw)


def finalize(project, version: int | None = None) -> int:
    """After the plan is applied: pin the masks + true peak -1.5 dBTP; see _swiss_prep.finalize."""
    from ._swiss_prep import finalize as _finalize
    return _finalize(project, version)


SPEC = StyleSpec(
    id="swiss_split", label="Swiss Split", skill="swiss-split",
    captions_default="swiss_typed",
    captions_allowed=["swiss_typed"],
    effects_default=[],
    before=before, after=after,
    own_captions={"swiss_typed": swiss_typed},
    punch_scale=None, texture=(0.0, 0.0),
)
