"""Bold style - plan generator (starter template + the engine test on the hormozi-dialed fixture).

Bold = one heavy lowercase geometric sans (Montserrat 800/900), two colours (white + orange #F15A07), ONE white word
at a time at chest height, two-tier hero stacks that sandwich the head (upper stack behind it, lower stack in front
of the chest), fast punch-ins on the payoff line, one black-and-white beat for the negative line, low hits on the
big events only. Board: References/style_boards/p1m-bold (style_guide.md / style_tokens.json, copied next to this
file in ../references/).

Copy this file for a new edit and replace BEATS (the beats must be things the speaker says). Run:
    python -I make_plan.py [project] > plan_bold.json
    p1m timeline batch <project> plan_bold.json --dry-run && p1m timeline batch <project> plan_bold.json
Times are phrase anchors ({"$phrase": ..}) so the plan survives the base cut.

Face lock (the reel's stabilizer look, measured 2026-12-11): the camera holds the speaker's NOSE at (0.50, 0.44)
for every shot (nose s.d. 0.5 % of the width while the room moves up to 13 %), and the running captions ride the
nose (0.125 below it): where the head moves on screen, the caption moves with it. Every shot_camera() move carries
the lock; the caption style carries `follow`; stacks are tracked to the nose too (RIDE_HEAD).

Light backdrops (white walls, cycloramas): the white tier becomes INK (#141414) wherever it sits on the backdrop
(upper stacks); orange stays the payoff; the running caption and lower stacks stay white on the clothes.
"""
from __future__ import annotations

import json
import sys

# ------------------------------------------------------------------ tokens (board: style_tokens.json)
FONT = "Montserrat"
WHITE = "#FEFEFE"
ORANGE = "#F15A07"
INK = "#141414"                       # replaces white on light backdrops (adaptation, not in the reference)
SHADOW = {"x": 0, "y": 4, "blur": 14, "color": "rgba(0,0,0,0.35)"}
LIGHT_BACKDROP = True                 # hormozi-dialed: white cyclorama
UPPER_SETUP = INK if LIGHT_BACKDROP else WHITE
BOOM = "library/sfx/real/bass_boom_lordhannes_hit.wav"   # CC0 (library/sfx/index.json)
NOSE_AT = (0.5, 0.44)                 # face lock: where the nose is held (reference: 0.50, 0.44)
CAPTION_DROP = 0.18                   # caption centre below the nose: just under the chin, on the chest. Reference
                                      # (mid shot, small face) 0.125; close-ups (face r ~0.2: hormozi-dialed) ~0.18
CAPTION_Y = NOSE_AT[1] + CAPTION_DROP
LOCK = {"at": list(NOSE_AT), "smoothing": 0.4}   # 0.4 s leaves the reference's residual head motion on screen
                                                 # (nose s.d. ~0.45 % of the width); the captions ride it.
                                                 # 0 = rigid (head frozen, captions then never move on screen)
RIDE_HEAD = True                      # stacks/graphics tracked to the nose too (same tracking as the captions)
FOLLOW_LOWPASS = 0.5                  # s of zero-phase low-pass on everything riding the head: the head's real
                                      # moves stay, the tracker's frame-to-frame jitter (reads as choppy) goes
# Stack sway (measured on the reel, 2026-12-12): a held stack never sits still - after its slide-in it keeps
# creeping ~1-2 px/frame @720 (about 2 % W / 1.2 % H over a 1.5 s hold), grows/shrinks ~2-3 %, and tilts
# ~0.5-1 deg, smoothly (no jitter). Idle sine starting at its fastest = the entrance's ease-out tail continuing.
SWAY = {"float_x": 0.018, "float_y": 0.010, "rotate": 0.8, "scale": 0.025, "period": 5.0}
_sway_n = [0]


def sway() -> dict:
    """Sway for one stack (shared by its setup + payoff, so the stack moves as one); direction alternates."""
    _sway_n[0] += 1
    return dict(SWAY, phase=3.14159 * (_sway_n[0] % 2) + 0.7 * _sway_n[0])

steps: list[dict] = []


def S(op: str, why: str, **args):
    if op == "add_camera_move":
        args["reason"] = why
    steps.append({"op": op, "args": args, "why": why})


def P(phrase: str, edge: str = "start", offset: float = 0.0, occurrence: int = 0) -> dict:
    return {"$phrase": phrase, "edge": edge, "offset": offset, "occurrence": occurrence}


def span(text: str, size: float, color: str, weight: int = 900, tracking: float = -0.03, shadow=None) -> dict:
    s = {"text": text, "font": FONT, "weight": weight, "size": size, "color": color, "tracking": tracking}
    if shadow:
        s["shadow"] = shadow
    return s


def motion(preset: str, duration: float, easing: str, blur: float = 20.0, distance: float = 0.12) -> dict:
    # the reel's 3-6 frame smears: heavy directional blur, sample-accumulated motion blur
    return {"preset": preset, "duration": duration, "easing": easing, "blur": blur, "distance": distance,
            "motion_blur": True}


_n = [0]


