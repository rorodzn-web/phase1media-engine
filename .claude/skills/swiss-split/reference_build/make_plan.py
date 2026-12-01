"""EyeFly v2 in the Swiss Split style (board p1m-swiss-split; skill swiss-split).

Owner brief 2026-11-30: speaker in the bottom third and the motion graphics / text in the top two thirds (layout reel
De_5mQ0R8PE); text style, animation and theme from reel DfDSGbLgV4r; similar sound effects.

Plate: footage_src/eyefly/make_plate_split.py (card + full-screen sections from scenes.py). This plan adds:
- field PNGs with a rounded card hole (background layer) -> SAM 2 subject layer lets the head break out of the card;
- typed titles (Inter regular + bold in one line) with an orange caret, ending in an orange full stop on key words;
- hard colour flips per scene, hairline guides, tiny Space Grotesk corner labels, dotted circles, a 3D roll word
  swap, a word wheel for the list, bars, and the four-circle finale;
- one white (or ink) word above the card for every spoken word; the same word over the chest on full-screen shots;
- interface sounds: a real key click per typed letter, mouse clicks on flips/swaps/wheel steps, UI clicks on
  pop-ins, one bass boom on the final reveal. No music (none supplied / licensed).
Run: ..\\..\\.venv\\Scripts\\python.exe -I make_plan.py -> plan.json -> p1m timeline batch eyefly-swiss plan.json
"""
import json
from pathlib import Path

from p1m.graphics.effects import _text_w
from p1m.project import LIBRARY_ROOT

HERE = Path(__file__).parent
SCHED = json.loads((HERE / "schedule.json").read_text())
END = SCHED["end"]
SCENES = SCHED["scenes"]
REF_TL = json.loads(Path("Z:/Phase1Media-Editor/phase1media/projects/eyefly-reel/timelines/v0008.json")
                    .read_text(encoding="utf-8"))          # same audio + same pacing cut -> same word times
W = [w for it in REF_TL["captions"]["items"] for w in it["words"]]
T = [w["start"] for w in W]
REAL = LIBRARY_ROOT / "sfx" / "real"
ASSET = HERE / "assets"
KEYS = [REAL / f"mech_key_mccreery_0{i}.wav" for i in range(1, 9)]
MOUSE = [REAL / f"mouse_click_masgame_0{i}.wav" for i in range(1, 5)]
UI = REAL / "ui_click_ranner.mp3"
BOOM = REAL / "bass_boom_lordhannes_hit.wav"          # swell peaks ~0.40 s into the file

INTER, MONO = "Inter", "Space Grotesk"
ORANGE, INK, WHITE = "#E6905C", "#121619", "#FFFFFF"
TEXT_ON = {"black": WHITE, "cobalt": WHITE, "grey": INK, "orange": INK}
ACCENT_ON = {"black": ORANGE, "cobalt": ORANGE, "grey": ORANGE, "orange": WHITE}
REG, BOLD = 450, 700
STAGE = "foreground"     # the stage never meets the head (stage ends y 0.62, head tops out ~0.70)
EDGE = 0.17             # field copies on the foreground at scene edges: masks never cross a layout cut
AR = 1080 / 1920

steps = []


def S(op, why, **args):
    if op == "add_camera_move":
        args["reason"] = why
    steps.append({"op": op, "args": args, "why": why})


n = [0]


def el(kind, start, end, why, **kw):
    n[0] += 1
    e = {"id": f"sw{n[0]:03d}", "type": kind, "start": round(max(0.0, start), 3), "end": round(min(end, END), 3),
         "reason": why}
    e.update(kw)
    S("add_graphic", why, element=e)
    return e


def mv(preset, dur, ease="out_expo", **kw):
    m = {"preset": preset, "duration": dur, "easing": ease}
    m.update(kw)
    return m


NONE = {"preset": "none", "duration": 0}


def sfx(path, at, gain, tag, why):
    S("add_sfx", why, path=str(path), at=round(max(0.0, at), 3), gain_db=gain, tag=tag)


ki = [0]
mi = [0]


def key(at, gain=-25.0):
    sfx(KEYS[ki[0] % 8], at, gain, "tick", "key click: typed letter")
    ki[0] += 1


def click(at, gain=-15.0, why="mouse click: colour flip"):
    sfx(MOUSE[mi[0] % 4], at, gain, "click", why)
    mi[0] += 1


