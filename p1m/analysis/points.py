"""Point tracking for motion-tracked graphics (property features, objects).

Pick a feature at one moment (normalised x, y at source time t); the tracker follows it forwards and backwards with
pyramidal Lucas-Kanade on a small cluster of corners around the point (median motion = robust to a few bad points)
and a forward-backward consistency check per step (lost = flagged, never guessed). Saved to
analysis/<source>.points.json as {id: {"t0", "fps", "samples": [[t, x, y, ok], ...]}} and referenced from
graphics as track target 'point:<id>'."""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np

from ..util import P1MError, read_json, require_tool, write_json


def _gray_frames(path: Path, t0: float, t1: float, width: int):
    probe = subprocess.run([require_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height,avg_frame_rate:stream_side_data=rotation", "-of", "default=nw=1",
                            str(path)], capture_output=True, text=True).stdout
    vals = dict(l.split("=", 1) for l in probe.splitlines() if "=" in l)
    w, h = int(vals["width"]), int(vals["height"])
    if abs(int(float(vals.get("rotation", 0) or 0))) in (90, 270):
        w, h = h, w
    num, den = vals.get("avg_frame_rate", "30/1").split("/")
    fps = float(num) / float(den or 1)
    H = int(round(width * h / w / 2)) * 2
    raw = subprocess.run([require_tool("ffmpeg"), "-v", "error", "-ss", f"{t0:.3f}", "-i", str(path), "-t",
                          f"{t1 - t0:.3f}", "-vf", f"scale={width}:{H}", "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True).stdout
    n = len(raw) // (width * H)
    return fps, [np.frombuffer(raw[i * width * H:(i + 1) * width * H], np.uint8).reshape(H, width) for i in range(n)]


def _step(a: np.ndarray, b: np.ndarray, pts: np.ndarray):
    lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None, **lk)
    back, st2, _ = cv2.calcOpticalFlowPyrLK(b, a, nxt, None, **lk)
    fb = np.linalg.norm(back - pts, axis=2).ravel()
    good = (st.ravel() == 1) & (st2.ravel() == 1) & (fb < 1.0)
    return nxt, good


def track_point(path: str | Path, t: float, x: float, y: float, t0: float, t1: float, width: int = 720,
                radius: float = 0.03) -> dict:
    """Track the feature at (x, y) [normalised, display orientation] seen at source time t, over [t0, t1]."""
    fps, frames = _gray_frames(Path(path), t0, t1, width)
    if not frames:
        raise P1MError("no frames decoded for point tracking")
    H, W = frames[0].shape
    k = int(min(len(frames) - 1, max(0, round((t - t0) * fps))))
    cx, cy, r = x * W, y * H, radius * W
    mask = np.zeros((H, W), np.uint8)
    cv2.circle(mask, (int(cx), int(cy)), int(r), 255, -1)
    corners = cv2.goodFeaturesToTrack(frames[k], 40, 0.01, 3, mask=mask)
    base = np.array([[[cx, cy]]], np.float32)
    cluster = np.concatenate([base, corners.astype(np.float32)]) if corners is not None else base
    samples: dict[int, tuple[float, float, bool]] = {k: (x, y, True)}
    for direction in (1, -1):
        pts, pos, ok = cluster.copy(), np.array([cx, cy]), True
        i = k
        while 0 <= i + direction < len(frames):
            j = i + direction
            nxt, good = _step(frames[i], frames[j], pts)
            if good.sum() < max(3, 0.3 * len(pts)):
                ok = False  # lost: keep last position, flag it
            else:
                d = np.median((nxt - pts).reshape(-1, 2)[good], axis=0)
                pos = pos + d
                pts = nxt[good].reshape(-1, 1, 2)
                if len(pts) < 8:  # replenish corners around the current position
                    m = np.zeros((H, W), np.uint8)
                    cv2.circle(m, (int(pos[0]), int(pos[1])), int(r), 255, -1)
                    c2 = cv2.goodFeaturesToTrack(frames[j], 40, 0.01, 3, mask=m)
                    if c2 is not None:
                        pts = np.concatenate([pts, c2.astype(np.float32)])
            samples[j] = (float(pos[0] / W), float(pos[1] / H), ok)
            i = j
    out = [[round(t0 + i / fps, 4), round(sx, 5), round(sy, 5), ok] for i, (sx, sy, ok) in sorted(samples.items())]
    return {"t": t, "x": x, "y": y, "t0": t0, "t1": t1, "fps": fps, "samples": out,
            "lost_frames": sum(1 for s in out if not s[3])}


def save_point(analysis_dir: Path, source: str, pid: str, track: dict) -> Path:
    p = analysis_dir / f"{source}.points.json"
    d = read_json(p) if p.exists() else {}
    d[pid] = track
    return write_json(p, d)


def point_at(points: dict, pid: str, src_t: float):
    tr = points.get(pid)
    if not tr:
        return None
    # lost (occluded) samples are skipped: the position glides between the confirmed ones around the gap
    s = [q for q in tr["samples"] if q[3]] or tr["samples"]
    if src_t <= s[0][0]:
        return s[0][1], s[0][2]
    if src_t >= s[-1][0]:
        return s[-1][1], s[-1][2]
    i = int(np.searchsorted([q[0] for q in s], src_t))
    a, b = s[i - 1], s[i]
    f = (src_t - a[0]) / max(1e-6, b[0] - a[0])
    return a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f
