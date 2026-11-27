"""Premium Reel plan for hormozi-dialed (Alex Hormozi, 8:53-9:23 of the $100M Sales Team training).

Mode A (bold kinetic, education) adapted to a WHITE cyclorama: the neutral colour is ink (#121214) instead of white,
heroes use the board's Sunset (#FF7835->#FFA500) and a deepened Electric (#00A8FF->#0A6CFF) so they read on white,
red (#EE2620) is used once (the strike-through on 'the whole system'). Micro-captions: white Poppins Bold on the dark
plaid shirt. Hero words sit in the white headroom and are composited BEHIND his head (cap cuts the letters).

Timeline (after tighten_pacing, v3): shots = sentence boundaries
  SH1 0.00-3.34 hook | SH2 3.34-11.54 | SH3 11.54-21.62 | SH4 21.62-28.96 | SH5 28.96-30.36 (incl. 0.9 s held frame)
Run: python -I make_plan.py  ->  plan_premium_v1.json  ->  p1m timeline batch hormozi-dialed <plan>
"""
import json
import sys
from pathlib import Path

# V2 (owner request): motion graphics, minimal grain/texture, depth split - some heroes BEHIND the head, the big bold
# ones IN FRONT across the chest with a textured blend (semi-opaque fill + overlay copy, like the reference shot).
V2 = len(sys.argv) > 1 and sys.argv[1] == "v2"
FRONT_Y = 0.585

HERE = Path(__file__).parent
TL = json.loads((HERE / "timelines" / "v0003.json").read_text())
W = [w for it in TL["captions"]["items"] for w in it["words"]]          # timeline word times (after pacing)
WS = [w["start"] for w in W]
END = 30.36

INK = "#121214"
SUNSET = {"colors": ["#FF7835", "#FFA500"], "angle": 90}
ELECTRIC = {"colors": ["#00A8FF", "#0A6CFF"], "angle": 90}
GREY = "#8E939C"
RED = "#EE2620"
SH = {"x": 0, "y": 5, "blur": 16, "color": "rgba(0,0,0,0.16)"}       # soft lift on white
LS = "League Spartan"

steps = []


def S(op, why, **args):
    if op == "add_camera_move":
        args["reason"] = why
    steps.append({"op": op, "args": args, "why": why})


def w(i):
    return WS[i]


# ------------------------------------------------------------------ camera: size change on every cut, face ~0.36-0.41 H
def ay(s, face=0.40, src_face=0.36):
    """Anchor y (zoom fixed point) that puts the plate face (y=0.36) at `face` for zoom s."""
    return 0.36 if abs(s - 1) < 1e-6 else round((face - src_face * s) / (1 - s), 4)


def K(t, s, face=0.40, e="ease_in_out"):
    return {"t": round(t, 3), "scale": s, "anchor": [0.5, ay(s, face)], "easing": e}


HEAD_TOP = 0.257          # plate head top (fraction of H)


def KH(t, s, h, e="ease_in_out"):
    """Camera key whose zoom fixed point keeps his head top at y=h, so the hero type (placed relative to the head)
    keeps the same relationship to the cap through every punch-in / punch-out."""
    a = 0.36 if abs(s - 1) < 1e-6 else round((h - HEAD_TOP * s) / (1 - s), 4)
    return {"t": round(t, 3), "scale": s, "anchor": [0.5, a], "easing": e}


PUNCH = "ease_out_back"   # quick overshoot = the 'dynamic' emphasis zoom (~0.2 s)


PUNCH_T = []


def shot(why, start, end, h, keys):
    S("add_camera_move", why, kind="keyframes", start=start, end=end,
      keys=[KH(t, s, h, *e) for t, s, *e in keys])
    PUNCH_T.extend(t for t, s, *e in keys if e and e[0] == PUNCH)


shot("SH1 hook: slow push, punch on 'tuned', second punch on 'works.'", 0.0, 3.34, 0.255, [
    (0.0, 1.0), (w(6) - 0.10, 1.04), (w(6) + 0.10, 1.18, PUNCH), (w(12) - 0.08, 1.20),
    (w(12) + 0.12, 1.32, PUNCH), (3.34, 1.33)])