def ui(at, why="ui click: pop-in"):
    sfx(UI, at, -1.0, "click", why)


def scene_at(t):
    for sc in SCENES:
        if sc["start"] - 1e-6 <= t < sc["end"]:
            return sc
    return SCENES[-1]


# ------------------------------------------------------------------ building blocks
def width(spans, size):
    return sum(_text_w(t, f, wt, size) for t, f, wt, _ in spans)


def typed(spans, t0, t1, y, size, *, x=0.5, left=None, end=None, caret=None, caret_hold=0.5, exit=None,
          keys=None, why="typed title", z=6, gain=-25.0, tracking=-0.01):
    """spans = [(text, font, weight, color)]. Typewriter over t0..t1 (letters evenly spaced), keyed click per letter,
    optional orange caret that follows the letters and blinks for caret_hold s after the last one."""
    tw = width(spans, size)
    cx = left + tw / 2 if left is not None else x
    lx = cx - tw / 2
    chars = [(ch, f, wt) for t, f, wt, _ in spans for ch in t]
    solid = [i for i, (ch, _, _) in enumerate(chars) if ch.strip()]
    nn = len(solid)
    dur = max(0.05, t1 - t0)
    step = dur / nn
    e = el("text", t0, end, why, layer=STAGE, z=z, x=round(cx, 4), y=round(y, 4),
           props={"spans": [{"text": t, "font": f, "weight": wt, "size": size, "color": c, "tracking": tracking}
                            for t, f, wt, c in spans], "align": "center", "line_height": 1.0},
           enter=mv("typewriter", round(dur, 3), "linear", unit="char"), exit=exit or NONE,
           **({"keyframes": keys} if keys else {}))
    # letter times + caret positions
    times = []
    for k, ci in enumerate(solid):
        tk = t0 + k * step
        times.append(tk)
        if chars[ci][0] != "." or k < nn - 1:
            key(tk, gain)
        else:
            key(tk, gain + 4)              # the full stop lands a touch firmer
    if caret:
        cw, ch = 0.0055, size * 0.95 * AR
        kf = []
        for k, ci in enumerate(solid):
            pre = "".join(c for c, _, _ in chars[:ci + 1])
            # prefix width with the right weight per char run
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
        el("shape", t0, min(t0 + t_end, end or END), f"{why}: orange caret follows the letters", layer=STAGE, z=z + 1,
           x=kf[0]["x"], y=round(y + size * 0.04 * AR, 4), width=cw, height=round(ch, 4), props={"kind": "rect"},
           style={"fill": caret}, enter=NONE, exit=NONE, keyframes=kf)
    return e, lx, lx + tw


def label(text, x, y, color, t0, t1, *, size=0.022, anchor="center", opacity=0.75, why="corner label", typed_in=False):
    tw = _text_w(text, MONO, 500, size) * 1.18
    cx = x if anchor == "center" else (x + tw / 2 if anchor == "left" else x - tw / 2)
    return el("text", t0, t1, why, layer=STAGE, z=5, x=round(cx, 4), y=round(y, 4), opacity=opacity,
              props={"spans": [{"text": text, "font": MONO, "weight": 500, "size": size, "color": color,
                                "tracking": 0.18}], "align": "center", "line_height": 1.0},
              enter=mv("typewriter", 0.25, "linear", unit="char") if typed_in else mv("fade", 0.12), exit=NONE)


