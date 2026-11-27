"""Kinetic toolkit: 3D camera scenes, kinetic word moves and knock-aways for motion-graphics promos (P4+, owner
2026-11-27: "more dynamic motion and camera angles ... words sideways that get knocked away by other words ... so this
can also be used for future projects").

Pure data: builds timeline `Element` dicts (`add_graphic`) for the Remotion compositor. Nothing here touches files.

    from p1m.graphics.kinetic import Scene
    sc = Scene("s1", start=0.0, end=2.35, reason="hook")
    sc.camera(push=(1.0, 1.12), orbit=(-14, 8), dutch=(-3, 2))      # 3D camera over the whole scene
    sc.enter_camera("flip"); sc.exit_camera("whip_left")             # scene transitions (motion-blurred)
    a = sc.word("WHAT IF", at=0.0, x=0.16, y=0.55, size=0.07, rotation=-90, move="side_rise")   # sideways word
    b = sc.word("you could give", at=0.59, y=0.42, size=0.08, move="slam")
    sc.hit("child", at=1.18, from_="right", knocks=b, y=0.42, size=0.16, grad=TEAL)            # b gets knocked away
    element = sc.build()                    # one group (the camera rig) with every word as a child
    sc.cues                                 # [(t, "impact"|"whoosh"|"pop"|"riser")]: hook up SFX in the plan

Coordinates are frame fractions (x of width, y of height); text `size` is a fraction of frame WIDTH. Times passed to
the API are timeline seconds; `build()` converts children to group-relative time.
Motion blur: every keyframed move runs inside an enter/exit window with `motion_blur: true`, so the compositor's
CameraMotionBlur samples the real sub-frame motion (render at 60 fps for smooth results).
"""
from __future__ import annotations

import copy
import math

# entrance durations (s): fast by default - the owner found 0.22-0.3 s moves "too slow"
FAST = 0.16
MED = 0.22
KNOCK_DUR = 0.34
PROPS = ("x", "y", "scale", "rotation", "rotate_x", "rotate_y", "opacity")
DEFAULT_FONT = "Inter"


def _kf(t, ease="out_expo", **v):
    return {"t": round(max(0.0, t), 4), "easing": ease, **{k: round(float(x), 4) for k, x in v.items()}}


def _value_at(kfs: list[dict], prop: str, t: float, default: float) -> float:
    """Linear estimate of a keyframed property at t (used to continue moves without jumps)."""
    ks = sorted((k for k in kfs if prop in k), key=lambda k: k["t"])
    if not ks:
        return default
    if t <= ks[0]["t"]:
        return ks[0][prop]
    for a, b in zip(ks, ks[1:]):
        if a["t"] <= t <= b["t"]:
            f = (t - a["t"]) / max(1e-6, b["t"] - a["t"])
            return a[prop] + (b[prop] - a[prop]) * f
    return ks[-1][prop]


