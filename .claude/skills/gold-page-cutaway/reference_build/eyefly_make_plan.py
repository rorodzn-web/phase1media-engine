"""Premium Reel - full EyeFly talking head (Eric Edmeades, 'Welcome to the masterclass', 32.68 s after pacing).

Owner brief 2026-11-30: premium reel style; cut away from the speaker to blank textured pages that carry the
captions / diagrams; big-caption colour chosen for the composition; face-tracked 9:16 crop with extended headroom
(plate: footage_src/eyefly/make_plate.py). The 0-7 s sample (make_plan_sample.py) was approved ("looks good") and is
kept as is; this file continues the same system to the end.

Colour: honey gold (#FFE07A -> #F5A524, soft glow) for heroes on the plate, deep gold (#E0A21C -> #B97409) on paper;
white (plate) / ink #141414 (paper) neutrals. League Spartan 900 heroes, Poppins support/micro.

Timeline (after the auto pacing cut: c001 0-10.12 | c002 10.12-29.10 | c003 29.10-32.68):
  SH1  0.00- 2.38  Welcome to the / MASTERCLASS (behind head)                         [approved sample]
  PG1  2.38- 5.22  all about how to / BUILD / a successful / COACHING PRACTICE + steps [approved sample]
  SH2  5.22-10.12  EXCITED / My name is ERIC EDMEADES / I'll be your host / and here's WHY / I'm excited.
  PG2 10.12-13.62  Because if you're HERE (you-are-here pulse) right now -> it means that you're CURIOUS or INTRIGUED
                   (page covers the jump cut at 10.12)
  SH3 13.62-20.48  either GROWING your existing coaching practice or STARTING ONE / ... / you and I have something
                   IN COMMON / and that is that
  PG3 20.48-24.76  you like to HELP PEOPLE / you want to help people have / BETTER RESULTS, BETTER PERFORMANCE (bars)
  SH4 24.76-29.10  minimal numbered list behind the head: 01 BUSINESS 02 HEALTH & FITNESS 03 RELATIONSHIP 04 PARENTING
  PG4 29.10-32.68  ULTIMATELY / what you want to do is / HELP PEOPLE HAVE / a better / QUALITY OF LIFE + hub diagram
                   (the four list areas link into one gold hub); page covers the cut at 29.10 and holds to the end
Sound: approved iPhone taps on small words (-12 plate / -14 paper), whoosh on page in/out, subtle impact on heroes.
No music (none supplied / licensed for this job).
Run: ..\\..\\.venv\\Scripts\\python.exe -I make_plan.py -> plan.json -> p1m timeline batch eyefly-reel plan.json
"""
import json
from pathlib import Path

from p1m.graphics.effects import _text_w
from p1m.project import LIBRARY_ROOT

HERE = Path(__file__).parent
BASE = "v0008"
TL = json.loads((HERE / "timelines" / f"{BASE}.json").read_text(encoding="utf-8"))
W = [w for it in TL["captions"]["items"] for w in it["words"]]
T = [w["start"] for w in W]
END = 32.68
REAL = LIBRARY_ROOT / "sfx" / "real"
PAPER = str((HERE / "assets" / "paper_light.jpg").resolve())
WHOOSH = REAL / "swoosh_air_qubodup.mp3"     # peak at 0.10 s

GOLD = {"colors": ["#FFE07A", "#F5A524"], "angle": 90}
GOLD_GLOW = "#F5A52466"
DEEP_GOLD = {"colors": ["#E0A21C", "#B97409"], "angle": 90}
WHITE, INK = "#FFFFFF", "#141414"
HERO_F, SUP_F = "League Spartan", "Poppins"
F = 1 / 30

steps = []


def S(op, why, **args):
    if op == "add_camera_move":
        args["reason"] = why
    steps.append({"op": op, "args": args, "why": why})


S("add_effect", "minimal vignette", effect="vignette", params={"start": 0.0, "end": END, "strength": 0.16})
S("add_effect", "minimal film grain (also textures the paper pages)", effect="grain",
  params={"start": 0.0, "end": END, "opacity": 0.07})