shot("SH2: medium on the cut; punches on crushes / copy / six / isn't, punch-OUT on 'changing'", 3.34, 11.54, 0.278, [
    (3.34, 1.22), (w(15) - 0.08, 1.22), (w(15) + 0.12, 1.36, PUNCH), (w(16) + 0.60, 1.26),
    (w(24) - 0.06, 1.26), (w(24) + 0.14, 1.40, PUNCH), (w(31) - 0.10, 1.40), (w(31) + 0.08, 1.23, "ease_out"),
    (w(38) - 0.06, 1.24), (w(38) + 0.14, 1.42, PUNCH), (w(41) + 0.20, 1.42), (w(43) + 0.25, 1.28),
    (w(47) - 0.06, 1.29), (w(47) + 0.12, 1.44, PUNCH), (11.54, 1.46)])
shot("SH3: wide; punches on 'we do' and 'fundamentally', ease out for the pills, snap on 'permanent'", 11.54, 21.62,
     0.257, [
    (11.54, 1.0), (w(55) - 0.08, 1.02), (w(55) + 0.12, 1.16, PUNCH), (w(68) - 0.08, 1.18),
    (w(68) + 0.10, 1.30, PUNCH), (w(69) - 0.10, 1.30), (w(69) + 0.30, 1.10), (w(94) - 0.08, 1.15),
    (w(94) + 0.12, 1.34, PUNCH), (21.62, 1.35)])
shot("SH4: medium; punch on 'technology', punch-OUT on 'changing', punches on 'strategy' and 'confident'", 21.62,
     28.96, 0.278, [
    (21.62, 1.18), (w(96) - 0.08, 1.18), (w(96) + 0.12, 1.30, PUNCH), (w(105) - 0.06, 1.31),
    (w(105) + 0.10, 1.18, "ease_out"), (w(108) - 0.08, 1.18), (w(108) + 0.12, 1.36, PUNCH), (w(115), 1.26),
    (w(118) - 0.08, 1.26), (w(118) + 0.12, 1.38, PUNCH), (w(125), 1.38), (28.96, 1.30)])
shot("SH5: tight on the payoff; hardest punch on 'dialed.', keeps pushing through the held frame", 28.96, END,
     0.258, [(28.96, 1.38), (w(129) - 0.06, 1.38), (w(129) + 0.14, 1.52, PUNCH), (END, 1.56, "ease_out")])

# ------------------------------------------------------------------ micro-captions (tier 3)
S("set_caption_style", "micro-captions: white Poppins Bold on the dark plaid shirt, reveal word by word, no box",
  mode="reveal", animation="blur_in", font_family="Poppins", font_weight=700, italic=False, lowercase=False,
  uppercase=False, font_size=0.085, position_y=0.74 if V2 else 0.63, max_words=3, primary_color="#FFFFFF",
  highlight_color="#FFFFFF", emphasis_color="#FFFFFF", emphasis_scale=1.0, outline_width=0.0, shadow=0.004,
  background={"color": "#000000", "opacity": 0.0, "padding": 0}, platform="reels")

pages = [  # (first word idx, last word idx, hidden-because-a-graphic-carries-it)
    (0, 12, True), (13, 15, True), (16, 17, False), (18, 19, False), (20, 21, False), (22, 23, False),
    (24, 24, True), (25, 27, False), (28, 30, False), (31, 31, True), (32, 33, False), (34, 35, False),
    (36, 37, False), (38, 40, True), (41, 43, True), (44, 46, False), (47, 47, False), (48, 49, False),
    (50, 51, False), (52, 56, True), (57, 59, False), (60, 61, False), (62, 64, False), (65, 67, False),
    (68, 68, True), (69, 73, True), (74, 75, False), (76, 76, False), (77, 79, True), (80, 81, False),
    (82, 83, False), (84, 86, False), (87, 88, False), (89, 91, False), (92, 93, False), (94, 94, True),
    (95, 96, True), (97, 99, False), (100, 101, False), (102, 104, False), (105, 105, False), (106, 108, True),
    (109, 110, False), (111, 112, False), (113, 114, False), (115, 116, False), (117, 118, True), (119, 120, False),
    (121, 122, False), (123, 124, False), (125, 126, False), (127, 129, True)]
for k, (a, b, hid) in enumerate(pages):
    nxt = WS[pages[k + 1][0]] if k + 1 < len(pages) else END
    S("set_caption_page", f"page {k}: {' '.join(W[i]['text'] for i in range(a, b + 1))}",
      start=round(WS[a] - 0.01, 3), end=round(nxt - 0.01, 3))
for k, (a, b, hid) in enumerate(pages):
    if hid:
        S("hide_captions", f"hero/graphic carries: {' '.join(W[i]['text'] for i in range(a, b + 1))}",
          start=round(WS[a] + 0.01, 3), end=round(W[b]["end"] - 0.01, 3))

