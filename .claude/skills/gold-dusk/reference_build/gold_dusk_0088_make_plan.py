"""Gold Dusk Kinetic plan for gold-dusk-0088 (IMG_0088: 'What if you can give your child something that lasts a
lifetime?'). Style authority: the owner's words > References/style_boards/DfSU1lKPC2w/style_guide.md > premium-reel.

Board rules used (rulebook order):
  - two alternating tiers: head-band lockup (small white setup, big word passing BEHIND the head, small connector)
    and single white running words at the chest (y 0.595), hard swap on the word
  - exactly one gold word (#F5CC11, soft glow) per lockup = the payoff (CHILD, LIFETIME); no red (no verdict word)
  - every keyword born from a light streak (3-5 frames); slight 3D tilt (rotate_y 6-8 deg) on lockups
  - a different exit per lockup: lockup 1 splits apart + CHILD flickers out (5 frames); lockup 2 rides the transition
  - camera: fast opening pull-out from a tight frame 1 (x0.585 board -> 1.80 -> 1.32 here), push x1.26 on CHILD,
    pull x0.75 while the chest words run, push x1.39 onto LIFETIME
  - ending: glitch (RGB split + slices) on a cut, then the last lockup alone on a black card
  - grade low-key (luts/gold_dusk.cube) + heavy vignette + soft background; SFX only on the 3-4 big events
Shot: one wide take, plate head top y = 0.235 (measured on this clip before). The camera keeps the head top at output
y = 0.30 so the head band (0.13-0.36) is free above it and the chest (0.50-0.67) is the black shirt.
Run: ..\\..\\.venv\\Scripts\\python.exe -I make_plan.py  ->  plan.json  ->  p1m timeline batch gold-dusk-0088 plan.json
"""
import json
from pathlib import Path

from p1m.graphics.effects import _text_w
from p1m.project import LIBRARY_ROOT

HERE = Path(__file__).parent
BASE = "v0002"
TL = json.loads((HERE / "timelines" / f"{BASE}.json").read_text(encoding="utf-8"))
W = [w for it in TL["captions"]["items"] for w in it["words"]]
WS = {w["text"].strip(".,?!").lower(): (w["start"], w["end"]) for w in W}
CUT = round(TL["clips"][0]["src_out"] - TL["clips"][0]["src_in"], 3)       # 3.04: c001 -> c002 (end-card tail)
END = round(CUT + (TL["clips"][1]["src_out"] - TL["clips"][1]["src_in"]) / TL["clips"][1]["speed"], 3)
REAL = LIBRARY_ROOT / "sfx" / "real"
LUT = str((HERE / "luts" / "gold_dusk.cube").resolve())


def on(word):
    return WS[word][0]


GOLD, GOLD_GLOW, WHITE = "#F5CC11", "#DEB20D", "#FDFDFD"
SETUP_FONT, KEY_FONT = "Poppins", "Anton"          # board: Poppins ExtraBold (library has Bold) + Anton
FPS = 30.0
F = 1 / FPS
HT, H = 0.235, 0.30                                # plate head top -> output head top
STREAKS = False                                    # owner v7 review: no horizontal light-streak line
TAP_GAIN = -17.0                                   # owner v7 review: "subtle word taps" (approved taps were -12)

steps = []


def S(op, why, **args):
    if op == "add_camera_move":
        args["reason"] = why
    steps.append({"op": op, "args": args, "why": why})


# ------------------------------------------------------------------ grade, texture, background
S("set_look_lut", "board 09: low-key gold-dusk grade (crushed blacks, muted, yellow wall killed, green-warm)", lut=LUT)
S("add_effect", "board 09: soft background (the reel's bokeh) - presenter stays sharp via the mask",
  effect="depth_blur", params={"start": 0.0, "end": CUT + 0.1, "focus": 0.42, "blur": 18})
el_bg = {"id": "gd00", "type": "shape", "start": 0.0, "end": round(CUT + 0.1, 3), "layer": "background", "z": 2,
         "x": 0.5, "y": 0.5, "width": 1.0, "height": 1.0, "opacity": 0.35, "props": {"kind": "rect"},
         "style": {"fill": "#05080A"}, "reason": "board 09: low-key - dim the background only (bright wall), presenter stays lit"}