# ------------------------------------------------------------------ camera: head top kept at output y = H_T
HT, H_T = 0.234, 0.255
PUNCH, EO = "ease_out_back", "ease_out"


def K(t, s, e="ease_in_out"):
    a = 0.4 if abs(s - 1) < 1e-6 else (H_T - HT * s) / (1 - s)
    return {"t": round(t, 3), "scale": s, "anchor": [0.5, round(min(max(a, 0.0), 1.0), 4)], "easing": e}


def cam(why, start, end, keys):
    S("add_camera_move", why, kind="keyframes", start=start, end=end, keys=[K(t, s, *e) for t, s, *e in keys])


# ------------------------------------------------------------------ helpers
n = [0]


def el(kind, start, end, why, **kw):
    n[0] += 1
    e = {"id": f"ey{n[0]:03d}", "type": kind, "start": round(start, 3), "end": round(end, 3), "reason": why}
    e.update(kw)
    S("add_graphic", why, element=e)
    return e


def mv(preset, dur, ease="out_expo", blur=16, dist=0.09, mb=False):
    return {"preset": preset, "duration": dur, "easing": ease, "blur": blur, "distance": dist, "motion_blur": mb}


NONE = {"preset": "none", "duration": 0}
SH_PLATE = {"x": 0, "y": 4, "blur": 14, "color": "rgba(0,0,0,0.45)"}
SH_PAPER = {"x": 0, "y": 4, "blur": 14, "color": "rgba(0,0,0,0.14)"}


def span(text, size, font, weight, color=None, grad=None, glow=None, shadow=SH_PLATE, tracking=-0.02):
    sp = {"text": text, "font": font, "weight": weight, "size": size, "tracking": tracking, "shadow": shadow}
    if grad:
        sp["gradient"] = grad
    else:
        sp["color"] = color
    if glow:
        sp["glow"] = glow
    return sp


def word(text, start, end, x, y, size, *, font=SUP_F, weight=700, color=WHITE, grad=None, glow=None,
         layer="foreground", enter=None, exit=None, keys=None, z=4, shadow=SH_PLATE, why="", opacity=1.0):
    kw = dict(layer=layer, z=z, x=round(x, 4), y=round(y, 4), opacity=opacity,
              props={"spans": [span(text, size, font, weight, color, grad, glow, shadow)], "align": "center",
                     "line_height": 1.25},
              enter=enter or mv("blur", 0.12, blur=14), exit=exit or NONE)
    if keys:
        kw["keyframes"] = keys
    return el("text", start, end, why or f"'{text}'", **kw)


TAPS = []


def line(idx, y, size, end, *, x_center=0.5, color=WHITE, font=SUP_F, weight=700, exit=None, shadow=SH_PLATE,
         z=4, why="micro", tap=-12.0, labels=None, starts=None):
    """Spoken words idx (list of word indices) laid out on one line, each on its own onset (word-by-word build)."""
    texts = labels or [W[i]["text"] for i in idx]
    t0s = starts or [T[i] for i in idx]
    sp = _text_w(" ", font, weight, size)
    ws = [_text_w(t, font, weight, size) for t in texts]
    x = x_center - (sum(ws) + sp * (len(ws) - 1)) / 2
    for t, t0, wd in zip(texts, t0s, ws):
        word(t, max(0.0, t0 - 0.02), end, x + wd / 2, y, size, font=font, weight=weight, color=color, shadow=shadow,
             z=z, exit=exit or mv("blur", 0.1, "in_cubic", blur=12), why=f"{why}: '{t}' on its onset")
        x += wd + sp
    if tap is not None:
        TAPS.extend((t0, tap) for t0 in t0s)


def fit(text, width, font=HERO_F, weight=900):
    return round(width / _text_w(text, font, weight, 1.0), 4)