# ------------------------------------------------------------------ owner request: a soft pop on every white caption
# (overrides the skill's 'sparse SFX' default). Quiet, and skipped where a hero/graphic SFX already fires (<0.25 s).
from p1m.project import LIBRARY_ROOT  # portable: PC, cloud routine (P0) or any P1M_LIBRARY
POP_SFX = str(LIBRARY_ROOT / "sfx" / "pop_soft_01.wav")     # CC0, engine-generated
REAL = LIBRARY_ROOT / "sfx" / "real"   # licensed real recordings (P1)
HERO_SFX_T = [w(6) - 0.08, w(15) - 0.04, w(47) - 0.02, w(69) - 0.05, w(77) - 0.05, w(94) - 0.03, w(129) - 0.04]
if V2:   # owner: the pop hits at the start of EVERY white word; a pop <70 ms after the previous one is nudged
    last = -1.0  # (by <=30 ms) so two fast words don't merge into one flam
    for a, b, hid in pages:
        if hid:
            continue
        for i in range(a, b + 1):
            t = max(WS[i], last + 0.07)
            last = t
            k = len([1 for st in steps if st["op"] == "add_sfx" and st["args"].get("tag") == "tick"])
            # owner round 4: REAL iPhone keyboard taps (CC0, Caitlin_100 / Freesound 365543, licence verified),
            # 6 sliced taps rotated so consecutive words never repeat the same tap
            S("add_sfx", f"word tap: {W[i]['text']}", path=str(REAL / f"iphone_typing_caitlin_0{k % 6 + 1}.wav"),
              at=round(t, 3), gain_db=-12.0, tag="tick")
else:
    for a, b, hid in pages:
        t = WS[a]
        if hid or any(abs(t - h) < 0.25 for h in HERO_SFX_T):
            continue
        S("add_sfx", f"caption pop: {' '.join(W[i]['text'] for i in range(a, b + 1))}", path=POP_SFX,
          at=round(t, 3), gain_db=-14.0, tag="pop")

# ------------------------------------------------------------------ typography helpers
n = [0]


def span(text, size, color=None, grad=None, weight=800, font=LS, **kw):
    sp = {"text": text, "font": font, "weight": weight, "size": size, "shadow": SH, "tracking": -0.02}
    if grad:
        sp["gradient"] = grad
    else:
        sp["color"] = color or INK
    sp.update(kw)
    return sp


def text(start, end, y, spans, why, x=0.48, layer="foreground", enter=None, exit=None, keys=None, sfx=None,
         unit="element", stagger=0.0, align="center", opacity=1.0, style=None, z=0, fit=0.78):
    n[0] += 1
    el = {"id": f"t{n[0]:02d}", "type": "text", "start": round(start, 3), "end": round(end, 3), "layer": layer, "z": z,
          "x": x, "y": y, "opacity": opacity, "reason": why,
          "props": {"spans": spans, "align": align, "line_height": 1.25, "fit_width": fit},  # line_height >1 so gradient fills keep descenders
          "enter": enter or {"preset": "blur", "duration": 0.22, "blur": 16, "easing": "out_expo", "unit": unit,
                             "stagger": stagger},
          "exit": exit or {"preset": "blur", "duration": 0.14, "blur": 14, "easing": "in_cubic"}}
    if keys:
        el["keyframes"] = keys
    if sfx:
        el["sfx"] = sfx
    if style:
        el["style"] = style
    S("add_graphic", why, element=el)
    return el["id"]


POP = [{"t": 0, "scale": 1.12}, {"t": 0.24, "scale": 1.0}]       # blur-scale-down entrance (112 % -> 100 %)


ORANGE2 = {"colors": ["#FFC61A", "#FF7A3D"], "angle": 90}   # ref #FFDD00->#FF884D, a touch deeper (owner: less bright)
BLUE2 = {"colors": ["#00BFFF", "#4A86FF"], "angle": 90}     # ref #00C8FF->#528DFF

# every big word gets a different (entrance, exit) - consecutive words never share a direction
MOVES = {
    "tuned": ("zoom_in", "out_left"), "works.": ("from_bottom", "fly_out"), "crushes,": ("from_right", "out_up"),
    "copy": ("from_top", "out_right"), "months later": ("from_left", "out_down"), "we do.": ("stretch", "fly_out"),
    "permanent.": ("diag_tl", "out_right"), "strategy": ("diag_br", "out_left"), "confident": ("swing", "out_down"),
    "dialed.": ("zoom_in", "hold"), "_default": ("from_bottom", "out_up"),
}