S("add_graphic", el_bg["reason"], element=el_bg)
S("add_effect", "board 09: heavy vignette (corners ~43 % of centre luma)", effect="vignette",
  params={"start": 0.0, "end": END, "strength": 0.62})
S("add_effect", "minimal film grain", effect="grain", params={"start": 0.0, "end": END, "opacity": 0.05})

# ------------------------------------------------------------------ camera (head top fixed at output y = H)


def K(t, s, e="ease_in_out"):
    a = 0.4 if abs(s - 1) < 1e-6 else (H - HT * s) / (1 - s)
    return {"t": round(t, 3), "scale": s, "anchor": [0.5, round(min(max(a, 0.0), 1.0), 4)], "easing": e}


child0, lif0 = on("child"), on("lifetime")
S("add_camera_move", "board 07: fast opening pull-out from a tight frame 1, then breathing push / pull per lockup",
  kind="keyframes", start=0.0, end=END, keys=[
      K(0.0, 1.80), K(26 * F, 1.32, "ease_out"),                         # opening pull-out (26 frames)
      K(child0 - 0.20, 1.32), K(child0 + 0.22, 1.66),                    # push x1.26 onto CHILD (13 frames)
      K(on("something") + 0.04, 1.66), K(on("something") + 0.64, 1.24),  # pull x0.75 as the chest words run
      K(on("a") - 0.06, 1.24), K(lif0 + 0.40, 1.72),                     # push x1.39 onto LIFETIME (~17 frames)
      K(CUT, 1.74, "ease_out"), K(END, 1.74)])

# ------------------------------------------------------------------ element helpers
n = [0]


def el(kind, start, end, why, **kw):
    n[0] += 1
    e = {"id": f"gd{n[0]:02d}", "type": kind, "start": round(start, 3), "end": round(end, 3), "reason": why}
    e.update(kw)
    S("add_graphic", why, element=e)
    return e


def span(text, size, font=SETUP_FONT, weight=700, color=WHITE, glow=None, tracking=-0.02):
    sp = {"text": text, "font": font, "weight": weight, "size": size, "color": color, "tracking": tracking,
          "shadow": {"x": 0, "y": 3, "blur": 12, "color": "rgba(0,0,0,0.35)"}}
    if glow:
        sp["glow"] = glow
    return sp


def mv(preset, dur, ease="out_expo", blur=16, dist=0.08, mb=True):
    return {"preset": preset, "duration": dur, "easing": ease, "blur": blur, "distance": dist, "motion_blur": mb}


NONE = {"preset": "none", "duration": 0}
BIRTH = mv("stretch", 0.14, blur=18, mb=False)       # the word resolves out of its streak


def word(text, start, end, x, y, size, *, font=SETUP_FONT, weight=700, color=WHITE, glow=None, layer="foreground",
         enter=None, exit=None, keys=None, tilt=0.0, z=4, why=""):
    kw = dict(layer=layer, z=z, x=round(x, 4), y=round(y, 4),
              props={"spans": [span(text, size, font, weight, color, glow)], "align": "center", "line_height": 1.2},
              enter=enter or NONE, exit=exit or NONE)
    if tilt:
        kw.update(rotate_y=tilt, perspective=900)
    if keys:
        kw["keyframes"] = keys
    return el("text", start, end, why or f"'{text}'", **kw)


def streak(t, x, y, width, color, layer="foreground", why="light-streak birth"):
    """Board: a white-hot horizontal bar with an accent glow that resolves into the word in 3-5 frames.
    Owner 2026-11-29 (v7 review): "not a fan of that horizontal line" -> off; the words keep their blur/stretch birth."""
    if not STREAKS:
        return
    el("shape", t, t + 5 * F, why + " (core)", layer=layer, z=6, x=x, y=y, width=width, height=0.0045,
       props={"kind": "pill"}, style={"fill": "#FFFFFF", "glow": {"color": color, "blur": 26}},
       enter=mv("wipe_right", 2 * F, mb=False), exit=mv("fade", 3 * F, "in_cubic", mb=False))
    el("shape", t, t + 5 * F, why + " (bloom)", layer=layer, z=5, x=x, y=y, width=width * 1.05, height=0.03,
       opacity=0.55, props={"kind": "pill"}, style={"fill": color, "blur": 18, "blend": "screen"},
       enter=mv("wipe_right", 2 * F, mb=False), exit=mv("fade", 3 * F, "in_cubic", mb=False))


