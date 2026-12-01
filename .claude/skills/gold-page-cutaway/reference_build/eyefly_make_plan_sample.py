"""Premium Reel sample (first 7.02 s) for the EyeFly talking head (Eric Edmeades, 'Welcome to the masterclass').

Owner brief 2026-11-30: premium reel style; ALSO cut away from the speaker to blank textured pages that carry the
captions / a diagram; big-caption colour chosen for this composition (not necessarily orange/blue); face-tracked 9:16
crop with extended headroom so the behind-the-head words fit (plate: footage_src/eyefly/make_plate.py).

Colour: cool grey cyclorama + black polo + warm skin -> one warm accent family, HONEY GOLD (#FFE07A -> #F5A524) with a
soft glow on the plate; on the light paper pages a DEEP GOLD (#E0A21C -> #B97409) so it holds contrast on paper.
Neutral = white on the plate, ink (#141414) on paper. Fonts: League Spartan 900 (heroes), Poppins (support/micro).

Beat sheet (s):
  SH1 0.00-2.38  'Welcome to the' (support, white, builds from frame 1) / MASTERCLASS (gold hero, BEHIND his head,
                 punch-in) / chest micro 'This masterclass is'
  PG  2.38-5.22  textured paper page slides in: 'all about how to' / BUILD (ink slam) / 'a successful' /
                 COACHING PRACTICE (deep gold) + diagram: 3 ink step blocks rise on build, an arrow draws up the steps on
                 'successful', the top step turns gold on 'practice'. Page slides out on 'and'.
  SH2 5.22-7.02  chest micro 'and I'm really' / EXCITED (gold hero behind the head, punch-in) / 'to be sharing it' /
                 'with you.'
Sound: approved iPhone taps on the small white/ink words (-12 / -14 dB), whoosh on page in/out, subtle impact on the
two plate heroes; no music (none supplied/licensed for this job yet).
Run: ..\\..\\.venv\\Scripts\\python.exe -I make_plan.py -> plan.json -> p1m timeline batch eyefly-reel plan.json
"""
import json
from pathlib import Path

from p1m.graphics.effects import _text_w
from p1m.project import LIBRARY_ROOT

HERE = Path(__file__).parent
BASE = "v0002"
TL = json.loads((HERE / "timelines" / f"{BASE}.json").read_text(encoding="utf-8"))
W = [w for it in TL["captions"]["items"] for w in it["words"]]
T = [w["start"] for w in W]
END = 7.02
REAL = LIBRARY_ROOT / "sfx" / "real"
PAPER = str((HERE / "assets" / "paper_light.jpg").resolve())

GOLD = {"colors": ["#FFE07A", "#F5A524"], "angle": 90}
GOLD_GLOW = "#F5A52466"
DEEP_GOLD = {"colors": ["#E0A21C", "#B97409"], "angle": 90}
WHITE, INK = "#FFFFFF", "#141414"
HERO_F, SUP_F = "League Spartan", "Poppins"
F = 1 / 30
PG_IN, PG_OUT = 2.38, 5.22

steps = []


def S(op, why, **args):
    if op == "add_camera_move":
        args["reason"] = why
    steps.append({"op": op, "args": args, "why": why})


# ------------------------------------------------------------------ texture (owner-accepted minimal texture)
S("add_effect", "minimal vignette", effect="vignette", params={"start": 0.0, "end": END, "strength": 0.16})
S("add_effect", "minimal film grain (also textures the paper pages)", effect="grain",
  params={"start": 0.0, "end": END, "opacity": 0.07})

# ------------------------------------------------------------------ camera: head top kept at output y = H_T
HT, H_T = 0.234, 0.255          # plate head top (make_plate.py) -> output head top under zoom


def K(t, s, e="ease_in_out"):
    a = 0.4 if abs(s - 1) < 1e-6 else (H_T - HT * s) / (1 - s)
    return {"t": round(t, 3), "scale": s, "anchor": [0.5, round(min(max(a, 0.0), 1.0), 4)], "easing": e}


PUNCH = "ease_out_back"
S("add_camera_move", "SH1 hook: slow push, punch-in as MASTERCLASS lands behind his head", kind="keyframes",
  start=0.0, end=PG_IN, keys=[K(0.0, 1.0), K(T[3] - 0.08, 1.04), K(T[3] + 0.14, 1.14, PUNCH), K(PG_IN, 1.16)])
S("add_camera_move", "SH2: new size after the page, punch-in on 'excited'", kind="keyframes", start=PG_OUT, end=END,
  keys=[K(PG_OUT, 1.08), K(T[19] - 0.08, 1.09), K(T[19] + 0.14, 1.22, PUNCH), K(END, 1.25)])

# ------------------------------------------------------------------ helpers
n = [0]