# entrance / exit pairs, rotated so consecutive heroes never share a move (owner rule)
MOVES = [(mv("zoom_through", 0.22), mv("slide_right", 0.14, "in_expo", dist=0.12)),
         (mv("stretch", 0.22), mv("drop", 0.14, "in_expo", dist=0.10)),
         (mv("slide_left", 0.2, dist=0.12), mv("rise", 0.14, "in_expo", dist=0.10)),
         (mv("rise", 0.2, dist=0.10), mv("slide_left", 0.14, "in_expo", dist=0.12)),
         (mv("swing", 0.26, "out_back"), mv("zoom_through", 0.18, "in_expo")),
         (mv("drop", 0.2, dist=0.10), mv("slide_right", 0.14, "in_expo", dist=0.12))]


def hero(text, start, end, *, y=0.252, width=0.86, gold=True, hold=False, impact=True, why="hero", move=0):
    ent, ext = MOVES[move]
    e = word(text, start, end, 0.5, y, fit(text, width), font=HERO_F, weight=900,
             grad=GOLD if gold else None, color=None if gold else WHITE,
             glow={"color": GOLD_GLOW if gold else "#FFFFFF33", "blur": 14}, layer="behind_subject", z=4,
             enter=ent, exit=NONE if hold else ext,
             why=f"{why}: {text} ({'honey gold' if gold else 'white'}) behind his head (SAM 2 matte)")
    if impact:
        e["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -18}]
    return e


def page(t0, t1, why, slide_out=True):
    keys = [{"t": 0, "x": 1.5, "easing": "out_expo"}, {"t": 0.2, "x": 0.5}]
    if slide_out:
        keys += [{"t": round(t1 - t0 - 0.18, 3), "x": 0.5, "easing": "in_expo"}, {"t": round(t1 - t0, 3), "x": -0.5}]
    el("media", t0, t1, f"cutaway page: {why}", layer="foreground", z=10, x=0.5, y=0.5, width=1.0, height=1.0,
       props={"src": PAPER, "kind": "image", "fit": "cover", "radius": 0},
       style={"shadow": {"x": 0, "y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}}, enter=NONE, exit=NONE, keyframes=keys)
    S("add_sfx", f"whoosh: page in ({why})", path=str(WHOOSH), at=round(max(0.0, t0 - 0.08), 3), gain_db=-15.0,
      tag="whoosh")
    if slide_out:
        S("add_sfx", f"whoosh: page out ({why})", path=str(WHOOSH), at=round(t1 - 0.18, 3), gain_db=-15.0,
          tag="whoosh")
    return t1 - 0.16 if slide_out else t1


OUT = mv("slide_left", 0.12, "in_expo", dist=0.14)
CHEST_Y = 0.725
SUP_Y = 0.158


def pword(text, start, end, y, width, *, gold=False, enter=None, why="page word", size=None, impact=False, x=0.5,
          exit=OUT):
    e = word(text, start, end, x, y, size or fit(text, width), font=HERO_F, weight=900,
             grad=DEEP_GOLD if gold else None, color=None if gold else INK, z=12, shadow=SH_PAPER,
             enter=enter or mv("zoom_through", 0.2), exit=exit, why=f"page: {text}")
    if impact:
        e["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -20}]
    return e


def pline(idx, y, size, end, *, weight=500, exit=OUT, labels=None, starts=None, why="page: small ink words"):
    line(idx, y, size, end, color=INK, weight=weight, shadow=SH_PAPER, z=12, exit=exit, why=why, tap=-14.0,
         labels=labels, starts=starts)


def rect(t0, t1, x, y, w, h, why, fill=INK, grad=None, enter=None, z=11):
    st = {"gradient": {"colors": grad["colors"], "angle": 180}} if grad else {
        "fill": fill, "shadow": {"x": 0, "y": 10, "blur": 24, "color": "rgba(0,0,0,0.18)"}}
    return el("shape", t0, t1, why, layer="foreground", z=z, x=x, y=round(y, 4), width=w, height=h,
              props={"kind": "rect"}, style=st, enter=enter or mv("wipe_up", 0.2, "out_expo"),
              exit=mv("fade", 0.1, "in_cubic"))


# =================================================================== SH1 0.00-2.38 (approved sample)
PG1_IN, PG1_OUT = 2.38, 5.22
cam("SH1 hook: slow push, punch-in as MASTERCLASS lands behind his head", 0.0, PG1_IN,
    [(0.0, 1.0), (T[3] - 0.08, 1.04), (T[3] + 0.14, 1.14, PUNCH), (PG1_IN, 1.16)])
line([0, 1, 2], SUP_Y, 0.062, PG1_IN, weight=500, exit=mv("slide_left", 0.14, "in_expo", dist=0.12),
     why="hook support (white, above the hero) - on frame 1", tap=None)
hero("MASTERCLASS", T[3] - 0.06, PG1_IN, y=0.262, width=0.90, why="hook hero", move=0)
line([4, 5, 6], CHEST_Y, 0.08, PG1_IN, why="chest micro")

# =================================================================== PG1 2.38-5.22 (approved sample)
pe = page(PG1_IN, PG1_OUT, "how to build a successful coaching practice")
pline([7, 8, 9, 10], 0.165, 0.062, pe, starts=[PG1_IN + 0.18, T[8], T[9], T[10]])
pword("BUILD", T[11] - 0.04, pe, 0.257, 0.80, impact=True)
pline([12, 13], 0.362, 0.075, pe, weight=700, why="page: support")
pword("COACHING", T[14] - 0.04, pe, 0.44, 0.84, gold=True, enter=mv("rise", 0.18, dist=0.06))
pword("PRACTICE", T[15] - 0.04, pe, 0.522, 0.84, gold=True, enter=mv("drop", 0.18, dist=0.06))
BASE_Y, BW = 0.79, 0.2
for i, (x, h) in enumerate(((0.28, 0.07), (0.5, 0.125), (0.72, 0.18))):
    rect(T[11] + i * 0.12, pe, x, BASE_Y - h / 2, BW, h, f"diagram step {i + 1} rises (build)")
rect(T[15] - 0.02, pe, 0.72, BASE_Y - 0.09, BW, 0.18, "diagram: top step turns gold on 'practice'", grad=DEEP_GOLD,
     enter=mv("wipe_up", 0.18, "out_expo"))
el("line", T[13] - 0.02, pe, "diagram: arrow climbs the steps on 'successful'", layer="foreground", z=13,
   x=0.14, y=0.712, props={"points": [[0, 0], [0.24, -0.066], [0.46, -0.146], [0.72, -0.226]], "arrow": True},
   style={"color": INK, "width": 9, "cap": "round"}, enter=mv("draw", 0.42, "in_out_cubic"),
   exit=mv("fade", 0.1, "in_cubic"))

# =================================================================== SH2 5.22-10.12
PG2_IN = 10.12
cam("SH2: punch on 'excited', pull out for the name, punch on 'why'", PG1_OUT, PG2_IN,
    [(PG1_OUT, 1.08), (T[19] - 0.08, 1.09), (T[19] + 0.14, 1.22, PUNCH), (T[26] - 0.1, 1.23),
     (T[29] + 0.1, 1.06, EO), (T[37] - 0.1, 1.08), (T[37] + 0.12, 1.20, PUNCH), (PG2_IN, 1.22)])
line([16, 17, 18], CHEST_Y, 0.08, T[19] - 0.02, why="chest micro")
hero("EXCITED", T[19] - 0.06, T[26] - 0.02, y=0.25, width=0.80, why="hero", move=1)
line([20, 21, 22, 23], CHEST_Y, 0.08, T[24] - 0.02, why="chest micro")
line([24, 25], CHEST_Y, 0.08, T[26] - 0.02, why="chest micro")
line([26, 27, 28], SUP_Y, 0.062, T[35] - 0.04, weight=500, why="name support (white, above the head)")
hero("ERIC EDMEADES", T[29] - 0.06, T[35] - 0.04, y=0.25, width=0.90, gold=False, why="name", move=2)
line([31, 32, 33, 34], CHEST_Y, 0.08, T[35] - 0.04, why="chest micro")
line([35, 36], SUP_Y, 0.062, PG2_IN, weight=500, why="support above the head")
hero("WHY", T[37] - 0.06, PG2_IN, y=0.25, width=0.46, why="hero", move=3)
line([38, 39], CHEST_Y, 0.08, PG2_IN, why="chest micro")

# =================================================================== PG2 10.12-13.62 (covers the jump cut at 10.12)
PG2_OUT = 13.62
pe = page(PG2_IN, PG2_OUT, "because if you're here right now / curious or intrigued")
A_END = T[46] - 0.06                       # 2a clears when 'it means that...' starts
pline([40, 41, 42], 0.165, 0.062, A_END, starts=[PG2_IN + 0.2, T[41], T[42]])
pword("HERE", T[43] - 0.04, A_END, 0.262, 0.62, impact=True)
pline([44, 45], 0.37, 0.075, A_END, weight=700, why="page: 'right now'")
# you-are-here: a gold dot that lands with 'here' and rings pulsing out of it
el("shape", T[43], A_END, "diagram: you-are-here dot", layer="foreground", z=12, x=0.5, y=0.62, width=0.07,
   height=round(0.07 * 1080 / 1920, 4), props={"kind": "circle"},
   style={"gradient": {"colors": DEEP_GOLD["colors"], "angle": 180}},
   enter=mv("pop", 0.2, "out_back"), exit=mv("fade", 0.1, "in_cubic"))
for k, t in enumerate((T[43] + 0.05, T[44] + 0.05, T[45] + 0.05)):
    el("shape", t, min(t + 0.9, A_END), f"diagram: pulse ring {k + 1}", layer="foreground", z=11, x=0.5, y=0.62,
       width=0.1, height=round(0.1 * 1080 / 1920, 4), props={"kind": "ring"},
       style={"stroke": {"width": 5, "color": INK}}, enter=mv("fade", 0.06), exit=mv("fade", 0.1, "in_cubic"),
       keyframes=[{"t": 0, "scale": 1.0, "opacity": 0.9, "easing": "out_cubic"},
                  {"t": 0.85, "scale": 4.2, "opacity": 0.0}])
pline([46, 47, 48, 49], 0.165, 0.062, pe)
pword("CURIOUS", T[50] - 0.04, pe, 0.3, 0.78, gold=True, enter=mv("slide_left", 0.18, dist=0.1))
pline([51], 0.39, 0.075, pe, weight=700, why="page: 'or'")
pword("INTRIGUED", T[52] - 0.04, pe, 0.475, 0.84, gold=True, enter=mv("slide_right", 0.18, dist=0.1))
word("?", T[50], pe, 0.5, 0.69, 0.42, font=HERO_F, weight=900, color=INK, z=11, opacity=0.12, shadow=None,
     enter=mv("zoom_through", 0.24), exit=OUT, why="page: big faint question mark (curious / intrigued)")
pline([53], 0.56, 0.062, pe, why="page: 'about'")

# =================================================================== SH3 13.62-20.48
PG3_IN = 20.48
cam("SH3: punch on GROWING, punch on STARTING ONE, pull out, punch on IN COMMON", PG2_OUT, PG3_IN,
    [(PG2_OUT, 1.0), (T[55] - 0.1, 1.02), (T[55] + 0.12, 1.14, PUNCH), (T[61] - 0.1, 1.16),
     (T[61] + 0.12, 1.26, PUNCH), (T[63], 1.26), (T[66] + 0.2, 1.08, EO), (T[77] - 0.1, 1.10),
     (T[77] + 0.12, 1.22, PUNCH), (PG3_IN, 1.24)])
line([54], SUP_Y, 0.062, T[57] - 0.04, weight=500, why="support above the head")
hero("GROWING", T[55] - 0.06, T[60] - 0.04, y=0.25, width=0.80, why="hero", move=4)
line([56, 57], CHEST_Y, 0.08, T[58] - 0.02, why="chest micro")
line([58, 59], CHEST_Y, 0.08, T[60] - 0.02, why="chest micro")
line([60], SUP_Y, 0.062, T[63] - 0.04, weight=500, why="support above the head")
hero("STARTING ONE", T[61] - 0.06, T[63] - 0.04, y=0.25, width=0.90, why="hero", move=5)
line([63, 64, 65], CHEST_Y, 0.08, T[66] - 0.02, why="chest micro")
line([66, 67], CHEST_Y, 0.08, T[68] - 0.02, why="chest micro")
line([68, 69, 70, 71], CHEST_Y, 0.08, T[72] - 0.02, why="chest micro")
line([72, 73, 74, 75, 76], SUP_Y, 0.058, T[79] - 0.04, weight=500, why="support above the head")
hero("IN COMMON", T[77] - 0.06, T[79] - 0.04, y=0.25, width=0.86, gold=False, why="hero", move=0)
line([79, 80, 81, 82], CHEST_Y, 0.08, PG3_IN, why="chest micro")

# =================================================================== PG3 20.48-24.76
PG3_OUT = 24.76
pe = page(PG3_IN, PG3_OUT, "help people have better results / better performance")
pline([83, 84, 85], 0.165, 0.062, pe, starts=[PG3_IN + 0.2, T[84], T[85]])
pword("HELP", T[86] - 0.04, pe, 0.255, 0.56, impact=True)
pword("PEOPLE", T[87] - 0.04, pe, 0.345, 0.76, gold=True, enter=mv("rise", 0.18, dist=0.06))
pline([88, 89, 90, 91, 92, 93, 94], 0.43, 0.052, pe, why="page: 'that you want to help people have'")
# two bars grow left -> right; the second is longer, deep gold. No numbers: only what is said.
LX = 0.12
for k, (a, b, y, bw, gold) in enumerate(((95, 96, 0.52, 0.52, False), (97, 98, 0.65, 0.76, True))):
    label = f"{W[a]['text']} {W[b]['text']}".upper().strip(".,").replace(",", "")
    sz = 0.068
    lw = _text_w(label, HERO_F, 900, sz)
    word(label, T[a] - 0.04, pe, LX + lw / 2, y, sz, font=HERO_F, weight=900, color=INK, z=12, shadow=SH_PAPER,
         enter=mv("slide_right", 0.16, dist=0.08), exit=OUT, why=f"page: bar label {label}")
    st = {"gradient": {"colors": DEEP_GOLD["colors"], "angle": 90}} if gold else {"fill": INK}
    el("shape", T[b] - 0.02, pe, f"diagram: bar for {label} grows", layer="foreground", z=11,
       x=LX + bw / 2, y=round(y + 0.055, 4), width=bw, height=0.04, props={"kind": "rect"}, style=st,
       enter=mv("wipe_right", 0.36, "out_cubic"), exit=mv("fade", 0.1, "in_cubic"))

# =================================================================== SH4 24.76-29.10 minimal numbered list
PG4_IN = 29.10
items = [("BUSINESS", [99, 100, 101], 102), ("HEALTH & FITNESS", [103, 104, 105], 106),
         ("RELATIONSHIP", [109, 110, 111], 112), ("PARENTING", [113, 114, 115], 116)]
cam("SH4 list: a size change on every item (push, push, pull, punch)", PG3_OUT, PG4_IN,
    [(PG3_OUT, 1.04), (T[102] - 0.1, 1.05), (T[102] + 0.12, 1.14, PUNCH), (T[106] - 0.1, 1.15),
     (T[106] + 0.12, 1.22, PUNCH), (T[112] - 0.1, 1.22), (T[112] + 0.16, 1.08, EO), (T[116] - 0.1, 1.09),
     (T[116] + 0.12, 1.22, PUNCH), (PG4_IN, 1.24)])
for k, (label, sup, hi) in enumerate(items):
    nxt = T[items[k + 1][1][0]] - 0.04 if k + 1 < len(items) else PG4_IN
    word(f"{k + 1:02d}", T[sup[0]] - 0.02, nxt, 0.5, 0.105, 0.068, font=HERO_F, weight=900, grad=GOLD,
         enter=mv("drop", 0.14, dist=0.05), exit=mv("fade", 0.08, "in_cubic"), why=f"list number {k + 1:02d}")
    line(sup, SUP_Y, 0.058, nxt, weight=500, why=f"list item {k + 1} connective")
    hero(label, T[hi] - 0.06, nxt, y=0.25, width=0.86 if len(label) > 9 else 0.72, why=f"list item {k + 1}",
         move=[2, 4, 1, 3][k])
line([117], CHEST_Y, 0.08, PG4_IN, why="chest micro: 'style'")

# =================================================================== PG4 29.10-32.68 finale + hub (holds to the end)
pe = page(PG4_IN, END, "help people have a better quality of life (hub)", slide_out=False)
FIN = NONE
pword("ULTIMATELY", T[118] - 0.04, pe, 0.17, 0.62, enter=mv("stretch", 0.2), exit=FIN)
pline([119, 120, 121, 122, 123, 124], 0.235, 0.056, pe, exit=FIN)
pline([125, 126, 127], 0.3, 0.085, pe, weight=700, exit=FIN, why="page: 'help people have'")
pline([128, 129], 0.37, 0.062, pe, exit=FIN, why="page: 'a better'")
pword("QUALITY OF LIFE", T[130] - 0.04, pe, 0.445, 0.88, gold=True, enter=mv("zoom_through", 0.22), exit=FIN,
      impact=True)
# hub: the four areas he listed connect into one gold centre on 'quality of life'
CX, CY = 0.5, 0.665
sat = [("BUSINESS", 0.24, 0.56), ("HEALTH", 0.76, 0.56), ("RELATIONSHIP", 0.24, 0.775), ("PARENTING", 0.76, 0.775)]
for k, (lab, x, y) in enumerate(sat):
    t = T[125] + k * 0.15
    word(lab, t, pe, x, y, 0.056, font=HERO_F, weight=900, color=INK, z=13, shadow=SH_PAPER,
         enter=mv("pop", 0.18, "out_back"), exit=FIN, why=f"hub satellite: {lab}")
    dx, dy = CX - x, (CY - y) * 1920 / 1080           # line offsets are in frame-WIDTH units
    sx, sy = x + dx * 0.36, y + (CY - y) * 0.36
    el("line", T[129] + k * 0.06, pe, f"hub line {lab} -> centre", layer="foreground", z=12, x=round(sx, 4),
       y=round(sy, 4), props={"points": [[0, 0], [round(dx * 0.42, 4), round(dy * 0.42, 4)]]},
       style={"color": INK, "width": 7, "cap": "round"}, enter=mv("draw", 0.3, "in_out_cubic"), exit=FIN)
el("shape", T[130] - 0.02, pe, "hub centre: gold circle (quality of life)", layer="foreground", z=13, x=CX, y=CY,
   width=0.18, height=round(0.18 * 1080 / 1920, 4), props={"kind": "circle"},
   style={"gradient": {"colors": DEEP_GOLD["colors"], "angle": 180},
          "shadow": {"x": 0, "y": 10, "blur": 30, "color": "rgba(185,116,9,0.35)"}},
   enter=mv("pop", 0.24, "out_back"), exit=FIN)
el("shape", T[130] + 0.1, pe, "hub centre pulse ring", layer="foreground", z=12, x=CX, y=CY, width=0.18,
   height=round(0.18 * 1080 / 1920, 4), props={"kind": "ring"}, style={"stroke": {"width": 5, "color": "#B97409"}},
   enter=mv("fade", 0.06), exit=FIN,
   keyframes=[{"t": 0, "scale": 1.0, "opacity": 0.9, "easing": "out_cubic"}, {"t": 1.0, "scale": 2.4, "opacity": 0.0}])

# ------------------------------------------------------------------ approved real iPhone taps, rotated, >= 70 ms apart
last = -1.0
for k, (t, g) in enumerate(sorted(TAPS)):
    t = max(t, last + 0.07)
    last = t
    S("add_sfx", f"word tap {k}", path=str(REAL / f"iphone_typing_caitlin_0{k % 6 + 1}.wav"), at=round(t, 3),
      gain_db=g, tag="tick")

plan = {"name": "EyeFly premium reel (full 32.68 s)", "steps": steps}
(HERE / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
print(len(steps), "steps,", len(TAPS), "taps")