def move(name, phase, x):
    """-> (Motion dict, extra keyframes) for a named entrance/exit."""
    blur = 16
    m = lambda preset, dur, dist=0.09, ease="out_expo": {"preset": preset, "duration": dur, "distance": dist,
                                                          "blur": blur, "easing": ease, "motion_blur": True}
    if phase == "out":
        ease = "in_expo"
        return ({"out_left": m("slide_left", 0.16, 0.12, ease), "out_right": m("slide_right", 0.16, 0.12, ease),
                 "out_up": m("drop", 0.16, 0.10, ease), "out_down": m("rise", 0.16, 0.10, ease),
                 "fly_out": m("zoom_through", 0.18, ease=ease)}.get(name, m("fade", 0.14, ease=ease)), None)
    if name == "zoom_in":
        return m("zoom_through", 0.22), None
    if name in ("from_left", "from_right"):
        return m("slide_right" if name == "from_left" else "slide_left", 0.2, 0.12), None
    if name in ("from_top", "from_bottom"):
        return m("drop" if name == "from_top" else "rise", 0.2, 0.10), None
    if name == "stretch":
        return m("stretch", 0.24), None
    if name == "swing":
        return m("swing", 0.26, ease="out_back"), None
    if name in ("diag_tl", "diag_br"):       # diagonal: vertical preset + an x keyframe path
        dx = -0.14 if name == "diag_tl" else 0.14
        return (m("drop" if name == "diag_tl" else "rise", 0.22, 0.09),
                [{"t": 0, "x": round(x + dx, 3)}, {"t": 0.22, "x": x}])
    return m("fade", 0.2), None


def glow_light(start, end, y, g, why):
    """Motion light (owner round 3b, after 'Thanksgiving' ref): a thin anamorphic streak + soft haze + a hot spot
    that travels left -> right BEHIND Alex (behind_subject layer, normal blend so it reads on the white wall).
    It shows in the space around him at word height and never washes over the letters. No motion blur."""
    c0, c1 = g["colors"]
    dur = end - start
    layers = (  # (what, width, height, opacity, blur, x0, x1, colour)
        ("haze", 1.00, 0.075, 0.28, 30, 0.42, 0.58, c1),
        ("streak", 1.00, 0.010, 0.85, 4, 0.46, 0.54, c0),
        ("hot spot", 0.20, 0.05, 0.75, 16, 0.15, 0.85, c0),
    )
    for what, w_, h_, op, blr, x0, x1, col in layers:
        n[0] += 1
        S("add_graphic", f"motion light {what} behind '{why[:30]}'",
          element={"id": f"l{n[0]:02d}", "type": "shape", "start": round(start, 3), "end": round(end, 3),
                   "layer": "behind_subject", "z": 0, "x": x0, "y": y, "width": w_, "height": h_, "opacity": op,
                   "reason": "light behind the subject at word height, travelling left to right",
                   "props": {"kind": "pill"},
                   "style": {"gradient": {"kind": "radial", "colors": [col, "rgba(255,255,255,0)"]}, "blur": blr},
                   "keyframes": [{"t": 0, "x": x0}, {"t": round(dur, 3), "x": x1}],
                   "enter": {"preset": "fade", "duration": 0.18}, "exit": {"preset": "fade", "duration": 0.15}})


SWIPE = ["slide_left", "slide_right"]
_sw = [0]


def swipe():
    """V2: big orange/blue words swipe through (in from one side, out the other) with motion blur; alternates."""
    d = SWIPE[_sw[0] % 2]
    _sw[0] += 1
    return ({"preset": d, "duration": 0.2, "distance": 0.11, "blur": 10, "easing": "out_expo", "motion_blur": True},
            {"preset": d, "duration": 0.16, "distance": 0.11, "blur": 10, "easing": "in_expo", "motion_blur": True})


