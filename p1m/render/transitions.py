"""Clip-to-clip transitions (integration plan P4), applied on the plate in the frame pipeline.

Each function maps (outgoing frame A, incoming frame B, progress w in [0, 1], frame size, step index, colour) to
the output frame. They are pure (deterministic per frame), so segment caching and re-renders stay exact. Kinds
match `schema.TRANSITION_KINDS` and the Editor app's choices: Whip pan -> whip_left/right, Smooth zoom -> zoom,
Light leak -> light_leak, Glitch -> glitch; Hard cut / Match cut are plain cuts (no transition)."""
from __future__ import annotations

import cv2
import numpy as np


def _hex_bgr(c: str | None, default=(255, 255, 255)) -> np.ndarray:
    if not c:
        return np.array(default, np.float32)
    c = c.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return np.array((b, g, r), np.float32)


def _smooth(w: float) -> float:            # in_out_cubic
    return 4 * w ** 3 if w < 0.5 else 1 - (-2 * w + 2) ** 3 / 2


def _mix(a: np.ndarray, b: np.ndarray, t: float) -> np.ndarray:
    t = float(np.clip(t, 0.0, 1.0))
    return cv2.addWeighted(a, 1.0 - t, b, t, 0.0)


def dissolve(a, b, w, **_):
    return _mix(a, b, _smooth(w))


def flash(a, b, w, color=None, **_):
    """Dip through a bright flash (white by default)."""
    col = np.empty_like(a)
    col[:] = _hex_bgr(color).astype(np.uint8)
    return _mix(a, col, w * 2) if w < 0.5 else _mix(col, b, w * 2 - 1)


def dip_black(a, b, w, **_):
    k = abs(1 - 2 * w)                       # 1 -> 0 -> 1
    src = a if w < 0.5 else b
    return cv2.convertScaleAbs(src, alpha=k)


def _shift(img: np.ndarray, dx: int) -> np.ndarray:
    m = np.float32([[1, 0, dx], [0, 1, 0]])
    return cv2.warpAffine(img, m, (img.shape[1], img.shape[0]), borderMode=cv2.BORDER_REFLECT)


def _whip(a, b, w, sign: int):
    """Fast pan: A leaves, B arrives, the same direction, heavy horizontal motion blur peaking at the cut."""
    h, wd = a.shape[:2]
    e = _smooth(w)
    speed = np.sin(np.pi * w)                # 0 -> 1 -> 0 (blur strongest mid-whip)
    k = max(1, int(speed * wd * 0.18))
    if w < 0.5:
        img = _shift(a, int(-sign * e * wd * 0.6))
    else:
        img = _shift(b, int(sign * (1 - e) * wd * 0.6))
    return cv2.blur(img, (k, 1)) if k > 1 else img


def whip_left(a, b, w, **_):
    return _whip(a, b, w, +1)


def whip_right(a, b, w, **_):
    return _whip(a, b, w, -1)


