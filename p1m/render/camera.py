"""Virtual camera: easing curves, camera-move evaluation and the source->output affine transform.

The transform is computed analytically per frame (sub-pixel, no integer crop jitter) and applied with
OpenCV. The same maths is mirrored in remotion/src/camera.ts so Studio previews match final renders."""
from __future__ import annotations

import math

import numpy as np

from ..timeline.schema import CameraMove, Timeline


def ease(kind: str, x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    if kind == "linear":
        return x
    if kind == "ease_in":
        return x ** 3
    if kind == "ease_out":
        return 1 - (1 - x) ** 3
    if kind == "ease_in_out":
        return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2
    if kind == "ease_out_back":
        c1 = 1.70158 * 0.6
        c3 = c1 + 1
        return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2
    if kind == "spring":
        # under-damped spring, settles at 1 for x=1 (normalised so the curve ends exactly at 1)
        zeta, omega = 0.55, 12.0
        wd = omega * math.sqrt(1 - zeta ** 2)

        def s(t: float) -> float:
            return 1 - math.exp(-zeta * omega * t) * (math.cos(wd * t) + zeta * omega / wd * math.sin(wd * t))
        return s(x) / s(1.0)
    if kind == "hold":
        return 0.0 if x < 1.0 else 1.0
    raise ValueError(f"unknown easing {kind}")


def move_state(m: CameraMove, t: float) -> tuple[float, tuple[float, float]]:
    """Scale and screen anchor of a move at timeline time t (assumes start <= t < end)."""
    if m.kind == "keyframes" and m.keys:
        keys = sorted(m.keys, key=lambda k: k.t)
        if t <= keys[0].t:
            return keys[0].scale, keys[0].anchor
        for a, b in zip(keys, keys[1:]):
            if a.t <= t <= b.t:
                p = ease(b.easing, (t - a.t) / max(b.t - a.t, 1e-9))
                return (a.scale + (b.scale - a.scale) * p,
                        (a.anchor[0] + (b.anchor[0] - a.anchor[0]) * p, a.anchor[1] + (b.anchor[1] - a.anchor[1]) * p))
        return keys[-1].scale, keys[-1].anchor
    ramp = m.ramp_seconds()
    p = 1.0 if ramp <= 0 else ease(m.easing, (t - m.start) / ramp)
    return m.from_scale + (m.to_scale - m.from_scale) * p, m.anchor


def move_at(tl: Timeline, t: float) -> CameraMove | None:
    for m in tl.camera:
        if m.start <= t < m.end:
            return m
    return None


def camera_at(tl: Timeline, t: float) -> tuple[float, tuple[float, float]]:
    for m in tl.camera:
        if m.start <= t < m.end:
            return move_state(m, t)
    return 1.0, (0.5, 0.5)


def affine_for(src_w: int, src_h: int, out_w: int, out_h: int, focus: tuple[float, float],
               zoom: float, anchor: tuple[float, float], mode: str = "cover",
               lock: tuple[tuple[float, float], tuple[float, float]] | None = None, roll: float = 0.0) -> np.ndarray:
    """2x3 matrix mapping source pixel coords -> output pixel coords.

    1. Base fit: 'cover' scales the source to fill the output (crop), centred on `focus` (normalised
       source point) and clamped so no borders appear. 'contain' letterboxes.
    2. Zoom about `anchor` (normalised OUTPUT point): the source pixel under the anchor stays put.
    3. Result is clamped again so zoomed frames never reveal borders (cover mode).

    Face lock: `lock` = (source point, output point), both normalised: the source point (the tracked nose) is
    placed exactly on the output point at this zoom (focus/anchor are ignored), then clamped like any frame.
    `roll` (degrees, lock only) rotates the picture about the locked point; the clamp then keeps the rotated
    output rectangle inside the source."""
    if mode == "cover":
        b = max(out_w / src_w, out_h / src_h)
    else:
        b = min(out_w / src_w, out_h / src_h)
    cx, cy = out_w / 2.0, out_h / 2.0
    if lock is not None:
        (sx, sy), (lx, ly) = lock
        k = b * zoom
        ax, ay = lx * out_w, ly * out_h
        th = math.radians(roll)
        c, s = math.cos(th), math.sin(th)
        # source point that lands on the output centre (rotation about the locked point)
        dx, dy = (cx - ax) / k, (cy - ay) / k
        P = (sx * src_w, sy * src_h)
        px, py = P[0] + c * dx + s * dy, P[1] - s * dx + c * dy
        if mode == "cover" or zoom >= 1.0:
            rw = (out_w * abs(c) + out_h * abs(s)) / (2 * k)
            rh = (out_w * abs(s) + out_h * abs(c)) / (2 * k)
            if rw * 2 <= src_w:
                px = _clamp(px, rw, src_w - rw)
            if rh * 2 <= src_h:
                py = _clamp(py, rh, src_h - rh)
        # output = k * R(-roll) * (src - p) + centre
        return np.array([[k * c, -k * s, cx - k * (c * px - s * py)],
                         [k * s, k * c, cy - k * (s * px + c * py)]], dtype=np.float64)
    # source point at output centre at zoom 1
    p0x, p0y = focus[0] * src_w, focus[1] * src_h
    if mode == "cover":
        p0x = _clamp(p0x, out_w / (2 * b), src_w - out_w / (2 * b))
        p0y = _clamp(p0y, out_h / (2 * b), src_h - out_h / (2 * b))
    else:
        p0x, p0y = src_w / 2.0, src_h / 2.0
    ax, ay = anchor[0] * out_w, anchor[1] * out_h
    # source point under the anchor at zoom 1
    sax, say = p0x + (ax - cx) / b, p0y + (ay - cy) / b
    k = b * zoom
    px, py = sax + (cx - ax) / k, say + (cy - ay) / k
    if mode == "cover" or zoom >= 1.0:
        half_w, half_h = out_w / (2 * k), out_h / (2 * k)
        if half_w * 2 <= src_w:
            px = _clamp(px, half_w, src_w - half_w)
        if half_h * 2 <= src_h:
            py = _clamp(py, half_h, src_h - half_h)
    return np.array([[k, 0.0, cx - k * px], [0.0, k, cy - k * py]], dtype=np.float64)


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if hi < lo else min(max(v, lo), hi)


def max_zoom_in_range(tl: Timeline, t0: float, t1: float, fps: float) -> float:
    z = 1.0
    for m in tl.camera:
        if m.end > t0 and m.start < t1:
            n = max(2, int((min(m.end, t1) - max(m.start, t0)) * fps) + 1)
            for t in np.linspace(max(m.start, t0), min(m.end, t1) - 1e-6, n):
                z = max(z, move_state(m, float(t))[0])
    return z


def lock_zoom_needed(src_w: int, src_h: int, out_w: int, out_h: int, points, at: tuple[float, float],
                     rolls=None, mode: str = "cover") -> float:
    """Smallest zoom at which every locked frame (normalised source points `points`, held at output point `at`,
    optional per-frame roll in degrees) stays clear of the frame edges (no clamping). Exact: each output corner
    maps to src = P + R(roll)^-1 (corner - at) / k, which is linear in 1/k."""
    if mode != "cover" or not len(points):
        return 1.0
    b = max(out_w / src_w, out_h / src_h)
    ax, ay = at[0] * out_w, at[1] * out_h
    corners = [(x - ax, y - ay) for x in (0.0, out_w) for y in (0.0, out_h)]
    k_req = b
    for i, (sx, sy) in enumerate(points):
        th = math.radians(rolls[i]) if rolls is not None else 0.0
        c, s = math.cos(th), math.sin(th)
        P = (sx * src_w, sy * src_h)
        for dx, dy in corners:
            for u, p0, size in ((c * dx + s * dy, P[0], src_w), (-s * dx + c * dy, P[1], src_h)):
                if u < 0:
                    k_req = max(k_req, -u / max(p0, 1e-6))
                elif u > 0:
                    k_req = max(k_req, u / max(size - p0, 1e-6))
    return k_req / b