def hero(start, end, y, word, grad=None, color=None, size=0.26, why="hero", sfx=None, keys=None, enter=None,
         exit=None, x=0.48, front=False, fy=None):
    if V2 and (grad is not None):
        # owner round 3: every big word gets its own entrance + exit (no two alike in a row), colour family kept
        # (slightly deeper than the reference gradients), glow, and for the front words a colorized difference
        # stack + a moving light behind the letters.
        g2 = ORANGE2 if grad is SUNSET else BLUE2 if grad is ELECTRIC else grad
        mv = MOVES.get(word, MOVES["_default"])
        yy = (fy or FRONT_Y) if front else y
        enter, kin = move(mv[0], "in", x)
        exit = exit if exit is HOLD else move(mv[1], "out", x)[0]
        keys = (kin or []) + ([] if keys is None else [k for k in keys if "scale" not in k])
        if front:
            enter = {**enter, "motion_blur": False}          # CameraMotionBlur isolates blends -> keep it off
            exit = exit if exit is HOLD else {**exit, "motion_blur": False}
            # owner picked recipe C: difference(white) -> color(gradient) -> soft-light(gradient), all 100 %.
            # Over the white wall C goes black, so front words are kept narrow (fit 0.64 W) to sit on his shirt.
            sp = lambda **kw: [span(word, size, grad=g2, weight=900, shadow=None, **kw)]
            spw = [span(word, size, color="#FFFFFF", weight=900, shadow=None)]
            F = 0.58
            base = text(start, end, yy, spw, why + " [V2: colorized difference C 1/3: white, difference]", x=x,
                        layer="foreground", z=3, keys=keys or None, sfx=sfx, enter=enter, exit=exit,
                        style={"blend": "difference"}, fit=F)
            text(start, end, yy, sp(), "colorized difference C 2/3: color (hue + saturation of the gradient)", x=x,
                 layer="foreground", z=4, keys=keys or None, enter=enter, exit=exit, style={"blend": "color"}, fit=F)
            text(start, end, yy, sp(), "colorized difference C 3/3: soft-light (brightens, keeps the colour clean)",
                 x=x, layer="foreground", z=5, keys=keys or None, enter=enter, exit=exit,
                 style={"blend": "soft-light"}, fit=F)
            text(start, end, yy, sp(), "C lift: screen 22 % so letter ends over the bright wall stay coloured, not black",
                 x=x, layer="foreground", z=5, keys=keys or None, enter=enter, exit=exit, opacity=0.22,
                 style={"blend": "screen"}, fit=F)
            # glow + motion light go ON TOP (screen): under the difference layer they darkened the letters
            text(start, end, yy, sp(), "glow: blurred copy of the word, screen (over the stack)", x=x,
                 layer="foreground", z=6, keys=keys or None, enter=enter, exit=exit, opacity=0.18,
                 style={"blend": "screen", "blur": 22}, fit=F)
            glow_light(start, end, yy, g2, why)                                            # z 7 (moving light)
            return base
        c1 = g2["colors"][1]
        return text(start, end, yy, [span(word, size, grad=g2, weight=900, glow={"color": c1 + "66", "blur": 8})],
                    why + " [V2: glow + own move]", x=x, layer="behind_subject", keys=keys or None, sfx=sfx,
                    enter=enter, exit=exit, unit="element")
    if V2 and front:
        # textured front hero: semi-opaque fill (plaid/beard texture shows through) + an overlay-blend copy that
        # re-saturates the colour and pulls the shirt's light/dark pattern into the letters
        yy = fy or FRONT_Y
        base = text(start, end, yy, [span(word, size, color=color, grad=grad, weight=900, shadow=None)],
                    why + " [V2: big bold in FRONT, textured]", x=x, layer="foreground", opacity=0.84,
                    keys=keys or POP, sfx=sfx, enter=enter, exit=exit)
        text(start, end, yy, [span(word, size, color=color, grad=grad, weight=900, shadow=None)],
             "texture pass: overlay-blend copy of the front hero", x=x, layer="foreground", opacity=0.55,
             keys=keys or POP, enter=enter, exit=exit, style={"blend": "overlay"})
        return base
    return text(start, end, y, [span(word, size, color=color, grad=grad, weight=900)], why, x=x,
                layer="behind_subject", keys=keys or POP, sfx=sfx, enter=enter, exit=exit,
                opacity=0.9 if (V2 and (grad or color != INK)) else 1.0)


def support(start, end, y, words, why, x=0.48, size=0.06, unit="element", stagger=0.0, color=INK, weight=700,
            exit=None):
    spans = [span(t, size, color=c, grad=g, weight=wt) for t, c, g, wt in words] if isinstance(words, list) \
        else [span(words, size, color=color, weight=weight)]
    return text(start, end, y, spans, why, x=x, unit=unit, stagger=stagger, exit=exit)


HOLD = {"preset": "none", "duration": 0}   # payoff stays solid to the very last frame


# ------------------------------------------------------------------ SH1 hook lockup (0-3.34)
# 01 attention: 'I feel like' is already blurring in on frame 1 | 02 keyword: 'tuned' lands 1.48 behind the head
# 03 value: 'this thing' + 'it works.' | 04 curiosity: cut to 'this crushes'
support(0.0, 2.60, 0.125, "I feel like", "hook line 1 (support, ink) - type on frame 1", size=0.07,
        unit="word", stagger=0.12)
