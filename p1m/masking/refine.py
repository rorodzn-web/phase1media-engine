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