def field(sc):
    a, b = sc["start"], sc["end"]
    parts = [(a, a + EDGE, "foreground", "scene edge (head clipped by the card for a few frames)"),
             (a + EDGE, b - EDGE, "background", "SAM 2 subject on top: the head breaks out of the card"),
             (b - EDGE, b, "foreground", "scene edge")]
    for t0, t1, layer, why in parts:
        el("media", t0, t1, f"colour field {sc['field']} with the speaker-card hole ({why})", layer=layer,
           z=1, x=0.5, y=0.5, width=1.0, height=1.0,
           props={"src": str((ASSET / f"field_{sc['field']}.png").resolve()), "kind": "image", "fit": "cover",
                  "radius": 0},
           style={"shadow": {"x": 0, "y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}}, enter=NONE, exit=NONE)


def corner(sc, idx, total=9):
    c = TEXT_ON[sc["field"]]
    label("MASTERCLASS", 0.075, 0.118, c, sc["start"], sc["end"], anchor="left", why="corner label (left)")
    label(f"{idx:02d} / {total:02d}", 0.87, 0.118, c, sc["start"], sc["end"], anchor="right",
          why="corner label: section counter")


def guides(y0, y1, t0, t1, color, nodes=(), why="hairline guides"):
    for y in (y0, y1):
        el("line", t0, t1, why, layer=STAGE, z=3, x=0.0, y=round(y, 4), opacity=0.45,
           props={"points": [[0, 0], [1.0, 0]]}, style={"color": color, "width": 2, "cap": "butt"},
           enter=mv("draw", 0.4, "out_cubic"), exit=NONE)
        for nx in nodes:
            el("shape", t0 + 0.25, t1, "guide node square", layer=STAGE, z=3, x=round(nx, 4), y=round(y, 4),
               width=0.011, height=round(0.011 * AR, 4), props={"kind": "rect"}, style={"fill": color},
               opacity=0.8, enter=mv("pop", 0.15, "out_back"), exit=NONE)


def dots(cx, cy, d, t0, t1, color="white", opacity=0.35, enter_at=None, why="dotted circle"):
    return el("media", enter_at if enter_at is not None else t0, t1, why, layer=STAGE, z=2, x=round(cx, 4),
              y=round(cy, 4), width=d, height=round(d * AR, 4), opacity=opacity,
              props={"src": str((ASSET / f"dots_{color}.png").resolve()), "kind": "image", "fit": "contain",
                     "radius": 0},
              style={"shadow": {"x": 0, "y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}},
              enter=mv("scale", 0.3, "out_cubic"), exit=NONE)


def rect(t0, t1, x, y, w, h, fill, why, enter=None, z=4, opacity=1.0):
    return el("shape", t0, t1, why, layer=STAGE, z=z, x=round(x, 4), y=round(y, 4), width=round(w, 4),
              height=round(h, 4), props={"kind": "rect"}, style={"fill": fill}, opacity=opacity,
              enter=enter or mv("wipe_up", 0.22, "out_expo"), exit=NONE)


def sp(text, weight=REG, color=WHITE, font=INTER):
    return (text, font, weight, color)


# ------------------------------------------------------------------ fields, flips, layout switches, corners
split_idx = 0
for k, sc in enumerate(SCENES):
    if k > 0:
        click(sc["start"] - 0.01, -15.0, f"mouse click: hard cut to {sc['mode']} {sc['field'] or ''}")
    if sc["mode"] == "split":
        split_idx += 1
        field(sc)
        corner(sc, split_idx)

# ------------------------------------------------------------------ spoken-word captions (one word, hard swap)
CAP_Y, CAP_Y_FULL, CAP_SIZE, LEAD = 0.655, 0.74, 0.052, 0.1
pages = []
i = 0
while i < len(W):
    j = i
    txt = W[i]["text"]
    nxt = T[i + 1] if i + 1 < len(W) else END
    if nxt - T[i] < 0.2 and i + 1 < len(W) and len(txt) + len(W[i + 1]["text"]) <= 12:
        j = i + 1                           # glue a very short word to the next one (layout reel shows 1-2 words)
        txt = f"{txt} {W[j]['text']}"
    p_end = T[j + 1] - LEAD if j + 1 < len(W) else END
    p_end = min(p_end, W[j].get("end", p_end) + 0.35) if j + 1 < len(W) else END
    pages.append((T[i] - LEAD, p_end, txt))
    i = j + 1
for a, b, txt in pages:
    for sc in SCENES:                        # split a page at scene changes so its colour follows the field
        s0, s1 = max(a, sc["start"]), min(b, sc["end"])
        if s1 - s0 < 0.02:
            continue
        full = sc["mode"] == "full"
        col = WHITE if full else TEXT_ON[sc["field"]]
        shadow = {"x": 0, "y": 3, "blur": 12, "color": "rgba(0,0,0,0.45)"} if full else None
        spn = {"text": txt, "font": INTER, "weight": BOLD, "size": CAP_SIZE, "color": col, "tracking": -0.01}
        if shadow:
            spn["shadow"] = shadow
        el("text", s0, s1, f"spoken word '{txt}' ({'chest, full screen' if full else 'above the card'})",
           layer="foreground", z=30, x=0.5, y=CAP_Y_FULL if full else CAP_Y, props={"spans": [spn], "align": "center", "line_height": 1.0},
           enter=NONE, exit=NONE)

# ------------------------------------------------------------------ camera: small pushes on full-screen shots only
HT, H_T = 0.234, 0.255


def K(t, s, e="ease_in_out"):
    a = 0.4 if abs(s - 1) < 1e-6 else (H_T - HT * s) / (1 - s)
    return {"t": round(t, 3), "scale": s, "anchor": [0.5, round(min(max(a, 0.0), 1.0), 4)], "easing": e}


for (a, b), (hit, why) in zip([(5.22, 7.06), (10.12, 11.62), (16.84, 20.48), (29.10, 29.56)],
                              [(T[19], "full-screen push on 'excited'"), (T[43], "full-screen push on 'here'"),
                               (T[78], "full-screen push on 'common'"), (T[118], "full-screen push on 'Ultimately'")]):
    S("add_camera_move", why, kind="keyframes", start=a, end=b - 0.001,
      keys=[K(a, 1.0), K(hit - 0.06, 1.01), K(hit + 0.2, 1.08, "ease_out_back"), K(b - 0.001, 1.09)])

# =================================================================== 01 black 0.00-2.38  Welcome to the Masterclass.
sc = SCENES[0]
guides(0.30 - 0.04, 0.30 + 0.04, 0.0, sc["end"], WHITE, nodes=(0.105, 0.895), why="hook: hairline guides from frame 1")
typed([sp("Welcome to the")], 0.0, T[2] + 0.1, 0.215, 0.06, end=sc["end"], why="hook: setup line typed on frame 1")
typed([sp("Masterclass", BOLD), sp(".", BOLD, ORANGE)], T[3], T[3] + 0.62, 0.30, 0.14, end=sc["end"],
      caret=ORANGE, caret_hold=0.25, why="hook: key word typed, orange caret -> orange full stop")
dots(0.5, 0.47, 0.62, 0.0, sc["end"], enter_at=0.35, opacity=0.28, why="hook: faint dotted circle in the stage")

# =================================================================== 02 grey 2.38-5.22  how to build / steps
sc = SCENES[1]
c = INK
typed([sp("How to ", REG, c), sp("build", BOLD, c)], T[9], T[11] + 0.24, 0.155, 0.1, end=sc["end"], caret=ORANGE,
      caret_hold=0.4, why="title typed on the words")
BASE = 0.47
for k, (x, h) in enumerate(((0.3, 0.06), (0.5, 0.11), (0.7, 0.16))):
    t = T[11] + 0.05 + k * 0.12
    rect(t, sc["end"], x, BASE - h / 2, 0.16, h, INK, f"diagram step {k + 1} rises on 'build'")
    ui(t, "ui click: step rises")
    label(f"{k + 1:02d}", x, BASE + 0.018, INK, t, sc["end"], size=0.024, why=f"step number {k + 1:02d}")
rect(T[15] - 0.02, sc["end"], 0.7, BASE - 0.08, 0.16, 0.16, ORANGE, "top step turns orange on 'practice'", z=5,
     enter=mv("wipe_up", 0.2, "out_expo"))
ui(T[15] - 0.02, "ui click: top step turns orange")
el("line", T[13] - 0.02, sc["end"], "arrow draws up the steps on 'successful'", layer=STAGE, z=6, x=0.16,
   y=0.43, props={"points": [[0, 0], [0.22, -0.055], [0.44, -0.13], [0.68, -0.21]], "arrow": True},
   style={"color": INK, "width": 3, "cap": "round"}, enter=mv("draw", 0.4, "in_out_cubic"), exit=NONE)
typed([sp("a successful ", REG, c), sp("coaching practice", BOLD, c), sp(".", BOLD, ORANGE)], T[12], T[15] + 0.3,
      0.56, 0.052, end=sc["end"], why="support line typed: a successful coaching practice.", gain=-27.0)

# =================================================================== 04 cobalt 7.06-9.38  My name is Eric Edmeades
sc = SCENES[3]
typed([sp("My name is")], T[26], T[28] + 0.1, 0.235, 0.055, end=8.95, exit=mv("fade", 0.15, "in_cubic"),
      why="name setup typed")
guides(0.33 - 0.035, 0.33 + 0.035, T[29] - 0.2, 8.95, WHITE, nodes=(0.1, 0.9), why="guides around the name")
name, _, _ = typed([sp("Eric "), sp("Edmeades", BOLD), sp(".", BOLD, ORANGE)], T[29], T[31], 0.33, 0.12,
                   end=sc["end"], caret=ORANGE, caret_hold=0.2, why="name typed, orange full stop",
                   keys=[{"t": 0, "scale": 1.0, "easing": "linear"},
                         {"t": round(8.98 - T[29], 3), "scale": 1.0, "easing": "in_out_cubic"},
                         {"t": round(9.36 - T[29], 3), "scale": 0.32}])
label("YOUR HOST", 0.5, 0.40, WHITE, T[33], 8.95, size=0.03, opacity=0.85, why="'I'll be your host' label",
      typed_in=True)
for k in range(9):
    key(T[33] + k * 0.25 / 9, -29.0)
click(8.98, -18.0, "mouse click: name shrinks out (section close)")

# =================================================================== 05 orange 9.38-10.12  Here's why.
sc = SCENES[4]
typed([sp("Here's ", REG, INK), sp("why", BOLD, INK), sp(".", BOLD, WHITE)], T[36], T[37] + 0.18, 0.33, 0.16,
      end=sc["end"], caret=WHITE, caret_hold=0.2, why="typed on the orange field, white accent")

# =================================================================== 07 black 11.62-13.62  curious -> intrigued
sc = SCENES[6]
dots(0.5, 0.36, 0.66, sc["start"], sc["end"], opacity=0.3, why="dotted circle behind the swap")
typed([sp("It means that you're")], T[46], T[49] + 0.12, 0.22, 0.055, end=sc["end"], why="setup typed")
el("text", T[50] - 0.04, T[52] - 0.04, "CURIOUS rolls in", layer=STAGE, z=6, x=0.5, y=0.36,
   props={"spans": [{"text": "Curious", "font": INTER, "weight": BOLD, "size": 0.16, "color": WHITE,
                     "tracking": -0.02}], "align": "center", "line_height": 1.0},
   enter=mv("flip", 0.22, "out_cubic"), exit=mv("flip", 0.16, "in_cubic"))
el("text", T[52] - 0.04, sc["end"], "3D roll swap: CURIOUS -> INTRIGUED.", layer=STAGE, z=6, x=0.5, y=0.36,
   props={"spans": [{"text": "Intrigued", "font": INTER, "weight": BOLD, "size": 0.16, "color": WHITE,
                     "tracking": -0.02}, {"text": ".", "font": INTER, "weight": BOLD, "size": 0.16,
                                          "color": ORANGE}], "align": "center", "line_height": 1.0},
   enter=mv("flip", 0.22, "out_cubic"), exit=NONE)
click(T[50] - 0.04, -16.0, "mouse click: word rolls in")
click(T[52] - 0.04, -16.0, "mouse click: 3D roll swap")
label("OR", 0.5, 0.47, WHITE, T[51], T[52] + 0.3, size=0.026, why="'or' between the two words")

# =================================================================== 08 grey 13.62-16.84  A growing / or / B starting one
sc = SCENES[7]
L0 = 0.17
typed([sp("Either", REG, INK)], T[54], T[54] + 0.3, 0.165, 0.05, left=L0, end=sc["end"], why="'either' typed")
label("A", 0.1, 0.245, INK, T[55], sc["end"], size=0.03, why="option letter A")
typed([sp("Growing", BOLD, INK)], T[55], T[55] + 0.42, 0.245, 0.1, left=L0, end=sc["end"], caret=ORANGE,
      caret_hold=0.3, why="option A typed")
label("YOUR EXISTING COACHING PRACTICE", L0, 0.30, INK, T[56], sc["end"], size=0.024, anchor="left",
      why="option A detail (spoken)", typed_in=True)
for k in range(10):
    key(T[56] + k * 0.025, -30.0)
el("line", T[60] - 0.04, sc["end"], "hairline divider on 'or'", layer=STAGE, z=3, x=0.1, y=0.36,
   props={"points": [[0, 0], [0.8, 0]]}, style={"color": INK, "width": 2, "cap": "butt"}, opacity=0.6,
   enter=mv("draw", 0.35, "out_cubic"), exit=NONE)
rect(T[60], sc["end"], 0.5, 0.36, 0.014, round(0.014 * AR, 4), ORANGE, "orange node on the divider ('or')", z=4,
     enter=mv("pop", 0.16, "out_back"))
ui(T[60], "ui click: divider node")
label("OR", 0.86, 0.34, INK, T[60], sc["end"], size=0.022, anchor="right", why="'or' label")
label("B", 0.1, 0.445, INK, T[61], sc["end"], size=0.03, why="option letter B")
typed([sp("Starting one", BOLD, INK), sp(".", BOLD, ORANGE)], T[61], T[62] + 0.25, 0.445, 0.095, left=L0,
      end=sc["end"], caret=ORANGE, caret_hold=0.2, why="option B typed, orange full stop")

# =================================================================== 10 cobalt 20.48-24.76  help people / bars
sc = SCENES[9]
typed([sp("You like to")], T[83], T[85] + 0.12, 0.14, 0.065, end=sc["end"], why="setup typed")
typed([sp("help people", BOLD), sp(".", BOLD, ORANGE)], T[86], T[87] + 0.3, 0.215, 0.12, end=sc["end"],
      caret=ORANGE, caret_hold=0.2, why="key phrase typed, orange full stop")
BX0, BX1 = 0.12, 0.88
for k, (a, b, y, fill_to, col) in enumerate(((95, 96, 0.36, 0.55, WHITE), (97, 98, 0.47, 0.80, ORANGE))):
    lab = f"{W[a]['text'].capitalize()} {W[b]['text'].strip('.,')}"
    typed([sp(lab)], T[a], T[b] + 0.12, y, 0.05, left=BX0, end=sc["end"], why=f"bar label typed: {lab}", gain=-27.0)
    label(f"{k + 1:02d}", BX1, y, WHITE, T[a], sc["end"], size=0.024, anchor="right", why="bar number")
    el("line", T[a], sc["end"], "bar track hairline", layer=STAGE, z=3, x=BX0, y=round(y + 0.035, 4),
       props={"points": [[0, 0], [BX1 - BX0, 0]]}, style={"color": WHITE, "width": 2, "cap": "butt"}, opacity=0.35,
       enter=mv("draw", 0.3, "out_cubic"), exit=NONE)
    rect(T[b] - 0.02, sc["end"], (BX0 + fill_to) / 2, y + 0.035, fill_to - BX0, 0.011, col,
         f"bar fill grows on '{W[b]['text']}'", enter=mv("wipe_right", 0.4, "out_cubic"))
    ui(T[b] - 0.02, "ui click: bar fills")

# =================================================================== 11 black 24.76-29.10  maybe in their <wheel>
sc = SCENES[10]
dots(0.62, 0.36, 0.72, sc["start"], sc["end"], opacity=0.25, why="dotted circle behind the wheel")
LEAD_R = 0.385
for txt, t0, t1, ent in (("maybe in their", sc["start"] + 0.02, T[113] - 0.04, mv("fade", 0.15)),
                          ("or in their", T[113] - 0.04, sc["end"], mv("flip", 0.2, "out_cubic"))):
    tw = _text_w(txt, INTER, REG, 0.045)
    el("text", t0, t1, f"wheel lead word: {txt}", layer=STAGE, z=6, x=round(LEAD_R - tw / 2, 4), y=0.36,
       props={"spans": [{"text": txt, "font": INTER, "weight": REG, "size": 0.045, "color": WHITE}],
              "align": "center", "line_height": 1.0},
       enter=ent, exit=mv("flip", 0.16, "in_cubic") if txt.startswith("maybe") else NONE)
click(T[113] - 0.04, -17.0, "mouse click: lead word rolls to 'or in their'")
el("shape", sc["start"] + 0.1, sc["end"], "orange dot beside the lead word", layer=STAGE, z=6, x=0.405,
   y=0.362, width=0.013, height=round(0.013 * AR, 4), props={"kind": "circle"}, style={"fill": ORANGE},
   enter=mv("pop", 0.16, "out_back"), exit=NONE)
ITEMS = ["Business", "Health & Fitness", "Relationship", "Parenting"]
STEPS_T = [T[102], T[106], T[112], T[116]]
SLOT = {0: (0.0, 1.0, 1.0), 1: (0.05, 0.86, 0.42), 2: (0.094, 0.74, 0.2), 3: (0.128, 0.64, 0.08)}
WX = 0.43


def slot_state(s):
    """(dy, scale, opacity) for a wheel slot; fractional slots interpolate, beyond 3 fades out."""
    a = abs(s)
    if a > 3:
        dy, sc_, op = 0.15, 0.6, 0.0
    else:
        lo, hi = int(a), min(3, int(a) + 1)
        f = a - lo
        dy, sc_, op = (SLOT[lo][j] * (1 - f) + SLOT[hi][j] * f for j in range(3))
    return (dy if s > 0 else -dy), sc_, op


seq = [ITEMS[(k - 2) % 4] for k in range(10)]          # cyclic wheel: ... B H R P B H ... (spoken items only)
for k, name in enumerate(seq):
    kf = []
    for step in range(5):            # step 0 = before 'business' (wheel parked half a slot early, nothing active)
        s = k - 1 - step - (0.5 if step == 0 else 0)
        t_rel = 0.0 if step == 0 else STEPS_T[step - 1] - sc["start"]
        dy, scl, op = slot_state(s)
        if step == 0 and abs(s) < 0.6:
            op = min(op, 0.55)
        tw = _text_w(name, INTER, 500, 0.048) * scl
        if step:
            prev = kf[-1]
            kf.append({"t": round(t_rel - 0.16, 3), "x": prev["x"], "y": prev["y"], "scale": prev["scale"],
                       "opacity": prev["opacity"], "easing": "in_out_cubic"})
        kf.append({"t": round(max(0.0, t_rel + (0.14 if step else 0)), 3), "x": round(WX + tw / 2, 4),
                   "y": round(0.36 + dy, 4), "scale": scl, "opacity": op, "easing": "in_out_cubic"})
    el("text", sc["start"] + 0.02, sc["end"], f"word wheel option: {name}", layer=STAGE, z=6, x=kf[0]["x"],
       y=kf[0]["y"], props={"spans": [{"text": name, "font": INTER, "weight": 500, "size": 0.048, "color": WHITE}],
                            "align": "center", "line_height": 1.0},
       enter=mv("fade", 0.2), exit=NONE, keyframes=kf)
for t in STEPS_T:
    click(t - 0.16, -17.0, "mouse click: wheel steps to the spoken item")
    sfx(MOUSE[3], t - 0.08, -22.0, "click", "wheel tick")

# =================================================================== 13 grey 29.56-end  help people have a better QUALITY OF LIFE.
sc = SCENES[12]
typed([sp("What you want to do is", REG, INK)], T[119], T[124] + 0.1, 0.165, 0.045, end=END, why="setup typed",
      gain=-28.0)
typed([sp("help people have a better", REG, INK)], T[125], T[129] + 0.1, 0.215, 0.062, end=END, why="setup typed",
      gain=-27.0)
CX, CY, D, OFF = 0.5, 0.435, 0.34, 0.165
circ = [("BUSINESS", CX, CY - OFF * AR, 0.5, 0.285), ("HEALTH", CX - OFF, CY, 0.22, 0.392),
        ("RELATIONSHIP", CX + OFF, CY, 0.78, 0.392), ("PARENTING", CX, CY + OFF * AR, 0.5, 0.588)]
for k, (lab, x, y, lx_, ly) in enumerate(circ):
    t = T[125] + k * 0.22
    dots(x, y, D, t, END, color="ink", opacity=0.55, why=f"finale circle: {lab}")
    ui(t, "ui click: circle pops in")
    label(lab, lx_, ly, INK, t + 0.08, END, size=0.022, why=f"finale circle label: {lab} (spoken earlier)")
typed([sp("Quality of ", REG, INK), sp("life", BOLD, INK), sp(".", BOLD, ORANGE)], T[130], T[132] + 0.12, CY, 0.075,
      end=END, caret=ORANGE, caret_hold=0.15, why="finale typed in the centre, orange full stop")
sfx(BOOM, T[132] + 0.12 - 0.40, -14.0, "impact", "low boom: the single biggest reveal (quality of life.)")

plan = {"name": "EyeFly v2 - Swiss Split", "steps": steps}
(HERE / "plan.json").write_text(json.dumps(plan, indent=1), encoding="utf-8")
print(len(steps), "steps;", sum(1 for s in steps if s["op"] == "add_sfx"), "sfx;",
      sum(1 for s in steps if s["op"] == "add_graphic"), "graphics")
