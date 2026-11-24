"""Subject + face tracking: where the presenter is, frame by frame.

Detector: torchvision Keypoint R-CNN (COCO person keypoints, BSD-3 code; weights downloaded once into
models/torch). Runs on the GPU at a few frames per second of footage (configurable sample rate) and returns, per
sample, the main person's box and a face estimate from nose/eyes/ears keypoints. The main person = highest
score x area x centrality, with identity continuity (largest IoU with the previous sample).

Used for: auto reframe focus, face-safe captions/zooms, SAM 2 prompts (box + face point), motion-tracked graphics
that follow the subject."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np

from ..env.gpu import ensure_cuda_dlls
from ..project import ENGINE_ROOT
from ..util import P1MError, require_tool

_MODEL = None
NOSE, LEYE, REYE, LEAR, REAR, LSHO, RSHO = 0, 1, 2, 3, 4, 5, 6


def _model():
    global _MODEL
    if _MODEL is None:
        ensure_cuda_dlls()
        os.environ.setdefault("TORCH_HOME", str(Path(os.environ.get("P1M_MODELS_DIR") or ENGINE_ROOT / "models") / "torch"))
        import torch
        from torchvision.models.detection import KeypointRCNN_ResNet50_FPN_Weights, keypointrcnn_resnet50_fpn
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        m = keypointrcnn_resnet50_fpn(weights=KeypointRCNN_ResNet50_FPN_Weights.DEFAULT).eval().to(dev)
        _MODEL = (m, dev)
    return _MODEL


def _frames(path: Path, t0: float, t1: float, fps: float, width: int):
    """Yield (t, RGB uint8 HxWx3) sampled at `fps` between t0 and t1 (auto-rotated, display orientation)."""
    probe = subprocess.run([require_tool("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=width,height:stream_side_data=rotation", "-of", "default=nw=1", str(path)],
                           capture_output=True, text=True).stdout
    vals = dict(l.split("=", 1) for l in probe.splitlines() if "=" in l)
    w, h = int(vals["width"]), int(vals["height"])
    if abs(int(float(vals.get("rotation", 0) or 0))) in (90, 270):
        w, h = h, w
    H = int(round(width * h / w / 2)) * 2
    cmd = [require_tool("ffmpeg"), "-v", "error", "-ss", f"{t0:.3f}", "-i", str(path), "-t", f"{t1 - t0:.3f}",
           "-vf", f"fps={fps},scale={width}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, capture_output=True).stdout
    n = len(raw) // (width * H * 3)
    for i in range(n):
        yield t0 + i / fps, np.frombuffer(raw[i * width * H * 3:(i + 1) * width * H * 3], np.uint8).reshape(H, width, 3)


def _iou(a, b) -> float:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    ua = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / ua if ua > 0 else 0.0


def track_subject(path: str | Path, t0: float = 0.0, t1: float | None = None, fps: float = 6.0,
                  width: int = 540, min_score: float = 0.7) -> dict:
    """Track the main person. Coordinates are normalised to the display frame (0..1)."""
    import torch
    path = Path(path)
    if t1 is None:
        out = subprocess.run([require_tool("ffprobe"), "-v", "error", "-show_entries", "format=duration", "-of",
                              "csv=p=0", str(path)], capture_output=True, text=True).stdout.strip()
        t1 = float(out)
    m, dev = _model()
    samples, prev = [], None
    with torch.inference_mode():
        for t, rgb in _frames(path, t0, t1, fps, width):
            H, W = rgb.shape[:2]
            x = torch.from_numpy(rgb).to(dev).permute(2, 0, 1).float() / 255
            r = m([x])[0]
            keep = r["scores"] >= min_score
            boxes = r["boxes"][keep].cpu().numpy() / [W, H, W, H]
            kps = r["keypoints"][keep].cpu().numpy()
            kps_s = r["keypoints_scores"][keep].cpu().numpy()
            scores = r["scores"][keep].cpu().numpy()
            if not len(boxes):
                samples.append({"t": round(t, 3), "person": None})
                prev = None
                continue

            def rank(i):
                b = boxes[i]
                area = (b[2] - b[0]) * (b[3] - b[1])
                cx = (b[0] + b[2]) / 2
                s = scores[i] * area * (1.2 - abs(cx - 0.5))
                return s * (1 + 3 * _iou(b, prev)) if prev is not None else s
            i = max(range(len(boxes)), key=rank)
            b = boxes[i]
            k, ks = kps[i], kps_s[i]
            face_ids = [j for j in (NOSE, LEYE, REYE, LEAR, REAR) if ks[j] > 1.0]
            face = None
            if face_ids:
                pts = k[face_ids, :2] / [W, H]
                fx, fy = pts.mean(axis=0)
                # face radius from eye/ear spread (fallback: 9 % of the box height)
                spread = np.ptp(pts[:, 0]) if len(face_ids) > 1 else 0
                fr = max(spread * 0.9, (b[3] - b[1]) * 0.06)
                face = {"x": round(float(fx), 4), "y": round(float(fy), 4), "r": round(float(fr), 4)}
            shoulders = [j for j in (LSHO, RSHO) if ks[j] > 1.0]
            samples.append({"t": round(t, 3), "score": round(float(scores[i]), 3),
                            "person": [round(float(v), 4) for v in b], "face": face,
                            "shoulder_y": round(float(np.mean(k[shoulders, 1]) / H), 4) if shoulders else None})
            prev = b
    _smooth(samples)
    return {"fps": fps, "model": "torchvision keypointrcnn_resnet50_fpn COCO_V1", "t0": t0, "t1": t1,
            "samples": samples}


def _smooth(samples: list[dict], k: int = 2) -> None:
    """Centred moving average of face/box over +-k samples (removes detector jitter, keeps motion)."""
    idx = [i for i, s in enumerate(samples) if s.get("person")]
    for key in ("face",):
        vals = {i: samples[i][key] for i in idx if samples[i].get(key)}
        for i in vals:
            nb = [vals[j] for j in range(i - k, i + k + 1) if j in vals]
            samples[i][key] = {c: round(float(np.mean([v[c] for v in nb])), 4) for c in ("x", "y", "r")}
    boxes = {i: samples[i]["person"] for i in idx}
    for i in boxes:
        nb = [boxes[j] for j in range(i - k, i + k + 1) if j in boxes]
        samples[i]["person"] = [round(float(v), 4) for v in np.mean(nb, axis=0)]


def subject_at(track: dict, t: float) -> dict | None:
    """Interpolated person box + face at time t (None if no person near t)."""
    s = [x for x in track["samples"] if x.get("person")]
    if not s:
        return None
    if t <= s[0]["t"]:
        return s[0]
    if t >= s[-1]["t"]:
        return s[-1]
    for a, b in zip(s, s[1:]):
        if a["t"] <= t <= b["t"]:
            if b["t"] - a["t"] > 3.0 / track["fps"]:  # gap (no person detected in between): nearest sample
                return a if t - a["t"] < b["t"] - t else b
            f = (t - a["t"]) / max(b["t"] - a["t"], 1e-6)
            box = [pa + (pb - pa) * f for pa, pb in zip(a["person"], b["person"])]
            face = None
            if a.get("face") and b.get("face"):
                face = {c: a["face"][c] + (b["face"][c] - a["face"][c]) * f for c in ("x", "y", "r")}
            return {"t": t, "person": box, "face": face or a.get("face") or b.get("face")}
    raise P1MError("unreachable")