support(w(3) - 0.02, 2.60, 0.165, [("we have ", INK, None, 700), ("finally", None, ELECTRIC, 800)],
        "hook line 2: 'we have' ink + 'finally' Electric accent, word by word", size=0.07, unit="word", stagger=0.10)
hero(w(6) - 0.08, 2.60, 0.232, "tuned", grad=SUNSET, size=0.30,
     why="hook hero 'tuned' (Sunset, oversized) behind his head - the cap cuts the letters",
     sfx=[{"on": "enter", "tag": "impact", "gain_db": -22}])
support(w(7) - 0.02, 2.60, 0.345, "this thing", "connector beside the head (left), not over the face",
        x=0.2, size=0.05, unit="word", stagger=0.2)
support(w(11) - 0.02, 3.34, 0.165, "it", "'it' small ink above the hero", size=0.06)
hero(w(12) - 0.06, 3.34, 0.232, "works.", grad=ELECTRIC, size=0.27, why="'works.' Electric hero, holds to the cut",
     front=True)

# ------------------------------------------------------------------ SH2 (3.34-11.54)
support(w(14) - 0.02, w(16) + 0.20, 0.165, "this", "support 'this' over the punch-in", size=0.065)
hero(w(15) - 0.04, w(16) + 0.20, 0.242, "crushes,", grad=SUNSET, size=0.30,
     why="'crushes' Sunset hero behind the head - lands with the punch-in", sfx=[{"on": "enter", "tag": "impact",
                                                                             "gain_db": -20}], front=True)
# 'copy': echo drop (two ghost copies fall into place = the word literally copies itself)
for dy, op_, d in (() if V2 else ((-0.05, 0.22, 0.30), (-0.025, 0.38, 0.30))):
    text(w(24) - 0.02, w(24) - 0.02 + d, 0.242 + dy, [span("copy", 0.28, grad=ELECTRIC, weight=900)],
         "echo ghost of 'copy' (falls into place, then vanishes)", layer="behind_subject", opacity=op_,
         enter={"preset": "drop", "duration": 0.18, "distance": 0.03, "easing": "out_cubic"},
         exit={"preset": "fade", "duration": 0.12})
hero(w(24) - 0.02, w(27) + 0.25, 0.242, "copy", grad=ELECTRIC, size=0.28,
     why="'copy' Electric hero with an echo drop", enter={"preset": "drop", "duration": 0.2, "distance": 0.03,
                                                            "easing": "out_cubic", "blur": 10})
# 'changing': per-beat colour cycle (the word itself keeps changing)
cyc = [(INK, None), (None, SUNSET), (None, ELECTRIC), (INK, None), (None, SUNSET)]
t0, step = w(31) - 0.02, 0.11
for k, (c, g) in enumerate(cyc):
    last = k == len(cyc) - 1
    text(t0 + k * step, (w(33) + 0.30) if last else t0 + (k + 1) * step + 0.01, 0.242,
         [span("changing", 0.27, color=c, grad=g, weight=900)], f"'changing' colour cycle step {k + 1}",
         layer="behind_subject", enter={"preset": "none", "duration": 0} if k else None,
         exit={"preset": "none", "duration": 0} if not last else None, keys=POP if k == 0 else None)
# six months later: big numeral + label
if V2:
    # motion graphic: the month count rolls 1 -> 6 behind the head; 'months later' big + textured in front
    n[0] += 1
    S("add_graphic", "counter 1->6 for the spoken 'six months later' (behind the head)",
      element={"id": f"t{n[0]:02d}", "type": "counter", "start": round(w(38) - 0.02, 3), "end": round(w(41) - 0.04, 3),
               "layer": "behind_subject", "x": 0.48, "y": 0.205, "opacity": 0.9, "reason": "spoken number as a counter",
               "props": {"from": 1, "to": 6, "duration": 0.42, "easing": "out_cubic", "rounding": "round"},
               "style": {"font": LS, "weight": 900, "size": 0.34, "gradient": ELECTRIC},
               "enter": {"preset": "blur", "duration": 0.18, "blur": 14, "easing": "out_expo"},
               "exit": {"preset": "blur", "duration": 0.14, "blur": 14, "easing": "in_cubic"},
               "sfx": [{"on": "enter", "tag": "tick", "gain_db": -20}]})
    hero(w(39) - 0.02, w(41) - 0.04, 0.31, "months later", grad=SUNSET, size=0.2, front=True,
         why="'months later' big bold in front of the chest")