def text(id_: str, start, end, y: float, spans: list, why: str, layer: str, enter: dict, exit_: dict,
         fit: float | None = None, x: float = 0.5, sfx: list | None = None, idle: dict | None = None):
    props = {"spans": spans, "align": "center", "line_height": 1.0}
    if fit:
        props["fit_width"] = fit
    el = {"id": id_, "type": "text", "start": start, "end": end, "layer": layer, "x": x, "y": y,
          "props": props, "enter": enter, "exit": exit_, "reason": why}
    if RIDE_HEAD:  # position = nose on screen + this offset (with the lock on, the nose sits on NOSE_AT)
        el["track"] = {"target": "nose", "offset": [x - NOSE_AT[0], y - NOSE_AT[1]], "smoothing": 0.0,
                       "lowpass": FOLLOW_LOWPASS}
    if idle:
        el["idle"] = idle
    if sfx:
        el["sfx"] = sfx
    S("add_graphic", why, element=el)


def boom(gain_db: float = -14.0) -> list:
    return [{"on": "enter", "tag": "impact", "path": BOOM, "gain_db": gain_db}]


def stack(key: str, start, end, setup: str, payoff: str, why: str, payoff_color: str = ORANGE,
          y: float = NOSE_AT[1] - 0.085, fit: float = 0.86, side: str = "rise", hit: bool = True):
    """Upper stack BEHIND the head: small setup word overlapping the top of a huge payoff word.
    Long payoff (5+ letters): centre on the head top so the head cuts one or two middle letters.
    Short payoff (<= 3 letters): raise it so the head only cuts the bottom of the letters (else it vanishes)."""
    enter = {"rise": motion("rise", 0.2, "out_expo"), "left": motion("slide_right", 0.14, "out_expo"),
             "right": motion("slide_left", 0.14, "out_expo")}[side]
    out = motion("slide_right" if side != "right" else "slide_left", 0.16, "in_expo")
    sw = sway()
    text(f"{key}_pay", start, end, y, [span(payoff, 0.30, payoff_color)], why + " (payoff)", "behind_subject",
         enter, out, fit=fit, sfx=boom() if hit else None, idle=sw)
    # setup ~0.5x the payoff, overlapping its top by ~35 % of its own height; lands 2-3 frames after the payoff
    text(f"{key}_set", start, end, y - 0.085, [span(setup, 0.13, UPPER_SETUP)], why + " (setup)", "behind_subject",
         dict(enter, delay=0.08), out, idle=sw)


def lower(key: str, start, end, lines: list[tuple[str, str, float]], why: str, y: float = CAPTION_Y,
          side: str = "rise", hit: bool = False):
    """Lower stack IN FRONT of the chest (hides the running caption while it is up). lines = (text, colour, size)."""
    enter = {"rise": motion("rise", 0.2, "out_expo"), "left": motion("slide_right", 0.14, "out_expo"),
             "right": motion("slide_left", 0.14, "out_expo")}[side]
    out = motion("slide_left" if side == "right" else "slide_right", 0.16, "in_expo")
    yy = y
    sw = sway()
    for i, (t, c, size) in enumerate(lines):
        text(f"{key}_{i}", start, end, yy, [span(t, size, c, shadow=SHADOW)], why, "foreground",
             dict(enter, delay=0.04 * i), out, sfx=boom() if (hit and i == len(lines) - 1) else None, idle=sw)
        if i + 1 < len(lines):                     # next line overlaps slightly (negative leading)
            yy += (0.36 * size + 0.42 * lines[i + 1][2]) * 9 / 16
    S("hide_captions", f"the lower stack carries: {why}", start=start, end=end)


def K(t, scale: float, easing: str = "ease_out") -> dict:
    """Camera key. Under the face lock the zoom is about the locked nose (anchor ignored), so the head stays put."""
    return {"t": t, "scale": scale, "anchor": list(NOSE_AT), "easing": easing}


def shot_camera(start, end, keys: list, why: str):
    """One keyframed move per shot: punches HOLD until the next pull-out or cut (the reel never bounces back).
    Punch = +18-45 % over 0.4-0.8 s, ease_out, landing on the payoff word; pull-out x0.8 as its stack leaves.
    Every shot is face-locked (nose held on NOSE_AT); the engine adds the base zoom the lock needs and the key
    scales multiply it, so cover the WHOLE timeline with shot_camera moves (or finish with lock_face)."""
    S("add_camera_move", why + " - face-locked: nose held at %.2f, %.2f" % NOSE_AT, kind="keyframes", start=start,
      end=end, keys=keys, lock=LOCK)


def bw(start, end, why: str, ramp: float = 0.23):
    """Whole frame drains to black-and-white (subject included): grey full-frame shape, CSS 'saturation' blend."""
    S("add_graphic", why, element={
        "id": "bw", "type": "shape", "start": start, "end": end, "layer": "overlay", "x": 0.5, "y": 0.5,
        "width": 1.0, "height": 1.0, "props": {"kind": "rect"}, "style": {"fill": "#808080", "blend": "saturation"},
        "enter": {"preset": "fade", "duration": ramp, "easing": "linear", "motion_blur": False},
        "exit": {"preset": "none", "duration": 0.01}, "reason": why})