def line(words, y, size, x_center, *, tilt, exit, why, weight=700):
    """Lay out spoken words on one line, each appearing on its own onset (word-by-word build)."""
    sp = _text_w(" ", SETUP_FONT, weight, size)
    ws = [_text_w(w, SETUP_FONT, weight, size) for w, _, _ in words]
    x = x_center - (sum(ws) + sp * (len(ws) - 1)) / 2
    for (w, t0, t1), wd in zip(words, ws):
        word(w, t0, t1, x + wd / 2, y, size, weight=weight, tilt=tilt, enter=mv("blur", 0.12, blur=14, mb=False),
             exit=exit, why=f"{why}: '{w}' on its onset")
        x += wd + sp


def flicker(start, at, frames=5):
    """Board exit: 5-frame flicker (opacity on alternate frames), element-relative keyframes."""
    seq = [1, 0.15, 1, 0, 0.7, 0][: frames + 1]
    return [{"t": round(at - start + i * F, 4), "opacity": o, "easing": "linear"} for i, o in enumerate(seq)]


# ------------------------------------------------------------------ lockup 1 (0.00-1.58): What if you can / give your / CHILD
L1_END = on("something")
streak(0.0, 0.5, 0.195, 0.78, "#FFFFFF", why="frame-1 hook streak (board #2)")
line([("What", 0.03, L1_END), ("if", on("if") - 0.02, L1_END), ("you", on("you") - 0.02, L1_END),
      ("can", on("can") - 0.02, L1_END)], 0.195, 0.088, 0.5, tilt=7,
     exit=mv("slide_left", 0.14, "in_expo", dist=0.12), why="lockup 1 setup (white)")
line([("give", on("give") - 0.02, L1_END), ("your", on("your") - 0.02, L1_END)], 0.248, 0.062, 0.6, tilt=7,
     exit=mv("slide_right", 0.14, "in_expo", dist=0.12), why="lockup 1 connector (small white, offset right)")
c_in = child0 - 0.06
streak(c_in, 0.5, 0.33, 0.86, GOLD, layer="behind_subject", why="gold streak births CHILD")
cw = word("CHILD", c_in, L1_END + 6 * F, 0.5, 0.33, 0.34, font=KEY_FONT, weight=400, color=GOLD,
          glow={"color": GOLD_GLOW + "99", "blur": 16}, layer="behind_subject", enter=BIRTH, tilt=7, z=4,
          why="lockup 1 payoff CHILD: the one gold word, behind her head (SAM 2 matte)")
cw["keyframes"] = flicker(cw["start"], L1_END)

# ------------------------------------------------------------------ running chest words (1.58-2.38)
for a, b in (("something", "that"), ("that", "lasts"), ("lasts", "a")):
    text = next(w["text"] for w in W if w["text"].strip(".,?!").lower() == a)
    word(text, on(a) - 0.01, on(b) - 0.01, 0.5, 0.675, 0.095, why=f"running chest word '{text}' (hard swap)")

# ------------------------------------------------------------------ lockup 2 (2.38-3.04): a / LIFETIME / ? -> end card
KS = 0.21                                                  # LIFETIME + ? fit inside the safe area (0.07-0.86 W)
lw = _text_w("LIFETIME", KEY_FONT, 400, KS)
qw = _text_w("?", KEY_FONT, 400, KS)
LX = 0.465 - qw / 2 - 0.006                                 # pair centred a little left of 0.5 (right margin)
QX = LX + lw / 2 + qw / 2 + 0.012
AX = LX - lw / 2 + 0.09
A_Y, L_Y = 0.25, 0.338
l_in = lif0 - 0.06
word("a", on("a") - 0.02, CUT, AX, A_Y, 0.075, tilt=-6, enter=mv("blur", 0.12, blur=14, mb=False),
     why="lockup 2 connector 'a' (small white, top-left of the keyword)")
