"""Head close-up pass: a second SAM 2 run on a crop around the head, for crisp hair edges (2026-12-12).

SAM 2 predicts masks on a coarse internal grid (256x256 for its 1024 px input), so on a full 9:16 frame the head is
only ~60-80 mask cells wide and hair edges come out soft however large the frames are. Running SAM 2 again on a crop
around the head gives the hair ~4x more cells. The owner compared today's mask with this pass on three approved shots
(EyeFly, GaryVee, IMG_5039) and found it clearly sharper; it is the default for `refine.mode = "crisp"`.

Layout (inside the main mask cache dir):  head-v1/meta.json + head-v1/00000.png ... (one PNG per main-pass frame that
has a usable close-up; the crop box per frame is in meta). Frames whose close-up disagrees with the main mask (IoU
< 0.8) are left out, so the compositor falls back to the main mask there."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

from ..util import require_tool, write_json

HEAD_VERSION = "head-v1"
CHUNK_FRAMES = 45          # one SAM 2 run per chunk; the crop is fixed inside a chunk
REANCHOR_FRAMES = 15       # extra box prompt from the main mask every N frames (stops drift)
MIN_IOU = 0.8


def enabled() -> bool:
    return os.environ.get("P1M_MASK_HEAD", "1") != "0"


def head_box(prob: np.ndarray, dw: int, dh: int) -> tuple[float, float, float, float] | None:
    """Crop box (normalised x0, y0, x1, y1) around the head from a main-pass probability map: the head's width is
    measured just under the top of the subject, and the crop covers the hair, the sides and down to the cheeks."""
    m = prob > 0.5
    ys, xs = np.nonzero(m)
    if len(ys) < 50:
        return None
    mh, mw = m.shape
    top = int(ys.min())
    band = ys < top + 0.06 * mh                       # the crown: just under the top of the subject
    if band.sum() < 5:
        return None
    hx0, hx1 = int(xs[band].min()), int(xs[band].max())
    # head width ~ the crown width a little lower down; use a slightly deeper band for it
    deeper = ys < top + 0.11 * mh
    hx0, hx1 = min(hx0, int(np.percentile(xs[deeper], 2))), max(hx1, int(np.percentile(xs[deeper], 98)))
    hw = max(hx1 - hx0, 0.08 * mw)
    cx = (hx0 + hx1) / 2
    x0, x1 = cx - 1.1 * hw, cx + 1.1 * hw
    y0, y1 = top - 0.6 * hw, top + 1.6 * hw
    x0, x1 = max(0.0, x0 / mw), min(1.0, x1 / mw)
    y0, y1 = max(0.0, y0 / mh), min(1.0, y1 / mh)
    if (x1 - x0) * dw < 64 or (y1 - y0) * dh < 64:
        return None
    return x0, y0, x1, y1


def plan_chunks(boxes: list, max_len: int = CHUNK_FRAMES) -> list[dict]:
    """Group consecutive frames that have a head box into chunks with one fixed crop (the union of their boxes).
    A chunk is split when the union grows past 1.6x the median box width (the head moved a lot)."""
    chunks, cur = [], []

    def flush(fr):
        if not fr:
            return
        bs = np.array([boxes[i] for i in fr])
        u = (float(bs[:, 0].min()), float(bs[:, 1].min()), float(bs[:, 2].max()), float(bs[:, 3].max()))
        med_w = float(np.median(bs[:, 2] - bs[:, 0]))
        if (u[2] - u[0]) > 1.6 * med_w and len(fr) > 8:
            half = len(fr) // 2
            flush(fr[:half])
            flush(fr[half:])
            return
        chunks.append({"f0": fr[0], "f1": fr[-1] + 1, "box": [round(v, 5) for v in u]})

    for i, b in enumerate(boxes):
        if b is None or len(cur) >= max_len:
            flush(cur)
            cur = []
        if b is not None:
            cur.append(i)
    flush(cur)
    return chunks


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    inter = np.logical_and(a, b).sum()
    union = np.logical_or(a, b).sum()
    return float(inter / union) if union else 1.0


def generate_head(src: Path, seq, model: str = "large", log=print) -> Path | None:
    """Run the close-up pass for a main mask sequence (`MaskSequence`); cached in <seq dir>/head-v1."""
    out = seq.dir / HEAD_VERSION
    if (out / "meta.json").exists():
        return out
    from .sam2_masks import _predictor, effective_model
    import torch
    meta = seq.meta
    n, fps, t0, t1 = meta["frames"], meta["fps"], meta["t0"], meta["t1"]
    ff = require_tool("ffmpeg")
    with tempfile.TemporaryDirectory(prefix="p1m_head_") as td:
        probe = Path(td) / "probe.png"
        subprocess.run([ff, "-v", "error", "-y", "-ss", f"{t0:.4f}", "-i", str(src), "-frames:v", "1", str(probe)],
                       check=True)
        img = cv2.imread(str(probe))
        if img is None:
            return None
        dh, dw = img.shape[:2]
    boxes = [head_box(seq.frame(i), dw, dh) for i in range(n)]
    chunks = plan_chunks(boxes)
    if not chunks:
        return None
    model = effective_model(model, torch.cuda.is_available())
    pred = _predictor(model)
    out.mkdir(parents=True, exist_ok=True)
    frames_meta: dict[str, list[float]] = {}
    started, skipped = time.time(), 0
    for ch in chunks:
        x0, y0, x1, y1 = ch["box"]
        px0, py0 = int(round(x0 * dw)), int(round(y0 * dh))
        cw = min(int(round((x1 - x0) * dw)), dw - px0) // 2 * 2     # inside the frame; even sizes for ffmpeg
        chh = min(int(round((y1 - y0) * dh)), dh - py0) // 2 * 2
        with tempfile.TemporaryDirectory(prefix="p1m_head_") as td:
            fdir = Path(td)
            vf = (f"fps={fps},trim=start_frame={ch['f0']}:end_frame={ch['f1']},setpts=PTS-STARTPTS,"
                  f"crop={cw}:{chh}:{px0}:{py0}")
            subprocess.run([ff, "-v", "error", "-ss", f"{t0:.4f}", "-i", str(src), "-t", f"{t1 - t0:.4f}",
                            "-vf", vf, "-q:v", "2", "-start_number", "0", str(fdir / "%05d.jpg")], check=True)
            got = len(list(fdir.glob("*.jpg")))
            if got == 0:
                continue
            probs: dict[int, np.ndarray] = {}
            with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16, enabled=torch.cuda.is_available()):
                state = pred.init_state(str(fdir), offload_video_to_cpu=True)
                for k in range(0, got, REANCHOR_FRAMES):
                    base = cv2.resize(seq.frame(ch["f0"] + k), (dw, dh), interpolation=cv2.INTER_LINEAR)[
                        py0:py0 + chh, px0:px0 + cw] > 0.5
                    ys, xs = np.nonzero(base)
                    if len(ys) < 20:
                        continue
                    kw = {"box": np.array([xs.min(), ys.min(), xs.max(), ys.max()], np.float32)}
                    if k == 0:
                        top = ys.min()
                        cxs = xs[ys < top + 0.25 * chh]
                        kw["points"] = np.array([[float(np.median(cxs)), top + 0.35 * chh]], np.float32)
                        kw["labels"] = np.array([1], np.int32)
                    pred.add_new_points_or_box(state, frame_idx=k, obj_id=1, **kw)
                for fi, _, logits in pred.propagate_in_video(state, start_frame_idx=0):
                    probs[fi] = torch.sigmoid(logits[0, 0].float()).cpu().numpy()
                pred.reset_state(state)
        for k, pm in probs.items():
            gi = ch["f0"] + k
            if gi >= n:
                continue
            base = cv2.resize(seq.frame(gi), (dw, dh), interpolation=cv2.INTER_LINEAR)[py0:py0 + chh, px0:px0 + cw]
            if pm.shape != base.shape:
                pm = cv2.resize(pm, (base.shape[1], base.shape[0]), interpolation=cv2.INTER_LINEAR)
            if _iou(pm > 0.5, base > 0.5) < MIN_IOU:
                skipped += 1
                continue
            cv2.imwrite(str(out / f"{gi:05d}.png"), np.clip(pm * 255 + 0.5, 0, 255).astype(np.uint8))
            frames_meta[str(gi)] = [px0 / dw, py0 / dh, (px0 + cw) / dw, (py0 + chh) / dh]
    write_json(out / "meta.json", {"version": HEAD_VERSION, "model": model, "display": [dw, dh],
                                   "chunks": chunks, "frames": frames_meta, "skipped": skipped,
                                   "seconds": round(time.time() - started, 2)})
    log(f"  [mask] head close-up: {len(frames_meta)}/{n} frames in {time.time() - started:.1f}s"
        + (f" ({skipped} fell back to the main mask)" if skipped else ""))
    return out


class HeadSequence:
    """Read access to a head close-up cache: (probability, normalised crop box) for a main-pass frame index."""

    def __init__(self, d: Path):
        self.dir = Path(d)
        self.meta = json.loads((self.dir / "meta.json").read_text())
        self._cache: dict[int, np.ndarray] = {}

    def at(self, i: int) -> tuple[np.ndarray, list[float]] | None:
        box = self.meta["frames"].get(str(i))
        if box is None:
            return None
        if i not in self._cache:
            img = cv2.imread(str(self.dir / f"{i:05d}.png"), cv2.IMREAD_GRAYSCALE)
            if img is None:
                return None
            if len(self._cache) > 6:
                self._cache.pop(next(iter(self._cache)))
            self._cache[i] = img.astype(np.float32) / 255
        return self._cache[i], box
