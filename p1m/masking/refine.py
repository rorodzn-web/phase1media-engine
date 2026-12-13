"""Mask refinement applied at composite time (output resolution, after the camera warp):
guided-filter edge snap (hair-friendly), choke/expand, feather. Deterministic, CPU, ~5 ms per 1080x1920 frame."""
from __future__ import annotations

import cv2
import numpy as np


def guided_filter(guide: np.ndarray, p: np.ndarray, r: int, eps: float) -> np.ndarray:
    """He et al. guided filter (grey guide). guide, p: float32 HxW in 0..1."""
    k = (2 * r + 1, 2 * r + 1)
    mean_i = cv2.boxFilter(guide, -1, k)
    mean_p = cv2.boxFilter(p, -1, k)
    corr_ip = cv2.boxFilter(guide * p, -1, k)
    var_i = cv2.boxFilter(guide * guide, -1, k) - mean_i * mean_i
    a = (corr_ip - mean_i * mean_p) / (var_i + eps)
    b = mean_p - a * mean_i
    return cv2.boxFilter(a, -1, k) * guide + cv2.boxFilter(b, -1, k)


def refine(prob: np.ndarray, frame_bgr: np.ndarray | None, *, edge: float = 1.0, choke: float = 0.0,
           feather: float = 1.0) -> np.ndarray:
    """prob: float 0..1 at output resolution (already warped). Returns alpha float32 0..1.
    edge   : guided-filter strength (0 = off; radius scales with frame height)
    choke  : >0 shrinks, <0 grows the matte (in fractions of the soft band, -1..1)
    feather: gaussian softening in px at 1080-line scale"""
    h = prob.shape[0]
    a = prob.astype(np.float32)
    if edge > 0 and frame_bgr is not None:
        g = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
        # radius must exceed the mask's softness to snap it to image edges (measured: r=3 px fixes ~2 % of the
        # error of an upscaled SAM 2 mask, r=8-10 px ~25-30 %); 8 px at 1080 lines is the usual matting choice
        r = max(1, int(round(edge * 8 * h / 1080)))
        a = guided_filter(g, a, r, 1e-3)
    if choke:
        c = 0.5 + 0.25 * float(np.clip(choke, -1, 1))
        a = np.clip((a - (c - 0.35)) / 0.7, 0, 1)
    if feather > 0:
        s = feather * h / 1080
        a = cv2.GaussianBlur(a, (0, 0), s)
    return np.clip(a, 0, 1)


# ---- crisp mode (2026-12-12, owner: hair edges were "feathered and blurry") ------------------------------------
SHARPEN = 2.5   # logit gain: narrows SAM 2's unsure band around the hair (1 = as predicted)


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1 / 255, 254 / 255)
    return np.log(p / (1 - p)).astype(np.float32)


def _sigmoid(x: np.ndarray) -> np.ndarray:
    return (1 / (1 + np.exp(-np.clip(x, -30, 30)))).astype(np.float32)


def _ramp(h: int, w: int, edges: tuple[bool, bool, bool, bool]) -> np.ndarray:
    """Weight 1 inside a crop, easing to 0 over its outer 4 % (left, top, right, bottom); an edge that touches the
    frame border keeps weight 1 so the close-up isn't faded where nothing replaces it."""
    b = max(4, int(0.04 * min(h, w)))
    m = np.ones((h, w), np.float32)
    ramp = np.linspace(0, 1, b, dtype=np.float32)
    left, top, right, bottom = edges
    if left:
        m[:, :b] *= ramp[None, :]
    if right:
        m[:, -b:] *= ramp[::-1][None, :]
    if top:
        m[:b, :] *= ramp[:, None]
    if bottom:
        m[-b:, :] *= ramp[::-1][:, None]
    return m


def crisp_matte(seq, src_t: float, M: np.ndarray, dw: int, dh: int, frame_bgr: np.ndarray, *, temporal: float = 0.25,
                edge: float = 1.0, choke: float = 0.0, feather: float = 0.0) -> np.ndarray:
    """Alpha at output size from a MaskSequence (+ its head close-up), M = decoded px -> output px.
    The probabilities are warped in logit space (keeps the edge narrow when enlarged), steepened (SHARPEN), the head
    close-up replaces the main mask inside its crop, then a small, edge-preserving guided filter snaps the matte to
    the picture. No blur unless `feather` > 0."""
    h, w = frame_bgr.shape[:2]
    p = seq.at(src_t, temporal)
    mh, mw = p.shape
    Mb = M.copy()
    Mb[:, :2] = Mb[:, :2] @ np.diag([dw / mw, dh / mh])
    lg = cv2.warpAffine(_logit(p), Mb, (w, h), flags=cv2.INTER_LINEAR, borderValue=-8.0)
    a = _sigmoid(lg * SHARPEN)
    hs = getattr(seq, "head", None)
    i = seq.index(src_t)
    head = hs.at(i) if hs is not None else None
    if head is not None:
        hp, (x0, y0, x1, y1) = head
        if temporal > 0:                     # same de-flicker as the main mask, within one crop (same box)
            nb = [hs.at(j) for j in (i - 1, i + 1)]
            nb = [q[0] for q in nb if q is not None and q[1] == head[1] and q[0].shape == hp.shape]
            if nb:
                wgt = temporal / 2
                hp = hp * (1 - wgt * len(nb)) + sum(nb) * wgt
        ch, cw = hp.shape
        sx, sy = (x1 - x0) * dw / cw, (y1 - y0) * dh / ch      # close-up px -> decoded px
        Mh = M.copy()
        Mh[:, 2] = M[:, :2] @ np.array([x0 * dw, y0 * dh]) + M[:, 2]
        Mh[:, :2] = M[:, :2] @ np.diag([sx, sy])
        lgh = cv2.warpAffine(_logit(hp), Mh, (w, h), flags=cv2.INTER_LINEAR, borderValue=-8.0)
        wt = cv2.warpAffine(_ramp(ch, cw, (x0 > 0.001, y0 > 0.001, x1 < 0.999, y1 < 0.999)), Mh, (w, h),
                            flags=cv2.INTER_LINEAR, borderValue=0.0)
        a = a * (1 - wt) + _sigmoid(lgh * SHARPEN) * wt
    if edge > 0:
        g = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
        a = guided_filter(g, a, max(1, int(round(edge * 5 * h / 1080))), 1e-4)
    if choke:
        c = 0.5 + 0.25 * float(np.clip(choke, -1, 1))
        a = np.clip((a - (c - 0.35)) / 0.7, 0, 1)
    if feather > 0:
        a = cv2.GaussianBlur(a, (0, 0), feather * h / 1080)
    return np.clip(a, 0, 1)