def slash(start, end, why: str, y0: float = NOSE_AT[1] - 0.165, y1: float = NOSE_AT[1] + 0.015):
    """Diagonal slash drawn upper-left -> lower-right (crossing out), ~8 frames. White; ink on light backdrops."""
    S("add_graphic", why, element={
        "id": "slash", "type": "line", "start": start, "end": end, "layer": "behind_subject", "x": 0.0, "y": y0,
        "props": {"points": [[0.0, 0.0], [1.0, (y1 - y0) * 16 / 9]]}, "style": {"color": UPPER_SETUP, "width": 32, "cap": "butt"},
        "enter": {"preset": "draw", "duration": 0.27, "easing": "out_cubic"},
        "exit": {"preset": "fade", "duration": 0.1}, "reason": why})


def house(start, end, why: str, cx: float = 0.5, top: float = NOSE_AT[1] - 0.215, w: float = 0.62, h: float = 0.36):
    """Stroked house (roof + walls) drawn on from the roof apex down both sides, behind the head.
    Only when the speaker talks about a home/property."""
    hw = w / 2
    r = h * 16 / 9 * 0.32                          # roof height in width units
    wall = h * 16 / 9 - r
    for side, sx in (("l", -1), ("r", 1)):
        S("add_graphic", why, element={
            "id": f"house_{side}", "type": "line", "start": start, "end": end, "layer": "behind_subject",
            "x": cx, "y": top, "props": {"points": [[0, 0], [sx * hw, r], [sx * hw, r + wall], [sx * hw * 0.55, r + wall]]},
            "style": {"color": ORANGE, "width": 38, "cap": "round"},
            "enter": {"preset": "draw", "duration": 0.6, "easing": "out_cubic"},
            "exit": {"preset": "fade", "duration": 0.15}, "reason": why})


# ------------------------------------------------------------------ base: captions + loudness
S("set_caption_style", "Bold running captions: one white Montserrat 800 word at a time at chest height, hard swap, "
  "riding the nose (they move with the head, never parked)",
  mode="word", max_words=1, font_family=FONT, font_weight=800, font_size=0.115, uppercase=False,
  primary_color=WHITE, highlight_color=WHITE, emphasis_color=WHITE, emphasis_scale=1.0, outline_width=0.0,
  shadow=0.006, position_y=CAPTION_Y, animation="none",
  follow={"target": "nose", "ref": list(NOSE_AT), "strength": 1.0, "axes": "xy", "smoothing": FOLLOW_LOWPASS})

# ------------------------------------------------------------------ BEATS (hormozi-dialed engine test, 0-11.5 s)
# 1. hook stack on frame 1 (upper only: the running captions keep going under it)
stack("hook", 0.0, P("tuned", "end", 0.55), "finally", "tuned",
      "hook: 'we have finally tuned this thing' - payoff 'tuned' orange behind the head from frame 1")
# 2. chest stack + punch-in + low hit on the claim
lower("crush", P("this crushes", offset=-0.04), P("crushes", "end", 0.45),
      [("this", WHITE, 0.10), ("crushes", ORANGE, 0.20)], "'this crushes' claim, orange payoff at the chest", hit=True)
# 3. spoken number as a double stack: upper from the left, lower from the right
stack("six", P("six months", offset=-0.04), P("later", "end", 0.3), "months", "six",
      "spoken duration 'six months later' - orange number behind the head", y=NOSE_AT[1] - 0.17, fit=0.72, side="left")
lower("later", P("six months", offset=-0.04), P("later", "end", 0.3), [("later", WHITE, 0.15)],
      "'later' in front at the chest, opposite side", y=CAPTION_Y + 0.02, side="right")
# 4. the negative line: B&W drain + slash + punch, held to the end
bw(P("isn't", offset=-0.05), P("anymore", "end", 0.2), "negative line 'isn't what they're doing anymore' -> B&W")
slash(P("isn't", offset=-0.05), P("anymore", "end", 0.2), "white slash crossing out 'the whole system' on 'isn't'")

# camera: shot 1 = hook (punch on 'tuned'), shot 2 = claim punch + pull-out, then the B&W punch on 'isn't'
shot_camera(0.0, 3.34, [K(0.0, 1.0), K(P("tuned", offset=-0.05), 1.0), K(P("tuned", offset=0.45), 1.18)],
            "SH1 hook: hold wide, punch in x1.18 as the payoff 'tuned' is said, hold")
shot_camera(3.34, 11.54, [K(3.34, 1.0), K(P("crushes", offset=-0.05), 1.0), K(P("crushes", offset=0.5), 1.3),
                          K(P("and oftentimes", offset=-0.1), 1.3), K(P("and oftentimes", offset=0.3), 1.04),
                          K(P("isn't", offset=-0.05), 1.04), K(P("isn't", offset=0.5), 1.26)],
            "SH2: punch x1.3 on the claim 'crushes', pull out as its stack leaves, punch x1.26 into the B&W on 'isn't'")

json.dump({"name": "Bold style - engine test (hormozi-dialed 0-11.5 s)", "steps": steps}, sys.stdout, indent=1)
