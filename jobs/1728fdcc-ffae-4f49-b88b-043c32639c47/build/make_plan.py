"""Lovable job 1728fdcc: Talking Head, captions 'gold_heroes', effects subtle_zoom + smooth_zoom, SFX only, 9:16.
Gold-hero talking-head system from the owner's approved EyeFly build (gold-page-cutaway skill) WITHOUT the paper
pages (not selected in this job): honey-gold League Spartan heroes behind the head (SAM 2 matte), white heroes for
names / connective ideas, white Poppins support above the head and word-by-word chest captions.
Cut (auto pacing): c001 0-8.98 | c002 8.98-9.88 | c003 9.88-25.38 | c004 25.38-28.54 | c005 28.54-32.16.
Jump cuts: 8.98 and 28.54 smooth zoom transitions (smooth_zoom chip); 9.88 and 25.38 hidden by a framing change.
Camera: subtle punch-ins on the payoff heroes (subtle_zoom chip), pull-outs on sentence resets / names / list.
Sound: approved iPhone taps on small words (-12 dB), subtle impact (-18 dB) on gold payoff heroes. No music.
"""
import json
import sys
from pathlib import Path

from p1m.graphics.effects import _text_w
from p1m.project import LIBRARY_ROOT

TLP = Path(sys.argv[1])
OUTP = Path(sys.argv[2])
TL = json.loads(TLP.read_text(encoding="utf-8"))
W = [w for it in TL["captions"]["items"] for w in it["words"]]
T = [w["start"] for w in W]
END = 32.16
REAL = LIBRARY_ROOT / "sfx" / "real"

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
S("add_effect", "minimal film grain", effect="grain",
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


# =================================================================== camera (subtle_zoom): head top kept at H_T
def cam_sec(why, keys):
    cam(why, keys[0][0], keys[-1][0], keys)


C1, C2, C3, C4 = 8.98, 9.88, 25.38, 28.54
cam_sec("hook: slow push, punch-in as MASTERCLASS lands behind his head; pull-out resets for 'all about how to', "
        "punch on the payoff COACHING PRACTICE",
        [(0.0, 1.0), (T[3] - 0.08, 1.03), (T[3] + 0.14, 1.11, PUNCH), (2.38, 1.12), (2.80, 1.03, EO),
         (T[14] - 0.1, 1.04), (T[14] + 0.12, 1.13, PUNCH), (T[19] - 0.08, 1.14)])
cam_sec("punch on EXCITED, pull out to introduce the name",
        [(T[19] - 0.08, 1.14), (T[19] + 0.14, 1.21, PUNCH), (T[29] - 0.36, 1.22), (T[29] + 0.12, 1.04, EO),
         (C1, 1.05)])
cam_sec("jump cut at 8.98: tighter framing after the smooth-zoom transition, punch on WHY",
        [(C1, 1.10), (T[37] - 0.1, 1.10), (T[37] + 0.12, 1.18, PUNCH), (C2, 1.19)])
cam_sec("jump cut at 9.88: wider framing hides it; punch on CURIOUS, slow push through INTRIGUED",
        [(C2, 1.03), (T[50] - 0.08, 1.04), (T[50] + 0.14, 1.12, PUNCH), (T[55] - 0.1, 1.14)])
cam_sec("punch on GROWING, push further on STARTING ONE, pull out as he turns to the viewer, punch on IN COMMON",
        [(T[55] - 0.1, 1.14), (T[55] + 0.12, 1.20, PUNCH), (T[61] - 0.1, 1.21), (T[61] + 0.12, 1.26, PUNCH),
         (T[63], 1.26), (T[66] + 0.2, 1.06, EO), (T[77] - 0.1, 1.07), (T[77] + 0.12, 1.15, PUNCH), (T[83] - 0.06, 1.16)])
cam_sec("pull-out resets for 'you like to help people'; punch on HELP PEOPLE; escalating punches on RESULTS -> PERFORMANCE",
        [(T[83] - 0.06, 1.16), (T[83] + 0.3, 1.04, EO), (T[86] - 0.1, 1.04), (T[86] + 0.12, 1.12, PUNCH),
         (T[96] - 0.1, 1.13), (T[96] + 0.12, 1.18, PUNCH), (T[98] - 0.1, 1.18), (T[98] + 0.12, 1.24, PUNCH),
         (T[99] - 0.04, 1.24)])
cam_sec("list reset (pull out), punch on BUSINESS",
        [(T[99] - 0.04, 1.24), (T[99] + 0.3, 1.04, EO), (T[102] - 0.1, 1.04), (T[102] + 0.12, 1.12, PUNCH),
         (C3, 1.12)])
cam_sec("jump cut at 25.38: wider framing hides it; punch on HEALTH & FITNESS, pull on RELATIONSHIP, punch on PARENTING",
        [(C3, 1.05), (T[106] - 0.1, 1.06), (T[106] + 0.12, 1.14, PUNCH), (T[112] - 0.1, 1.14),
         (T[112] + 0.16, 1.05, EO), (T[116] - 0.1, 1.06), (T[116] + 0.12, 1.14, PUNCH), (C4, 1.15)])
cam_sec("finale after the smooth-zoom transition: wide, slow drift, punch on QUALITY OF LIFE",
        [(C4, 1.03), (T[130] - 0.1, 1.07), (T[130] + 0.14, 1.16, PUNCH), (END, 1.18)])

# =================================================================== smooth_zoom transitions on two jump cuts
S("set_transition", "smooth zoom hides the jump cut into 'and here's why'", kind="zoom", at=C1, duration=0.3)
S("set_transition", "smooth zoom hides the jump cut into the finale 'Ultimately'", kind="zoom", at=C4, duration=0.3)

# =================================================================== text
mvk = [0]


def H(text, start, end, *, gold=True, impact=None, y=0.25, width=None, hold=False, why="hero"):
    if width is None:
        L = len(text)
        width = 0.5 if L <= 4 else 0.74 if L <= 7 else 0.84 if L <= 11 else 0.90
    e = hero(text, start, end, y=y, width=width, gold=gold, hold=hold, why=why, move=mvk[0] % 6,
             impact=gold if impact is None else impact)
    mvk[0] += 1
    return e


# 0.00-2.38 hook
line([0, 1, 2], SUP_Y, 0.062, 2.38, weight=500, exit=mv("slide_left", 0.14, "in_expo", dist=0.12),
     why="hook support (white, above the hero) - on frame 1", tap=None)
H("MASTERCLASS", T[3] - 0.06, 2.38, y=0.262, width=0.90, why="hook hero")
line([4, 5, 6], CHEST_Y, 0.08, 2.38, why="chest micro")
# 2.38-5.3 what it is about
line([7, 8, 9, 10], CHEST_Y, 0.08, T[11] - 0.02, why="chest micro")
line([11, 12, 13], CHEST_Y, 0.08, T[14] - 0.02, why="chest micro")
H("COACHING PRACTICE", T[14] - 0.06, T[16] - 0.04, why="payoff: what the masterclass builds")
# 5.3-8.98 excited / name
line([16, 17, 18], CHEST_Y, 0.08, T[19] - 0.02, why="chest micro")
H("EXCITED", T[19] - 0.06, T[26] - 0.02, width=0.80)
line([20, 21, 22, 23], CHEST_Y, 0.08, T[24] - 0.02, why="chest micro")
line([24, 25], CHEST_Y, 0.08, T[26] - 0.02, why="chest micro")
line([26, 27, 28], SUP_Y, 0.062, T[35] - 0.04, weight=500, why="name support (white, above the head)")
H("ERIC EDMEADES", T[29] - 0.06, T[35] - 0.04, gold=False, why="name (white)")
line([31, 32, 33, 34], CHEST_Y, 0.08, T[35] - 0.04, why="chest micro")
# 8.98-9.88 here's why
line([35, 36], SUP_Y, 0.062, T[40] - 0.04, weight=500, why="support above the head")
H("WHY", T[37] - 0.06, T[40] - 0.04, width=0.46)
line([38, 39], CHEST_Y, 0.08, T[40] - 0.04, why="chest micro")
# 9.88-13.6 because if you're here
line([40, 41, 42, 43], SUP_Y, 0.062, T[46] - 0.04, weight=500, why="support above the head")
line([44, 45], CHEST_Y, 0.08, T[46] - 0.02, why="chest micro")
line([46, 47, 48, 49], CHEST_Y, 0.08, T[50] - 0.02, why="chest micro")
H("CURIOUS", T[50] - 0.06, T[52] - 0.04, width=0.78)
line([51], SUP_Y, 0.062, T[52] - 0.04, weight=500, why="'or' above the head")
H("INTRIGUED", T[52] - 0.06, T[54] - 0.04, gold=False, impact=False, width=0.84)
line([53], CHEST_Y, 0.08, T[54] - 0.04, why="chest micro")
# 13.6-20.4 growing / starting / in common
line([54], SUP_Y, 0.062, T[57] - 0.04, weight=500, why="support above the head")
H("GROWING", T[55] - 0.06, T[60] - 0.04, width=0.80)
line([56, 57], CHEST_Y, 0.08, T[58] - 0.02, why="chest micro")
line([58, 59], CHEST_Y, 0.08, T[60] - 0.02, why="chest micro")
line([60], SUP_Y, 0.062, T[63] - 0.04, weight=500, why="support above the head")
H("STARTING ONE", T[61] - 0.06, T[63] - 0.04, gold=False, impact=False)
line([63, 64, 65], CHEST_Y, 0.08, T[66] - 0.02, why="chest micro")
line([66, 67], CHEST_Y, 0.08, T[68] - 0.02, why="chest micro")
line([68, 69, 70, 71], CHEST_Y, 0.08, T[72] - 0.02, why="chest micro")
line([72, 73, 74, 75, 76], SUP_Y, 0.058, T[79] - 0.04, weight=500, why="support above the head")
H("IN COMMON", T[77] - 0.06, T[79] - 0.04, gold=False, impact=False, width=0.86)
line([79, 80, 81, 82], CHEST_Y, 0.08, T[83] - 0.04, why="chest micro")
# 20.4-24.36 help people / results / performance
line([83, 84, 85], SUP_Y, 0.062, T[88] - 0.04, weight=500, why="support above the head")
H("HELP PEOPLE", T[86] - 0.06, T[88] - 0.04, width=0.86, why="payoff: what we have in common")
line([88, 89, 90, 91], CHEST_Y, 0.08, T[92] - 0.02, why="chest micro")
line([92, 93, 94], CHEST_Y, 0.08, T[95] - 0.02, why="chest micro")
line([95], SUP_Y, 0.062, T[97] - 0.04, weight=500, why="'better' above the head")
H("RESULTS", T[96] - 0.06, T[97] - 0.04, gold=False, impact=False, width=0.76)
line([97], SUP_Y, 0.062, T[99] - 0.04, weight=500, why="'better' above the head")
H("PERFORMANCE", T[98] - 0.06, T[99] - 0.04, width=0.88)
# 24.36-28.54 minimal numbered list (gold numbers, item hero behind the head)
items = [("BUSINESS", [99, 100, 101], 102), ("HEALTH & FITNESS", [103, 104, 105], 106),
         ("RELATIONSHIP", [109, 110, 111], 112), ("PARENTING", [113, 114, 115], 116)]
for k, (label, sup, hi) in enumerate(items):
    nxt = T[items[k + 1][1][0]] - 0.04 if k + 1 < len(items) else C4
    word(f"{k + 1:02d}", T[sup[0]] - 0.02, nxt, 0.5, 0.105, 0.068, font=HERO_F, weight=900, grad=GOLD,
         enter=mv("drop", 0.14, dist=0.05), exit=mv("fade", 0.08, "in_cubic"), why=f"list number {k + 1:02d}")
    line(sup, SUP_Y, 0.058, nxt, weight=500, why=f"list item {k + 1} connective")
    H(label, T[hi] - 0.06, nxt, gold=False, impact=False, width=0.86 if len(label) > 9 else 0.72,
      why=f"list item {k + 1} (white; gold kept for payoffs, numbers carry the gold)")
line([117], CHEST_Y, 0.08, C4, why="chest micro: 'style'")
# 28.54-32.16 finale
H("ULTIMATELY", max(C4 + 0.16, T[118] - 0.06), T[125] - 0.04, gold=False, impact=False, width=0.84,
  why="finale opener (white) after the smooth zoom")
line([119, 120, 121, 122, 123, 124], SUP_Y, 0.056, T[125] - 0.04, weight=500, why="support above the head")
line([125, 126, 127], CHEST_Y, 0.08, T[128] - 0.02, why="chest micro")
line([128, 129], SUP_Y, 0.062, END, weight=500, exit=NONE, why="support above the payoff")
H("QUALITY OF LIFE", T[130] - 0.06, END, hold=True, width=0.90, why="final payoff, holds to the end")

# ------------------------------------------------------------------ approved real iPhone taps, rotated, >= 70 ms apart
last = -1.0
for k, (t, g) in enumerate(sorted(TAPS)):
    t = max(t, last + 0.07)
    last = t
    S("add_sfx", f"word tap {k}", path=str(REAL / f"iphone_typing_caitlin_0{k % 6 + 1}.wav"), at=round(t, 3),
      gain_db=g, tag="tick")

plan = {"name": "Talking head gold heroes (32.16 s)", "steps": steps}
OUTP.write_text(json.dumps(plan, indent=1), encoding="utf-8")
print(len(steps), "steps,", len(TAPS), "taps")