else:
    hero(w(38) - 0.02, w(41) - 0.04, 0.205, "6", grad=ELECTRIC, size=0.34,
         why="spoken 'six months later' -> giant numeral (said, not invented)")
    support(w(39) - 0.02, w(41) - 0.04, 0.31, "months later", "label tucked beside the numeral (right of the head)",
            x=0.755, size=0.05)
# the whole system ... isn't  (red strike draws on 'isn't' - the one red element)
support(w(41) - 0.02, 11.54, 0.165, "the whole", "support 'the whole'", size=0.065)
sys_id = hero(w(43) - 0.04, 11.54, 0.242, "system", color=INK, size=0.28, why="'system' ink hero behind the head")
n[0] += 1
S("add_graphic", "red strike-through drawn on 'isn't' (negation) - behind the head like the word it strikes",
  element={"id": f"t{n[0]:02d}", "type": "line", "start": round(w(47) - 0.02, 3), "end": 11.54,
           "layer": "behind_subject", "x": 0.16, "y": 0.247, "anchor": [0, 0], "reason": "strike-through on isn't",
           "props": {"points": [[0, 0], [0.64, 0]]}, "style": {"color": RED, "width": 14, "cap": "butt"},
           "enter": {"preset": "draw", "duration": 0.3, "easing": "in_out_cubic"},
           "sfx": [{"on": "enter", "tag": "swipe", "gain_db": -22}]})

# ------------------------------------------------------------------ SH3 (11.54-21.62)
support(w(52) - 0.02, w(65) - 0.05, 0.155, "This is what", "support 'This is what', builds on the words",
        size=0.065, unit="word", stagger=0.26)
hero(w(55) - 0.04, w(65) - 0.05, 0.228, "we do.", grad=SUNSET, size=0.28,
     why="anchor hero 'we do.' holds while the micro-captions run (2.4 s)", front=True)
text(w(68) - 0.02, w(69) - 0.06, 0.19, [span("fundamentally,", 0.105, color=INK, weight=400,
                                              font="DM Serif Display", italic=True, tracking=0)],
     "serif-italic accent for 'fundamentally' (editorial contrast inside mode A)")


def pill(start, end, y, label, x=0.5, wfrac=0.62, why="list item", dim_at=None):
    """Neon pill (Electric variant on white): ring -> dot -> capsule -> label (~0.5 s)."""
    n[0] += 1
    pid = f"p{n[0]:02d}"
    dur = end - start
    kids = [
        {"id": f"{pid}_ring", "type": "shape", "start": 0, "end": 0.16, "x": 0.5, "y": 0.5, "width": 0.075,
         "height": 1.0, "reason": "ring", "props": {"kind": "ring"},
         "style": {"stroke": {"width": 3, "color": "#00A8FF"}, "glow": {"color": "#0A6CFF", "blur": 12}},
         "enter": {"preset": "pop", "duration": 0.12, "easing": "out_back"}},
        {"id": f"{pid}_body", "type": "shape", "start": 0.12, "end": dur, "x": 0.5, "y": 0.5, "width": 1.0,
         "height": 1.0, "reason": "pill body grows from a dot", "props": {"kind": "pill"},
         "style": {"fill": "#0B0B0F", "stroke": {"width": 3, "color": "#00A8FF"},
                   "glow": {"color": "#0A6CFF", "blur": 14}},
         "enter": {"preset": "grow", "duration": 0.28, "easing": "out_expo"}},
        {"id": f"{pid}_label", "type": "text", "start": 0.32, "end": dur, "x": 0.5, "y": 0.52,
         "reason": "pill label", "props": {"spans": [{"text": label, "font": LS, "weight": 700, "size": 0.042,
                                                           "color": "#FFFFFF", "tracking": -0.01}],
                                            "align": "center"},
         "enter": {"preset": "blur", "duration": 0.18, "blur": 10, "easing": "out_expo"}},
    ]
    el = {"id": pid, "type": "group", "start": round(start, 3), "end": round(end, 3), "layer": "foreground",
          "x": x, "y": y, "width": wfrac, "height": 0.046, "reason": why, "children": kids,
          "exit": {"preset": "scale", "duration": 0.2, "easing": "in_cubic"},
          "sfx": [{"on": "enter", "tag": "pill", "gain_db": -22}]}
    if dim_at is not None:
        el["keyframes"] = [{"t": 0, "opacity": 1.0}, {"t": round(dim_at - start, 3), "opacity": 1.0},
                           {"t": round(dim_at - start + 0.2, 3), "opacity": 0.55}]
    S("add_graphic", why, element=el)