class Word:
    """Handle to a text element inside a Scene (absolute times until the scene is built)."""

    def __init__(self, scene: "Scene", el: dict, state: dict):
        self.scene, self.el, self.state = scene, el, state

    @property
    def start(self) -> float:
        return self.el["start"]

    def key(self, at: float, ease: str = "in_out_cubic", **v) -> "Word":
        """Add a keyframe at timeline time `at` (holds the current value of other props)."""
        self.el["keyframes"].append(_kf(at - self.start, ease, **v))
        return self

    def hold(self, at: float, *props: str) -> "Word":
        """Pin the current value of `props` at `at`, so a later move starts from where the word is."""
        rel = at - self.start
        vals = {p: _value_at(self.el["keyframes"], p, rel, self.state[p]) for p in (props or PROPS)}
        self.el["keyframes"].append(_kf(rel, "linear", **vals))
        return self

    def knock(self, at: float, direction: str = "right", spin: float | None = None, lift: float = -0.06,
              dur: float = KNOCK_DUR) -> "Word":
        """Fly off frame from `at` (hit by another word): fast slide + spin + slight arc, motion-blurred, then gone."""
        d = {"right": (1, 0), "left": (-1, 0), "up": (0, -1), "down": (0, 1)}[direction]
        rel = at - self.start
        x0 = _value_at(self.el["keyframes"], "x", rel, self.state["x"])
        y0 = _value_at(self.el["keyframes"], "y", rel, self.state["y"])
        r0 = _value_at(self.el["keyframes"], "rotation", rel, self.state["rotation"])
        spin = spin if spin is not None else (70 if d[0] >= 0 else -70) if d[0] else 35
        self.hold(at, "x", "y", "rotation", "scale", "opacity")
        self.el["keyframes"] += [      # impulse: fastest at contact, then it keeps flying (out_quad, not in_quad)
            _kf(rel + dur * 0.55, "out_quad", x=x0 + d[0] * 0.55, y=y0 + d[1] * 0.55 + lift, rotation=r0 + spin * 0.6),
            _kf(rel + dur, "linear", x=x0 + d[0] * 1.25, y=y0 + d[1] * 1.25 + lift * 1.6, rotation=r0 + spin,
                opacity=0.0)]
        self.el["end"] = round(at + dur + 0.02, 3)
        self.el["exit"] = {"preset": "none", "duration": round(dur, 3), "motion_blur": True}
        self.scene.cue(at, "impact")
        return self

    def push(self, at: float, dy: float = -0.12, dx: float = 0.0, scale: float | None = None,
             dur: float = 0.2) -> "Word":
        """Kinetic stack: shove the word (e.g. up a line) when a new word arrives below it."""
        rel = at - self.start
        x0 = _value_at(self.el["keyframes"], "x", rel, self.state["x"])
        y0 = _value_at(self.el["keyframes"], "y", rel, self.state["y"])
        self.hold(at, "x", "y", "scale")
        v = {"x": x0 + dx, "y": y0 + dy}
        if scale is not None:
            v["scale"] = scale
        self.el["keyframes"].append(_kf(rel + dur, "out_back", **v))
        return self

    def out(self, at: float, move: str = "drop", dur: float = FAST) -> "Word":
        """Leave on its own (not knocked): drop / rise / shrink / blur, motion-blurred."""
        rel = at - self.start
        self.hold(at, "x", "y", "scale", "opacity")
        y0 = _value_at(self.el["keyframes"], "y", rel, self.state["y"])
        if move == "drop":
            self.el["keyframes"].append(_kf(rel + dur, "in_expo", y=y0 + 0.6, opacity=0.0))
        elif move == "rise":
            self.el["keyframes"].append(_kf(rel + dur, "in_expo", y=y0 - 0.6, opacity=0.0))
        elif move == "shrink":
            self.el["keyframes"].append(_kf(rel + dur, "in_back", scale=0.0, opacity=0.0))
        else:
            self.el["keyframes"].append(_kf(rel + dur, "in_cubic", scale=1.15, opacity=0.0))
        self.el["end"] = round(at + dur + 0.02, 3)
        self.el["exit"] = {"preset": "none", "duration": round(dur, 3), "motion_blur": True}
        return self


