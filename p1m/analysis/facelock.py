"""Face lock: a per-frame, jitter-free path of the presenter's nose (the "stabilizer" target).

Like a tracking stabilizer (point-lock), but on the face: the camera can hold the nose at one screen point for the
whole shot, so the head stays centred and the room moves around it (the Bold reference reel), and captions can ride
the same path.

Two signals are fused per source frame:
- Keypoint R-CNN (the same detector as tracking.py) on every Nth frame gives the absolute nose position (and the
  eye line for head roll). Accurate on average, but it jitters by a few pixels between frames.
- Pyramidal Lucas-Kanade optical flow on corners around the face, every frame, gives the frame-to-frame motion:
  smooth and sub-pixel, but it drifts over time.
The path is flow + a slowly varying correction (detector - flow, median-filtered and smoothed over ~1 s), so it has
the flow's smoothness and the detector's long-term accuracy. Flow breaks (cut, occlusion, lost features) start a
new segment, each corrected on its own detector anchors.

Saved to analysis/<source>.facelock.json:
  {"fps", "t0", "t1", "width", "samples": [[t, nose_x, nose_y, roll_deg, ok], ...]} (normalised, display frame)
`ok` = False where no face was found near that frame (the position is carried from the nearest good frame)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import cv2
import numpy as np

from ..util import P1MError, read_json, require_tool, write_json

VERSION = 1


def _probe(path: Path) -> tuple[int, int, float]:
    out = subprocess.run([require_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,avg_frame_rate:stream_side_data=rotation", "-of", "default=nw=1",
                          str(path)], capture_output=True, text=True).stdout
    vals = dict(l.split("=", 1) for l in out.splitlines() if "=" in l)
    w, h = int(vals["width"]), int(vals["height"])
    if abs(int(float(vals.get("rotation", 0) or 0))) in (90, 270):
        w, h = h, w
    num, den = (vals.get("avg_frame_rate") or "30/1").split("/")
    return w, h, float(num) / float(den or 1)


def _rgb_stream(path: Path, t0: float, t1: float, width: int, height: int):
    cmd = [require_tool("ffmpeg"), "-v", "error", "-ss", f"{t0:.3f}", "-i", str(path), "-t", f"{t1 - t0:.3f}",
           "-vf", f"scale={width}:{height}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
    size = width * height * 3
    try:
        while True:
            buf = bytearray(size)
            view, got = memoryview(buf), 0
            while got < size:
                n = proc.stdout.readinto(view[got:])
                if not n:
                    return
                got += n
            yield np.frombuffer(buf, np.uint8).reshape(height, width, 3)
    finally:
        proc.stdout.close()
        proc.wait()


def _detect(model, dev, rgb: np.ndarray, prev: np.ndarray | None, min_score: float = 0.7):
    """Nose (px) + eye-line angle (deg) + eye distance (px) of the main person, or None."""
    import torch

    from .tracking import LEYE, NOSE, REYE, _iou
    H, W = rgb.shape[:2]
    with torch.inference_mode():
        r = model([torch.from_numpy(rgb).to(dev).permute(2, 0, 1).float() / 255])[0]
    keep = (r["scores"] >= min_score).cpu().numpy()
    if not keep.any():
        return None
    boxes = r["boxes"].cpu().numpy()[keep]
    kps, kss, sc = r["keypoints"].cpu().numpy()[keep], r["keypoints_scores"].cpu().numpy()[keep], \
        r["scores"].cpu().numpy()[keep]

    def rank(i):
        b = boxes[i] / [W, H, W, H]
        s = sc[i] * (b[2] - b[0]) * (b[3] - b[1]) * (1.2 - abs((b[0] + b[2]) / 2 - 0.5))
        return s * (1 + 3 * _iou(b, prev)) if prev is not None else s
    i = max(range(len(boxes)), key=rank)
    k, ks = kps[i], kss[i]
    if ks[NOSE] <= 1.0:
        return None
    eyes = ks[LEYE] > 1.0 and ks[REYE] > 1.0
    v = k[LEYE, :2] - k[REYE, :2]  # subject's left eye is on the image right
    roll = float(np.degrees(np.arctan2(v[1], v[0]))) if eyes else None
    eye_d = float(np.hypot(*v)) if eyes else None
    return {"nose": (float(k[NOSE, 0]), float(k[NOSE, 1])), "roll": roll, "eye_d": eye_d,
            "box": boxes[i] / [W, H, W, H]}


def _lk(a: np.ndarray, b: np.ndarray, pts: np.ndarray):
    lk = dict(winSize=(21, 21), maxLevel=3, criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.01))
    nxt, st, _ = cv2.calcOpticalFlowPyrLK(a, b, pts, None, **lk)
    back, st2, _ = cv2.calcOpticalFlowPyrLK(b, a, nxt, None, **lk)
    fb = np.linalg.norm(back - pts, axis=2).ravel()
    return nxt, (st.ravel() == 1) & (st2.ravel() == 1) & (fb < 0.8)


def _seed(gray: np.ndarray, centre: tuple[float, float], radius: float) -> np.ndarray | None:
    m = np.zeros(gray.shape, np.uint8)
    cv2.circle(m, (int(centre[0]), int(centre[1])), max(4, int(radius)), 255, -1)
    c = cv2.goodFeaturesToTrack(gray, 60, 0.01, 3, mask=m)
    return None if c is None else c.astype(np.float32)


def _smooth_series(x: np.ndarray, win: int) -> np.ndarray:
    """Centred moving average (edge-padded), win frames."""
    if win <= 1 or len(x) < 2:
        return x.copy()
    pad = win // 2
    xp = np.pad(x, (pad, pad), mode="edge")
    return np.convolve(xp, np.ones(win) / win, mode="valid")[:len(x)]


def _correction(n: int, anchors: dict[int, float], win: int) -> np.ndarray:
    """Per-frame correction from sparse anchors: 3-tap median over anchors (outlier guard), linear interpolation,
    then a moving average of `win` frames."""
    if not anchors:
        return np.zeros(n)
    idx = sorted(anchors)
    vals = np.array([anchors[i] for i in idx])
    if len(vals) >= 3:
        med = vals.copy()
        for j in range(1, len(vals) - 1):
            med[j] = np.median(vals[j - 1:j + 2])
        vals = med
    full = np.interp(np.arange(n), idx, vals)
    return _smooth_series(full, win)


def face_lock_path(path: str | Path, t0: float = 0.0, t1: float | None = None, width: int = 540,
                   det_fps: float = 4.0, det_size: int = 480, log=lambda m: None) -> dict:
    """Per-frame nose path of the main person over source [t0, t1] (see module doc). det_size = the detector's
    internal short side (talking-head faces are large: 480 is ~3x faster than torchvision's 800 on CPU, same nose)."""
    from .tracking import _model
    model, _ = _model()
    saved = model.transform.min_size
    model.transform.min_size = (det_size,)
    try:
        return _face_lock_path(Path(path), t0, t1, width, det_fps, log)
    finally:
        model.transform.min_size = saved


def _face_lock_path(path: Path, t0: float, t1: float | None, width: int, det_fps: float, log) -> dict:
    from .tracking import _model
    W0, H0, fps = _probe(path)
    if t1 is None:
        out = subprocess.run([require_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of",
                              "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
        t1 = float(out)
    W, H = width, int(round(width * H0 / W0 / 2)) * 2
    every = max(1, int(round(fps / det_fps)))
    model, dev = _model()
    flow = []          # per frame: (x, y) integrated flow position, segment id
    dets: dict[int, dict] = {}
    prev_gray, pts, pos, seg = None, None, None, 0
    prev_box = None
    radius = 0.05 * W
    i = -1
    for i, rgb in enumerate(_rgb_stream(path, t0, t1, W, H)):
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        det = None
        if i % every == 0:
            det = _detect(model, dev, rgb, prev_box)
            if det:
                dets[i] = det
                prev_box = det["box"]
                if det["eye_d"]:
                    radius = max(0.03 * W, 1.3 * det["eye_d"])
        if pos is None:
            if det is None:
                flow.append((np.nan, np.nan, seg))
                prev_gray = gray
                continue
            pos = np.array(det["nose"])
            pts = _seed(gray, pos, radius)
        else:
            moved = False
            if pts is not None and len(pts):
                nxt, good = _lk(prev_gray, gray, pts)
                if good.sum() >= max(4, 0.3 * len(pts)):
                    d = np.median((nxt - pts).reshape(-1, 2)[good], axis=0)
                    pos = pos + d
                    pts = nxt[good].reshape(-1, 1, 2)
                    moved = True
            if not moved:  # flow break: new segment, restart from the detector (or hold)
                seg += 1
                if det:
                    pos = np.array(det["nose"])
                pts = _seed(gray, pos, radius)
            elif len(pts) < 15 or det is not None:
                fresh = _seed(gray, pos, radius)
                if fresh is not None:
                    pts = fresh
        flow.append((float(pos[0]), float(pos[1]), seg))
        prev_gray = gray
        if i % 120 == 0:
            log(f"  face lock: frame {i} ({t0 + i / fps:.1f}s)")
    n = len(flow)
    if n == 0:
        raise P1MError(f"face lock: no frames decoded from {path}")
    if not dets:
        raise P1MError(f"face lock: no face found in {path} [{t0:.1f}-{t1:.1f}s]")
    fx = np.array([f[0] for f in flow])
    fy = np.array([f[1] for f in flow])
    segs = np.array([f[2] for f in flow])
    x, y = fx.copy(), fy.copy()
    win = max(3, int(round(fps * 1.0)))
    for s in np.unique(segs):
        m = np.where((segs == s) & ~np.isnan(fx))[0]
        if not len(m):
            continue
        loc = [k for k, j in enumerate(m) if int(j) in dets]
        if not loc:  # no detector anchor inside the segment: keep the integrated flow
            continue
        cx = _correction(len(m), {k: dets[m[k]]["nose"][0] - fx[m[k]] for k in loc}, win)
        cy = _correction(len(m), {k: dets[m[k]]["nose"][1] - fy[m[k]] for k in loc}, win)
        x[m], y[m] = fx[m] + cx, fy[m] + cy
    ok = ~np.isnan(x)
    good = np.where(ok)[0]
    x = np.interp(np.arange(n), good, x[good])
    y = np.interp(np.arange(n), good, y[good])
    # frames far from any detection (> 1.5 s) are flagged
    det_idx = np.array(sorted(dets))
    near = np.min(np.abs(np.arange(n)[:, None] - det_idx[None, :]), axis=1) <= 1.5 * fps
    ok = ok & near
    rolls = {j: d["roll"] for j, d in dets.items() if d["roll"] is not None}
    roll = (_correction(n, rolls, max(3, int(round(fps * 0.8)))) if rolls else np.zeros(n))
    samples = [[round(t0 + j / fps, 4), round(float(x[j] / W), 5), round(float(y[j] / H), 5),
                round(float(roll[j]), 2), bool(ok[j])] for j in range(n)]
    return {"version": VERSION, "fps": fps, "t0": t0, "t1": t1, "width": W, "detector_every": every,
            "detections": len(dets), "model": "torchvision keypointrcnn_resnet50_fpn COCO_V1 + LK flow",
            "samples": samples}


def lock_file(analysis_dir: Path, source: str) -> Path:
    return Path(analysis_dir) / f"{source}.facelock.json"


def load_or_compute(analysis_dir: Path, source: str, media: str | Path, log=lambda m: None,
                    force: bool = False) -> dict:
    """Cached face-lock path for a whole source (computed once; analysis/<source>.facelock.json)."""
    f = lock_file(analysis_dir, source)
    if f.exists() and not force:
        d = read_json(f)
        if d.get("version") == VERSION:
            return d
    log(f"[face lock] tracking the nose in {source} (one-off, cached)")
    d = face_lock_path(media, log=log)
    write_json(f, d)
    return d


def lock_at(lock: dict, src_t: float, target: str = "nose") -> tuple[float, float, float] | None:
    """(x, y, roll_deg) at source time t, linearly interpolated between frames."""
    s = lock.get("samples") or []
    if not s:
        return None
    fps, t0 = lock["fps"], s[0][0]
    p = (src_t - t0) * fps
    i = int(np.clip(np.floor(p), 0, len(s) - 1))
    j = min(i + 1, len(s) - 1)
    f = float(np.clip(p - i, 0, 1)) if j > i else 0.0
    a, b = s[i], s[j]
    return a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, a[3] + (b[3] - a[3]) * f


def smoothed(lock: dict, seconds: float) -> dict:
    """Copy of the path low-passed over `seconds` (a looser, operator-like follow instead of a rigid lock)."""
    if seconds <= 0:
        return lock
    s = lock["samples"]
    win = max(1, int(round(seconds * lock["fps"])))
    xs = _smooth_series(np.array([q[1] for q in s]), win)
    ys = _smooth_series(np.array([q[2] for q in s]), win)
    rs = _smooth_series(np.array([q[3] for q in s]), win)
    return {**lock, "samples": [[q[0], float(x), float(y), float(r), q[4]] for q, x, y, r in zip(s, xs, ys, rs)]}


def ensure_for_timeline(tl, base_dir: Path, resolve, log=print) -> dict[str, dict]:
    """Face-lock paths for every source the timeline needs one for (camera moves with `lock`, captions that follow
    the nose, elements tracked to 'nose'); computed once per source on its proxy (normalised, so identical) and
    cached in analysis/."""
    need = any(m.lock for m in tl.camera)
    fol = tl.captions.style.follow
    need = need or (fol is not None and tl.captions.enabled and bool(tl.captions.items))
    if not need:
        need = any(e.track and e.track.target == "nose" for g in tl.graphics for e in g.walk())
    if not need:
        return {}
    out = {}
    for sid in sorted({c.source for c in tl.clips}):
        src = tl.sources[sid]
        media = resolve(src, True)
        if not Path(media).exists():  # no proxy: the original
            media = resolve(src, False)
        out[sid] = load_or_compute(Path(base_dir) / "analysis", sid, media, log)
    return out