if V2:   # owner: no pills - a kinetic type list instead: numbered lines swipe in on their spoken words
    for k, (idx, label, yy) in enumerate(((69, "humans being persuaded", 0.140), (77, "how people learn", 0.192))):
        d = "slide_right" if k == 0 else "slide_left"
        text(w(idx) - 0.04, w(94) - 0.06, yy,
             [span(f"0{k + 1}  ", 0.06, grad=ELECTRIC, weight=900), span(label, 0.06, color=INK, weight=800)],
             f"list item {k + 1} (spoken) - numbered kinetic line, swipes in",
             enter={"preset": d, "duration": 0.22, "distance": 0.1, "blur": 10, "easing": "out_expo",
                    "motion_blur": True},
             exit={"preset": "slide_left", "duration": 0.16, "distance": 0.1, "blur": 10, "easing": "in_expo",
                   "motion_blur": True},
             keys=[{"t": 0, "opacity": 1.0}, {"t": round(w(77) - w(69) - 0.04, 3), "opacity": 1.0},
                   {"t": round(w(77) - w(69) + 0.16, 3), "opacity": 0.45}] if k == 0 else None)
else:
    pill(w(69) - 0.05, w(94) - 0.06, 0.150, "humans being persuaded", x=0.5, wfrac=0.66,
         why="listicle item 1 (spoken: 'humans that are being persuaded') builds on 'humans'", dim_at=w(77) - 0.05)
    pill(w(77) - 0.05, w(94) - 0.06, 0.205, "how people learn", x=0.5, wfrac=0.52,
         why="listicle item 2 ('how people learn') builds on 'how'; item 1 dims to 55 %")
hero(w(94) - 0.03, 21.93, 0.238, "permanent.", grad=ELECTRIC, size=0.30,
     why="thesis 'permanent.' lands with the snap punch-in, carries across the cut",
     sfx=[{"on": "enter", "tag": "bass-hit", "gain_db": -18}], front=True)

# ------------------------------------------------------------------ SH4 (21.62-28.96): technology (changes) vs strategy
support(21.92, w(106) - 0.05, 0.15, "The", "support 'The'", size=0.065)
tech_keys = POP + [{"t": round(w(105) - w(96) + 0.04, 3), "opacity": 1.0},
                   {"t": round(w(105) - w(96) + 0.08, 3), "opacity": 0.15},
                   {"t": round(w(105) - w(96) + 0.14, 3), "opacity": 1.0},
                   {"t": round(w(105) - w(96) + 0.20, 3), "opacity": 0.25},
                   {"t": round(w(105) - w(96) + 0.26, 3), "opacity": 0.55}]
hero(w(96) - 0.04, w(106) - 0.02, 0.222, "technology", color=GREY, size=0.30, keys=tech_keys,
     why="'technology' in grey; it flickers on 'changing' (the thing that keeps changing)",
     exit={"preset": "slide_left", "duration": 0.14, "distance": 0.06, "blur": 16, "easing": "in_cubic"})
support(w(106) - 0.02, w(115) - 0.05, 0.15, "but the", "support 'but the'", size=0.065)
hero(w(108) - 0.04, w(115) - 0.05, 0.222, "strategy", grad=SUNSET, size=0.30,
     why="contrast: 'strategy' in solid Sunset smears in as 'technology' smears out",
     enter={"preset": "slide_left", "duration": 0.16, "distance": 0.06, "blur": 16, "easing": "out_expo"},
     front=True)
support(w(117) - 0.02, w(125) - 0.05, 0.165, "very", "support 'very'", size=0.065)
hero(w(118) - 0.04, w(125) - 0.05, 0.242, "confident", grad=ELECTRIC, size=0.27,
     why="'confident' Electric hero behind the head")

# ------------------------------------------------------------------ SH5 payoff (28.46-30.36)
support(w(127) - 0.02, END, 0.122, "this is", "payoff support 'this is' (builds on each word)", size=0.07,
        unit="word", stagger=round(w(128) - w(127), 2), exit=HOLD)
hero(w(129) - 0.04, END, 0.205, "dialed.", grad=SUNSET, size=0.34, exit=HOLD,
     why="payoff 'dialed.' - biggest word of the reel, holds through the held frame",
     sfx=[{"on": "enter", "tag": "impact", "gain_db": -18}], front=True)

if V2:
    exec((HERE / "v2_graphics.py").read_text(encoding="utf-8"))

plan = {"name": "premium reel " + ("V2 (depth + motion graphics + grain)" if V2 else "v1"), "steps": steps}
out = HERE / ("plan_premium_v2.json" if V2 else "plan_premium_v1.json")
out.write_text(json.dumps(plan, indent=1))
print(len(steps), "steps ->", out)