class Scene:
    """A camera rig (3D group) holding a scene's elements. Build with `build()`; read SFX moments from `cues`."""

    def __init__(self, sid: str, start: float, end: float, *, perspective: float = 1100, z: int = 10,
                 reason: str = "kinetic scene", font: str = DEFAULT_FONT):
        self.id, self.start, self.end = sid, round(start, 4), round(end, 4)
        self.perspective, self.z, self.reason, self.font = perspective, z, reason, font
        self.children: list[dict] = []
        self.cam: list[dict] = []
        self.enter_motion: dict | None = None
        self.exit_motion: dict | None = None
        self.cues: list[tuple[float, str]] = []
        self._n = 0

    # ------------------------------------------------------------------ bookkeeping
    @property
    def dur(self) -> float:
        return self.end - self.start

    def nid(self, p: str = "w") -> str:
        self._n += 1
        return f"{self.id}_{p}{self._n:02d}"

    def cue(self, t: float, kind: str) -> None:
        self.cues.append((round(t, 3), kind))

    def add(self, el: dict) -> dict:
        """Any element with ABSOLUTE start/end (counters, rings, cards, shapes); converted on build()."""
        self.children.append(el)
        return el

    # ------------------------------------------------------------------ camera
    def camera(self, *, push: tuple | None = None, orbit: tuple | None = None, tilt: tuple | None = None,
               dutch: tuple | None = None, drift: tuple | None = None, ease: str = "in_out_sine") -> "Scene":
        """Continuous camera move over the scene. Each is (from, to): push = scale, orbit = rotate_y (deg),
        tilt = rotate_x (deg), dutch = roll (deg), drift = (x0, x1) frame fractions."""
        d = self.dur
        for prop, rng in (("scale", push), ("rotate_y", orbit), ("rotate_x", tilt), ("rotation", dutch),
                          ("x", drift)):
            if rng is None:
                continue
            a = rng[0] if prop != "x" else 0.5 + rng[0]
            b = rng[1] if prop != "x" else 0.5 + rng[1]
            self.cam += [_kf(0, "linear", **{prop: a}), _kf(d, ease, **{prop: b})]
        return self

    def shake(self, at: float, amp: float = 1.4, dur: float = 0.24, bump: float = 0.035) -> "Scene":
        """Impact: a quick roll wobble + scale bump on the camera at `at`."""
        rel = at - self.start
        r = _value_at(self.cam, "rotation", rel, 0.0)
        s = _value_at(self.cam, "scale", rel, 1.0)
        seq = [(0.0, 0.0, 0.0), (0.04, amp, bump), (0.09, -amp * 0.7, bump * 0.6), (0.15, amp * 0.35, bump * 0.25),
               (dur, 0.0, 0.0)]
        for dt, dr, ds in seq:
            self.cam.append(_kf(rel + dt, "out_quad", rotation=r + dr, scale=s * (1 + ds)))
        return self

    def enter_camera(self, kind: str = "whip_left", dur: float = 0.2) -> "Scene":
        """Scene transition IN: whip_left/right (fast lateral pan), flip (swings in on Y), zoom (punch through),
        tilt_down (drops in from above on X), cut."""
        self._transition(kind, dur, entering=True)
        return self

    def exit_camera(self, kind: str = "whip_left", dur: float = 0.18) -> "Scene":
        self._transition(kind, dur, entering=False)
        return self

    def _transition(self, kind: str, dur: float, entering: bool) -> None:
        if kind == "cut":
            return
        t0, t1 = (0.0, dur) if entering else (self.dur - dur, self.dur)
        moves = {"whip_left": ("x", 1.35, -0.35), "whip_right": ("x", -0.35, 1.35), "flip": ("rotate_y", 78, -78),
                 "zoom": ("scale", 0.35, 3.2), "tilt_down": ("rotate_x", -70, 70)}
        prop, a_in, a_out = moves[kind]
        rest = {"x": 0.5, "rotate_y": _value_at(self.cam, "rotate_y", t1 if entering else t0, 0.0),
                "scale": _value_at(self.cam, "scale", t1 if entering else t0, 1.0),
                "rotate_x": _value_at(self.cam, "rotate_x", t1 if entering else t0, 0.0)}[prop]
        # the transition owns its window on that property (a push's t=0 key would fight a zoom-in)
        self.cam = [k for k in self.cam if not (prop in k and t0 - 1e-6 <= k["t"] <= t1 + 1e-6)]
        if entering:
            self.cam += [_kf(t0, "linear", **{prop: a_in}), _kf(t1, "out_expo", **{prop: rest})]
            self.enter_motion = {"preset": "none", "duration": round(dur, 3), "motion_blur": True}
            self.cue(self.start, "whoosh")
        else:
            self.cam += [_kf(t0, "linear", **{prop: rest}), _kf(t1, "in_expo", **{prop: a_out})]
            self.exit_motion = {"preset": "none", "duration": round(dur, 3), "motion_blur": True}

    # ------------------------------------------------------------------ words
    def word(self, text: str | list[dict], at: float, *, x: float = 0.5, y: float = 0.5, size: float = 0.08,
             color: str = "#111318", grad: dict | None = None, weight: int = 900, end: float | None = None,
             rotation: float = 0.0, move: str = "slam", dur: float | None = None, tracking: float = -0.035,
             align: str = "center", fit: float | None = None, glow: dict | None = None, z: int = 2,
             font: str | None = None, style: dict | None = None, case: str | None = None) -> Word:
        """A word (or list of spans) that enters with a kinetic `move`:
        slam (big -> 100 %), pop, flip (rotate_x), spin, side_rise (sideways words rising along an edge),
        from_left/right/top/bottom (fast slide with overshoot), none."""
        spans = text if isinstance(text, list) else [self.span(text, size, color=color, grad=grad, weight=weight,
                                                               tracking=tracking, glow=glow, font=font, case=case)]
        el = {"id": self.nid("w"), "type": "text", "start": round(at, 4), "end": round(end or self.end, 4),
              "layer": "foreground", "z": z, "x": x, "y": y, "rotation": rotation, "reason": f"kinetic word {spans[0]['text']!r}",
              "props": {"spans": spans, "align": align, "line_height": 1.25, **({"fit_width": fit} if fit else {})},
              "keyframes": [], "enter": None, "exit": {"preset": "none", "duration": 0}}
        if style:
            el["style"] = style
        state = {"x": x, "y": y, "scale": 1.0, "rotation": rotation, "rotate_x": 0.0, "rotate_y": 0.0, "opacity": 1.0}
        w = Word(self, el, state)
        d = dur or {"slam": FAST, "pop": MED, "flip": 0.28, "spin": 0.32, "side_rise": MED}.get(move, FAST + 0.04)
        self._entrance(w, move, d)
        self.children.append(el)
        return w

    def hit(self, text, at: float, *, from_: str = "right", knocks: Word | list[Word] | None = None,
            shake: bool = True, contact: float = 0.45, **kw) -> Word:
        """A word that flies in from `from_` and LANDS at `at`, knocking `knocks` away in its travel direction.
        The victims start flying at CONTACT - `contact` of the way through the hitter's travel (out_expo covers most
        of the distance early), so the two words never sit on top of each other."""
        d = kw.pop("dur", FAST + 0.02)
        w = self.word(text, at - d, move=f"from_{from_}", dur=d, **kw)
        direction = {"right": "left", "left": "right", "top": "down", "bottom": "up"}[from_]
        t_hit = round(at - d * (1 - contact), 4)
        for v in ([knocks] if isinstance(knocks, Word) else knocks or []):
            v.knock(t_hit, direction)
        if shake:
            self.shake(at)
        return w

    def span(self, text: str, size: float, *, color: str = "#111318", grad: dict | None = None, weight: int = 900,
             tracking: float = -0.035, glow: dict | None = None, font: str | None = None, case: str | None = None,
             **kw) -> dict:
        sp = {"text": text, "font": font or self.font, "weight": weight, "size": size, "tracking": tracking}
        if grad:
            sp["gradient"] = grad
        else:
            sp["color"] = color
        if glow:
            sp["glow"] = glow
        if case:
            sp["case"] = case
        sp.update(kw)
        return sp

    def _entrance(self, w: Word, move: str, d: float) -> None:
        s = w.state
        k = w.el["keyframes"]
        if move == "none":
            return
        if move == "slam":
            k += [_kf(0, "linear", scale=2.6, opacity=0.0, rotation=s["rotation"] + 6),
                  _kf(d * 0.35, "out_quad", opacity=1.0),
                  _kf(d, "out_expo", scale=0.94, rotation=s["rotation"]), _kf(d + 0.1, "out_back", scale=1.0)]
            self.cue(w.start + d, "impact")
        elif move == "pop":
            k += [_kf(0, "linear", scale=0.0, opacity=0.0), _kf(d * 0.6, "out_quad", scale=1.12, opacity=1.0),
                  _kf(d, "out_back", scale=1.0)]
            self.cue(w.start, "pop")
        elif move == "flip":
            k += [_kf(0, "linear", rotate_x=95, opacity=0.0), _kf(d * 0.3, "out_quad", opacity=1.0),
                  _kf(d, "out_back", rotate_x=0)]
            self.cue(w.start, "pop")
        elif move == "spin":
            k += [_kf(0, "linear", rotation=s["rotation"] + 200, scale=0.15, opacity=0.0),
                  _kf(d * 0.3, "out_quad", opacity=1.0), _kf(d, "out_expo", rotation=s["rotation"], scale=1.0)]
            self.cue(w.start, "whoosh")
        elif move == "side_rise":       # sideways word shooting up (or down) along an edge
            k += [_kf(0, "linear", y=s["y"] + 0.75, opacity=0.0), _kf(d * 0.25, "out_quad", opacity=1.0),
                  _kf(d, "out_expo", y=s["y"] - 0.015), _kf(d + 0.12, "out_back", y=s["y"])]
            self.cue(w.start, "whoosh")
        elif move.startswith("from_"):
            side = move[5:]
            dx, dy = {"left": (-0.85, 0), "right": (0.85, 0), "top": (0, -0.85), "bottom": (0, 0.85)}[side]
            k += [_kf(0, "linear", x=s["x"] + dx, y=s["y"] + dy, opacity=1.0),
                  _kf(d, "out_expo", x=s["x"] - dx * 0.025, y=s["y"] - dy * 0.025),
                  _kf(d + 0.12, "out_back", x=s["x"], y=s["y"])]
            self.cue(w.start, "whoosh")
        else:
            raise ValueError(f"unknown move {move!r}")
        w.el["enter"] = {"preset": "none", "duration": round(d + 0.12, 3), "motion_blur": True}

    # ------------------------------------------------------------------ build
    def build(self, sfx: dict | None = None, min_gap: float = 0.07) -> dict:
        """-> the camera-rig group. `sfx` maps cue kinds to sounds, e.g.
        {"impact": {"path": ".../impact.wav", "gain_db": -16}, "whoosh": {"path": ..., "offset": -0.10}}:
        each cue becomes an SfxCue on the group (same-kind cues closer than `min_gap` merge)."""
        kids = []
        for el in self.children:
            c = copy.deepcopy(el)
            c["start"] = round(max(0.0, c["start"] - self.start), 4)
            c["end"] = round(min(self.dur, c["end"] - self.start), 4)
            if c["end"] <= c["start"]:
                continue
            for k in ("layer",):
                c.pop(k, None)
            kids.append(c)
        grp = {"id": self.id, "type": "group", "start": self.start, "end": self.end, "layer": "foreground",
               "z": self.z, "x": 0.5, "y": 0.5, "width": 1.0, "height": 1.0, "perspective": self.perspective,
               "reason": self.reason, "keyframes": sorted(self.cam, key=lambda k: k["t"]), "children": kids,
               "enter": self.enter_motion or {"preset": "none", "duration": 0},
               "exit": self.exit_motion or {"preset": "none", "duration": 0}}
        if sfx:
            cues, last = [], {}
            for t, kind in sorted(self.cues):
                spec = sfx.get(kind)
                if not spec or t - last.get(kind, -9) < min_gap or not (self.start - 1e-6 <= t < self.end):
                    continue
                last[kind] = t
                cues.append({"on": f"{t - self.start:.3f}", **spec})
            grp["sfx"] = cues
        return grp


def beat_times(bpm: float, n: int, offset: float = 0.0) -> list[float]:
    """Beat grid helper: n beats from `offset` at `bpm`."""
    p = 60.0 / bpm
    return [round(offset + k * p, 4) for k in range(n)]


def arc(x0: float, y0: float, x1: float, y1: float, h: float, n: int = 6) -> list[tuple[float, float]]:
    """Points on a parabolic arc (for thrown / bounced paths)."""
    return [(x0 + (x1 - x0) * i / n, y0 + (y1 - y0) * i / n - h * math.sin(math.pi * i / n)) for i in range(n + 1)]