def _zoom_frame(img, s: float, blur: float):
    h, wd = img.shape[:2]
    m = cv2.getRotationMatrix2D((wd / 2, h / 2), 0, s)
    out = cv2.warpAffine(img, m, (wd, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    if blur > 0.5:
        out = cv2.GaussianBlur(out, (0, 0), blur)
    return out


def zoom(a, b, w, **_):
    """Smooth push-through: A pushes in (1 -> 1.6) and blurs, B arrives already pushed in (1.4 -> 1) and settles."""
    e = _smooth(w)
    blur = np.sin(np.pi * w) * a.shape[1] / 1080 * 10
    if w < 0.5:
        return _zoom_frame(a, 1 + 0.6 * e * 2 if e < 0.5 else 1.6, blur)
    return _zoom_frame(b, 1 + 0.4 * (1 - e) * 2 if e > 0.5 else 1.4, blur)


def glitch(a, b, w, step: int = 0, **_):
    """Short digital glitch: RGB split + horizontal slice offsets (seeded per frame), hard cut at the middle."""
    img = (a if w < 0.5 else b).copy()
    rng = np.random.default_rng(1000 + step)
    amp = np.sin(np.pi * w)
    h, wd = img.shape[:2]
    sh = int(amp * wd * 0.02)
    if sh:
        img[:, :, 2] = np.roll(img[:, :, 2], sh, axis=1)      # red right
        img[:, :, 0] = np.roll(img[:, :, 0], -sh, axis=1)     # blue left
    for _ in range(int(amp * 9)):
        y0 = int(rng.integers(0, h - 8))
        y1 = min(h, y0 + int(rng.integers(6, max(7, h // 14))))
        img[y0:y1] = np.roll(img[y0:y1], int(rng.integers(-1, 2) * amp * wd * 0.08), axis=1)
    return img


def light_leak(a, b, w, color=None, **_):
    """Dissolve under a warm light wash that sweeps left -> right and peaks at the cut (screen blend)."""
    base = _mix(a, b, _smooth(w)).astype(np.float32)
    h, wd = a.shape[:2]
    cx = (-0.2 + 1.4 * w) * wd
    xs = np.arange(wd, dtype=np.float32)
    prof = np.exp(-((xs - cx) / (wd * 0.35)) ** 2)            # soft vertical band moving across
    ys = np.arange(h, dtype=np.float32)
    vert = 0.6 + 0.4 * np.exp(-((ys - h * 0.35) / (h * 0.45)) ** 2)
    k = (np.sin(np.pi * w) ** 1.2) * 0.85
    light = (vert[:, None] * prof[None, :] * k)[:, :, None] * _hex_bgr(color, (40, 130, 255))[None, None, :]
    out = 255 - (255 - base) * (255 - light) / 255             # screen
    return np.clip(out, 0, 255).astype(np.uint8)


def _wipe(a, b, w, sign: int):
    """Soft wipe (Editor rework 'Soft Wipe'): B is revealed behind a feathered vertical edge that travels across
    the frame (sign +1 = edge moves right to left, B enters from the right); the edge is ~12 % of the width wide and
    both frames drift 3 % with the edge, so it reads as a push rather than a flat card wipe."""
    h, wd = a.shape[:2]
    e = _smooth(w)
    feather = wd * 0.12
    edge = (1 - e) * (wd + 2 * feather) - feather if sign > 0 else e * (wd + 2 * feather) - feather
    xs = np.arange(wd, dtype=np.float32)
    m = np.clip((xs - edge) / feather + 0.5, 0, 1) if sign > 0 else np.clip((edge - xs) / feather + 0.5, 0, 1)
    drift = int(sign * wd * 0.03)
    a2 = _shift(a, int(-e * drift))
    b2 = _shift(b, int((1 - e) * drift))
    out = a2.astype(np.float32) * (1 - m[None, :, None]) + b2.astype(np.float32) * m[None, :, None]
    return np.clip(out, 0, 255).astype(np.uint8)


def wipe_left(a, b, w, **_):
    return _wipe(a, b, w, +1)


def wipe_right(a, b, w, **_):
    return _wipe(a, b, w, -1)


# flicker: a fixed 8-beat exposure pattern (A, bright, A-dim, B, bright, B-dim, B, B) stretched over the duration,
# like a film-gate / light-bulb flicker; the image switches to B half way, so the cut lands inside the flicker.
_FLICKER = ((0, 1.0), (0, 1.9), (0, 0.45), (1, 1.0), (1, 1.7), (1, 0.5), (1, 1.25), (1, 1.0))


def flicker(a, b, w, color=None, **_):
    """Flicker cut (Editor rework 'Flicker Cut'): 2-4 frame bright/dark exposure flicker around the cut."""
    src, gain = _FLICKER[min(int(w * len(_FLICKER)), len(_FLICKER) - 1)]
    img = (a if src == 0 else b).astype(np.float32)
    if gain > 1.0:                                   # bright: lift toward the tint (white by default)
        tint = _hex_bgr(color)[None, None, :]
        img = img + (tint - img) * min(gain - 1.0, 0.95) * 0.75
    else:
        img = img * gain
    return np.clip(img, 0, 255).astype(np.uint8)


KINDS = {"dissolve": dissolve, "flash": flash, "dip_black": dip_black, "whip_left": whip_left,
         "whip_right": whip_right, "zoom": zoom, "glitch": glitch, "light_leak": light_leak,
         "wipe_left": wipe_left, "wipe_right": wipe_right, "flicker": flicker}


def apply(kind: str, a: np.ndarray, b: np.ndarray, w: float, step: int = 0, color: str | None = None) -> np.ndarray:
    return KINDS[kind](a, b, float(w), step=step, color=color)