streak(l_in, 0.5, L_Y, 0.9, GOLD, layer="behind_subject", why="gold streak births LIFETIME")
word("LIFETIME", l_in, CUT, LX, L_Y, KS, font=KEY_FONT, weight=400, color=GOLD,
     glow={"color": GOLD_GLOW + "99", "blur": 16}, layer="behind_subject", enter=BIRTH, tilt=-6,
     why="lockup 2 payoff LIFETIME: gold, behind her head")
q_in = WS["lifetime"][1] + 0.02
QMARK = word("?", q_in, CUT, QX, L_Y, KS, font=KEY_FONT, weight=400, tilt=-6, layer="behind_subject",
     enter=mv("drop", 0.12, dist=0.10, mb=True), why="separate white '?' dropped onto the keyword (board: AVERAGE?)")

# ------------------------------------------------------------------ transition + black end card (board 08 / 05)
S("set_transition", "board 08 ending: glitch (RGB split + slices) into the black end card", kind="glitch", at=CUT,
  duration=0.26)
el("shape", CUT + 0.02, END, "black end card (the subject drops away, the last lockup holds alone)",
   layer="foreground", z=1, x=0.5, y=0.5, width=1.0, height=1.0, props={"kind": "rect"},
   style={"fill": "#000000"}, enter=mv("fade", 0.10, "out_cubic", mb=False), exit=NONE)
drift = [{"t": 0, "scale": 1.0, "easing": "linear"}, {"t": round(END - CUT, 3), "scale": 1.04, "easing": "linear"}]
for text, x, y, size, font, weight, color, glow in (
        ("a", AX, A_Y, 0.075, SETUP_FONT, 700, WHITE, None),
        ("LIFETIME", LX, L_Y, KS, KEY_FONT, 400, GOLD, {"color": GOLD_GLOW + "99", "blur": 16}),
        ("?", QX, L_Y, KS, KEY_FONT, 400, WHITE, None)):
    word(text, CUT, END, x, y, size, font=font, weight=weight, color=color, glow=glow, tilt=-6, z=6, keys=drift,
         exit=NONE, why=f"end card: '{text}' survives the transition and holds on black")

# ------------------------------------------------------------------ sound: only the big events (board 10)
WHOOSH = REAL / "swoosh_air_qubodup.mp3"          # peak at 0.10 s
RISER = REAL / "riser_rizzard_soft.wav"           # owner's soft riser, hit at 1.95 s
S("add_sfx", "whoosh into the push onto CHILD", path=str(WHOOSH), at=round(c_in - 0.10, 3), gain_db=-16.0,
  tag="whoosh")
S("add_sfx", "soft riser into LIFETIME", path=str(RISER), at=round(max(0.0, l_in - 1.95), 3), gain_db=-20.0,
  tag="riser")
S("add_sfx", "whoosh into the glitch / end card", path=str(WHOOSH), at=round(CUT - 0.10, 3), gain_db=-14.0,
  tag="whoosh")
QMARK["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": -18}]     # subtle impact as the '?' lands

# owner v7 review: subtle word taps - the approved real iPhone taps (CC0, Caitlin_100 / Freesound 365543), rotated,
# >= 70 ms apart. Owner v9 review: "only on the white words, none of the bigger words" -> only the small white running
# words at the chest; no taps on the head-band lockups (What if you can / give your / a) or the gold keywords
last = -1.0
white = [w for w in W if w["text"].strip(".,?!").lower() in ("something", "that", "lasts")]
for k, w_ in enumerate(white):
    t = max(w_["start"], last + 0.07)
    last = t
    S("add_sfx", f"subtle word tap: {w_['text']}", path=str(REAL / f"iphone_typing_caitlin_0{k % 6 + 1}.wav"),
      at=round(t, 3), gain_db=TAP_GAIN, tag="tick")

plan = {"name": "Gold Dusk Kinetic test on IMG_0088", "steps": steps}
(HERE / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
print(len(steps), "steps -> plan.json | CUT", CUT, "END", END, "| LIFETIME w", round(lw, 3), "? x", round(QX, 3))