def el(kind, start, end, why, **kw):
    n[0] += 1
    e = {"id": f"ey{n[0]:02d}", "type": kind, "start": round(start, 3), "end": round(end, 3), "reason": why}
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
         layer="foreground", enter=None, exit=None, keys=None, z=4, shadow=SH_PLATE, why=""):
    kw = dict(layer=layer, z=z, x=round(x, 4), y=round(y, 4),
              props={"spans": [span(text, size, font, weight, color, grad, glow, shadow)], "align": "center",
                     "line_height": 1.25},
              enter=enter or mv("blur", 0.12, blur=14), exit=exit or NONE)
    if keys:
        kw["keyframes"] = keys
    return el("text", start, end, why or f"'{text}'", **kw)


def line(words, y, size, end, *, x_center=0.5, color=WHITE, font=SUP_F, weight=700, exit=None, shadow=SH_PLATE,
         z=4, why="micro"):
    """Spoken words laid out on one line, each appearing on its own onset (word-by-word build)."""
    sp = _text_w(" ", font, weight, size)
    ws = [_text_w(t, font, weight, size) for t, _ in words]
    x = x_center - (sum(ws) + sp * (len(ws) - 1)) / 2
    for (t, t0), wd in zip(words, ws):
        word(t, max(0.0, t0 - 0.02), end, x + wd / 2, y, size, font=font, weight=weight, color=color, shadow=shadow, z=z,
             exit=exit or mv("blur", 0.1, "in_cubic", blur=12), why=f"{why}: '{t}' on its onset")
        x += wd + sp


def fit(text, width, font=HERO_F, weight=900):
    return round(width / _text_w(text, font, weight, 1.0), 4)


TAPS = []                                   # (t, gain) for every small word


def taps(words, gain):
    TAPS.extend((t, gain) for _, t in words)


# ------------------------------------------------------------------ SH1 (0.00-2.38)
CHEST_Y = 0.725
w1 = [("Welcome", 0.0), ("to", T[1]), ("the", T[2])]
line(w1, 0.158, 0.062, PG_IN, font=SUP_F, weight=500, why="hook support line (white, above the hero) - on frame 1",
     exit=mv("slide_left", 0.14, "in_expo", dist=0.12))
S_MC = fit("MASTERCLASS", 0.90)
mc = word("MASTERCLASS", T[3] - 0.06, PG_IN, 0.5, 0.262, S_MC, font=HERO_F, weight=900, grad=GOLD,
          glow={"color": GOLD_GLOW, "blur": 14}, layer="behind_subject", z=4,
          enter=mv("zoom_through", 0.22, blur=16), exit=mv("slide_right", 0.14, "in_expo", dist=0.12),
          why="hook hero: MASTERCLASS in honey gold, BEHIND his head (SAM 2 matte); punch-in lands with it")
mc["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -18}]
w2 = [("This", T[4]), ("masterclass", T[5]), ("is", T[6])]
line(w2, CHEST_Y, 0.08, PG_IN, why="chest micro (white Poppins Bold on the black polo)")
taps(w2, -12.0)

# ------------------------------------------------------------------ PAGE (2.38-5.22): textured paper + diagram
page_keys = [{"t": 0, "x": 1.5, "easing": "out_expo"}, {"t": 0.2, "x": 0.5},
             {"t": round(PG_OUT - PG_IN - 0.18, 3), "x": 0.5, "easing": "in_expo"},
             {"t": round(PG_OUT - PG_IN, 3), "x": -0.5}]
el("media", PG_IN, PG_OUT, "cutaway: blank textured paper page (speaker off screen, the page carries the words)",
   layer="foreground", z=10, x=0.5, y=0.5, width=1.0, height=1.0,
   props={"src": PAPER, "kind": "image", "fit": "cover", "radius": 0},
   style={"shadow": {"x": 0, "y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}},
   enter=NONE, exit=NONE, keyframes=page_keys)
P_END = PG_OUT - 0.16                       # page content clears just before the page slides out
OUT = mv("slide_left", 0.12, "in_expo", dist=0.14)
w3 = [("all", PG_IN + 0.18), ("about", T[8]), ("how", T[9]), ("to", T[10])]
line(w3, 0.165, 0.062, P_END, color=INK, weight=500, shadow=SH_PAPER, z=12, exit=OUT, why="page: small ink words")
taps(w3, -14.0)
word("BUILD", T[11] - 0.04, P_END, 0.5, 0.257, fit("BUILD", 0.80), font=HERO_F, weight=900, color=INK, z=12,
     shadow=SH_PAPER, enter=mv("zoom_through", 0.2), exit=OUT, why="page: BUILD (ink slam)")["sfx"] = [
    {"on": "enter", "tag": "impact", "gain_db": -20}]
w4 = [("a", T[12]), ("successful", T[13])]
line(w4, 0.362, 0.075, P_END, color=INK, weight=700, shadow=SH_PAPER, z=12, exit=OUT, why="page: support")
taps(w4, -14.0)
word("COACHING", T[14] - 0.04, P_END, 0.5, 0.44, fit("COACHING", 0.84), font=HERO_F, weight=900, grad=DEEP_GOLD,
     z=12, shadow=SH_PAPER, enter=mv("rise", 0.18, dist=0.06), exit=OUT, why="page: COACHING (deep gold)")
word("PRACTICE", T[15] - 0.04, P_END, 0.5, 0.522, fit("PRACTICE", 0.84), font=HERO_F, weight=900, grad=DEEP_GOLD,
     z=12, shadow=SH_PAPER, enter=mv("drop", 0.18, dist=0.06), exit=OUT, why="page: PRACTICE (deep gold)")
# diagram: three ink steps rise on 'build', an arrow climbs them on 'successful', the top step turns gold on 'practice'
BASE_Y, BW = 0.79, 0.2
for i, (x, h) in enumerate(((0.28, 0.07), (0.5, 0.125), (0.72, 0.18))):
    el("shape", T[11] + i * 0.12, P_END, f"diagram step {i + 1} rises (build)", layer="foreground", z=11,
       x=x, y=round(BASE_Y - h / 2, 4), width=BW, height=h, props={"kind": "rect"},
       style={"fill": INK, "shadow": {"x": 0, "y": 10, "blur": 24, "color": "rgba(0,0,0,0.18)"}},
       enter=mv("wipe_up", 0.2, "out_expo"), exit=mv("fade", 0.1, "in_cubic"))
el("shape", T[15] - 0.02, P_END, "diagram: top step turns gold on 'practice' (the practice you build)",
   layer="foreground", z=11, x=0.72, y=round(BASE_Y - 0.18 / 2, 4), width=BW, height=0.18, props={"kind": "rect"},
   style={"gradient": {"colors": DEEP_GOLD["colors"], "angle": 180}}, enter=mv("wipe_up", 0.18, "out_expo"),
   exit=mv("fade", 0.1, "in_cubic"))
el("line", T[13] - 0.02, P_END, "diagram: arrow climbs the steps on 'successful'", layer="foreground", z=13,
   x=0.14, y=0.712, props={"points": [[0, 0], [0.24, -0.066], [0.46, -0.146], [0.72, -0.226]], "arrow": True},  # offsets in frame-WIDTH units
   style={"color": INK, "width": 9, "cap": "round"}, enter=mv("draw", 0.42, "in_out_cubic"),
   exit=mv("fade", 0.1, "in_cubic"))
WHOOSH = REAL / "swoosh_air_qubodup.mp3"     # peak at 0.10 s
S("add_sfx", "whoosh: paper page slides in", path=str(WHOOSH), at=round(PG_IN - 0.08, 3), gain_db=-15.0, tag="whoosh")
S("add_sfx", "whoosh: page slides out to the speaker", path=str(WHOOSH), at=round(PG_OUT - 0.18, 3), gain_db=-15.0,
  tag="whoosh")

# ------------------------------------------------------------------ SH2 (5.22-7.02)
w5 = [("and", T[16]), ("I'm", T[17]), ("really", T[18])]
line(w5, CHEST_Y, 0.08, T[19] - 0.02, why="chest micro")
taps(w5, -12.0)
ex = word("EXCITED", T[19] - 0.06, END, 0.5, 0.25, fit("EXCITED", 0.80), font=HERO_F, weight=900, grad=GOLD,
          glow={"color": GOLD_GLOW, "blur": 14}, layer="behind_subject", z=4, enter=mv("stretch", 0.22, blur=16),
          exit=NONE, why="hero: EXCITED in honey gold behind his head, punch-in; holds to the end of the sample")
ex["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -18}]
w6 = [("to", T[20]), ("be", T[21]), ("sharing", T[22]), ("it", T[23])]
line(w6, CHEST_Y, 0.08, T[24] - 0.02, why="chest micro")
taps(w6, -12.0)
w7 = [("with", T[24]), ("you.", T[25])]
line(w7, CHEST_Y, 0.08, END, why="chest micro (holds to the end)", exit=NONE)
taps(w7, -12.0)

# approved real iPhone taps (CC0, Caitlin_100 / Freesound 365543), rotated, >= 70 ms apart
last = -1.0
for k, (t, g) in enumerate(sorted(TAPS)):
    t = max(t, last + 0.07)
    last = t
    S("add_sfx", f"word tap {k}", path=str(REAL / f"iphone_typing_caitlin_0{k % 6 + 1}.wav"), at=round(t, 3),
      gain_db=g, tag="tick")

plan = {"name": "EyeFly premium reel sample (0-7.02 s)", "steps": steps}
(HERE / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
print(len(steps), "steps | MASTERCLASS size", S_MC)
