"""Subject masks with SAM 2 (video predictor), generated only for the source ranges that need depth effects.

Pipeline:  source range [t0, t1]  ->  JPEG frames (display orientation, long side <= max_side)
           ->  SAM 2.1 video predictor, prompted with the tracked person box (+ face point), re-anchored every
               `reanchor_s` seconds from the tracker, or with manual prompts (points / boxes / per-frame corrections)
           ->  per-frame probability maps cached as 8-bit PNG + meta.json (quality per frame).
Refinement (temporal blend, guided-filter edge snap, choke/feather) is NOT baked into the cache: it is applied at
composite time (`refine.py`), so revisions to edge softness never re-run SAM 2.

RTX 3070 Ti (8 GB): sam2.1_hiera_large in bf16 with video frames offloaded to RAM peaks ~1.4 GB VRAM at 1080p and
runs ~6 fps; base_plus ~10 fps / 0.8 GB (measured 2026-11-24)."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

from ..env.gpu import ensure_cuda_dlls
from ..project import ENGINE_ROOT
from ..util import P1MError, params_key, require_tool, write_json

CHECKPOINTS = {"large": ("configs/sam2.1/sam2.1_hiera_l.yaml", "sam2.1_hiera_large.pt"),
               "base_plus": ("configs/sam2.1/sam2.1_hiera_b+.yaml", "sam2.1_hiera_base_plus.pt"),
               "small": ("configs/sam2.1/sam2.1_hiera_s.yaml", "sam2.1_hiera_small.pt"),     # CPU / cloud default
               "tiny": ("configs/sam2.1/sam2.1_hiera_t.yaml", "sam2.1_hiera_tiny.pt")}
_PRED: dict = {}


def effective_model(model: str, cuda: bool) -> str:
    """GPU: as requested. CPU-only hosts (the cloud routine): large/base_plus are far too slow, so they fall back to
    P1M_SAM2_CPU_MODEL (default 'small'). The effective model is part of the mask cache key."""
    import os
    if cuda or model in ("small", "tiny"):
        return model
    m = os.environ.get("P1M_SAM2_CPU_MODEL", "small")
    if m not in CHECKPOINTS:
        raise P1MError(f"P1M_SAM2_CPU_MODEL={m!r}: expected one of {sorted(CHECKPOINTS)}")
    return m


def _predictor(model: str):
    if model not in _PRED:
        ensure_cuda_dlls()
        import torch
        from sam2.build_sam import build_sam2_video_predictor
        cfg, ck = CHECKPOINTS[model]
        path = ENGINE_ROOT / "models" / "sam2" / ck
        if not path.exists():
            raise P1MError(f"SAM 2 checkpoint missing: {path} (run scripts/setup.ps1)")
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _PRED[model] = build_sam2_video_predictor(cfg, str(path), device=dev)
    return _PRED[model]


def extract_frames(src: Path, t0: float, t1: float, fps: float, out_dir: Path, max_side: int) -> tuple[int, int, int]:
    """JPEG frames 00000.jpg... of [t0, t1) at the source frame rate, display orientation. Returns (n, w, h)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    vf = (f"fps={fps},scale='if(gt(iw,ih),min({max_side},iw),-2)':'if(gt(iw,ih),-2,min({max_side},ih))'"
          f":flags=bicubic")
    subprocess.run([require_tool("ffmpeg"), "-v", "error", "-ss", f"{t0:.4f}", "-i", str(src), "-t", f"{t1 - t0:.4f}",
                    "-vf", vf, "-q:v", "2", "-start_number", "0", str(out_dir / "%05d.jpg")], check=True)
    files = sorted(out_dir.glob("*.jpg"))
    if not files:
        raise P1MError(f"no frames extracted from {src} [{t0:.2f}-{t1:.2f}]")
    h, w = cv2.imread(str(files[0])).shape[:2]
    return len(files), w, h


def default_prompts(track: dict | None, t0: float, t1: float, reanchor_s: float = 3.0) -> list[dict]:
    """Prompts from the subject tracker: person box + face point at t0 and every `reanchor_s` seconds."""
    from ..analysis.tracking import subject_at
    if not track:
        raise P1MError("no subject track for this source: run `p1m analyze` (tracking) or give manual prompts")
    prompts, t = [], t0
    while t < t1 - 1e-3:
        s = subject_at(track, t)
        if s and s.get("person"):
            p = {"t": round(t, 3), "box": [round(v, 4) for v in s["person"]]}
            if s.get("face"):
                p["points"] = [[round(s["face"]["x"], 4), round(s["face"]["y"], 4), 1]]
            prompts.append(p)
        t += reanchor_s
    if not prompts:
        raise P1MError(f"tracker found no person between {t0:.2f}s and {t1:.2f}s; give manual prompts")
    return prompts


def mask_key(fingerprint: str, t0: float, t1: float, fps: float, prompts: list[dict], model: str, max_side: int) -> str:
    return params_key(fingerprint, round(t0 * fps), round(t1 * fps), fps, prompts, model, max_side, "sam2-v3")


MODEL_RANK = {"tiny": 0, "small": 1, "base_plus": 2, "large": 3}


def find_reusable(cache_root: Path, fingerprint: str, t0: float, t1: float, fps: float, model: str,
                  max_side: int, only_picked: bool = False) -> Path | None:
    """P3 mask reuse: a cached sequence of the same footage (fingerprint), frame grid (fps) and resolution that
    COVERS [t0, t1] and was made by an equal or better model satisfies the request - e.g. the PC's SAM 2 large
    masks serve the cloud's CPU 'small' request, and a depth word nudged inside an already-masked range costs
    nothing. Only for automatic prompts (the caller decides): owner-corrected prompts always get an exact run.
    Picks the best model, then the tightest range. only_picked: skip masks made before the hints were picked
    (hints.py, 2026-12-20): they may have lost a cap."""
    best = None
    half = 0.5 / fps
    for d in Path(cache_root).glob("*/meta.json"):
        try:
            m = json.loads(d.read_text())
        except (OSError, ValueError):
            continue
        if (m.get("fps") != fps or m.get("max_side") != max_side or m.get("model") not in MODEL_RANK
                or MODEL_RANK[m["model"]] < MODEL_RANK.get(model, 0)
                or m["t0"] > t0 + half or m["t1"] < t1 - half or (only_picked and not m.get("picked"))):
            continue
        same = m.get("fingerprint") == fingerprint or d.parent.name == mask_key(
            fingerprint, m["t0"], m["t1"], m["fps"], m["prompts"], m["model"], m["max_side"])
        if not same:
            continue
        rank = (MODEL_RANK[m["model"]], -(m["t1"] - m["t0"]))
        if best is None or rank > best[0]:
            best = (rank, d.parent)
    return best[1] if best else None


def generate(src: Path, fingerprint: str, t0: float, t1: float, fps: float, prompts: list[dict], cache_root: Path,
             model: str = "large", max_side: int = 1280, force: bool = False, log=print,
             allow_superset: bool = False, picked: bool = False, only_picked: bool = False) -> Path:
    """Run SAM 2 on [t0, t1) of `src`; returns the cache dir (PNG per frame + meta.json). Cached by content key.
    allow_superset (automatic prompts only): reuse a cached sequence that covers the range with an equal or
    better model (`find_reusable`). picked: the prompts come from hints.pick (noted in the cache)."""
    import torch
    # The exact sequence the timeline asks for (e.g. the PC's SAM 2 large masks pulled with `p1m sync pull`) is
    # used as-is, even on a CPU host that could not make it itself.
    asked = cache_root / mask_key(fingerprint, t0, t1, fps, prompts, model, max_side)
    if (asked / "meta.json").exists() and not force:
        return asked
    eff = effective_model(model, torch.cuda.is_available())
    if eff != model:
        log(f"  [mask] no CUDA: using SAM 2.1 '{eff}' instead of '{model}' (set P1M_SAM2_CPU_MODEL to change)")
        model = eff
    key = mask_key(fingerprint, t0, t1, fps, prompts, model, max_side)
    out = cache_root / key
    if (out / "meta.json").exists() and not force:
        return out
    if allow_superset and not force:
        hit = find_reusable(cache_root, fingerprint, t0, t1, fps, model, max_side, only_picked)
        if hit is not None:
            hm = json.loads((hit / "meta.json").read_text())
            log(f"  [mask] reusing cached {hm['model']} mask {hm['t0']:.2f}-{hm['t1']:.2f}s for {t0:.2f}-{t1:.2f}s")
            return hit
    import torch
    pred = _predictor(model)
    tmp = Path(tempfile.mkdtemp(prefix="p1m_sam2_"))
    try:
        n, w, h = extract_frames(src, t0, t1, fps, tmp / "frames", max_side)
        t_start = time.time()
        probs: dict[int, np.ndarray] = {}
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.bfloat16, enabled=torch.cuda.is_available()):
            state = pred.init_state(str(tmp / "frames"), offload_video_to_cpu=True)
            for p in prompts:
                fi = min(n - 1, max(0, round((p["t"] - t0) * fps)))
                kw: dict = {}
                if p.get("box"):
                    x0, y0, x1, y1 = p["box"]
                    kw["box"] = np.array([x0 * w, y0 * h, x1 * w, y1 * h], np.float32)
                if p.get("points"):
                    kw["points"] = np.array([[x * w, y * h] for x, y, _ in p["points"]], np.float32)
                    kw["labels"] = np.array([int(lbl) for _, _, lbl in p["points"]], np.int32)
                pred.add_new_points_or_box(state, frame_idx=fi, obj_id=1, **kw)
            first = min(min(n - 1, max(0, round((p["t"] - t0) * fps))) for p in prompts)
            for reverse in ((False, True) if first > 0 else (False,)):
                for fi, _, logits in pred.propagate_in_video(state, start_frame_idx=first, reverse=reverse):
                    probs[fi] = torch.sigmoid(logits[0, 0].float()).cpu().numpy()
            pred.reset_state(state)
        dt = time.time() - t_start
        out.mkdir(parents=True, exist_ok=True)
        quality, prev = [], None
        for fi in range(n):
            pm = probs.get(fi)
            if pm is None:
                pm = np.zeros((h, w), np.float32)
            cv2.imwrite(str(out / f"{fi:05d}.png"), np.clip(pm * 255 + 0.5, 0, 255).astype(np.uint8))
            quality.append(frame_quality(pm, prev))
            prev = pm
        # soft edges only count together with a temporal jump, relative to this clip's own edge character.
        # Prompted (conditioning) frames are anchors: SAM 2 returns softer probabilities there without the mask
        # being wrong, so the softness test is skipped for them (area / IoU tests still apply).
        prompt_frames = {min(n - 1, max(0, round((p["t"] - t0) * fps))) for p in prompts}
        med_soft = float(np.median([q["edge_softness"] for q in quality])) or 1.0
        for i, q in enumerate(quality):
            jump = q["iou_prev"] is not None and q["iou_prev"] < 0.95
            soft_bad = q["edge_softness"] > 2.5 * med_soft and jump and i not in prompt_frames
            q["flag"] = bool(q["area"] < 0.002 or (q["iou_prev"] is not None and q["iou_prev"] < 0.8) or soft_bad)
        # temporal repair: an isolated bad frame between two agreeing neighbours is replaced by their average
        for i in range(1, n - 1):
            if quality[i]["flag"] and not quality[i - 1]["flag"] and not quality[i + 1]["flag"]:
                a = cv2.imread(str(out / f"{i - 1:05d}.png"), cv2.IMREAD_GRAYSCALE).astype(np.float32)
                b = cv2.imread(str(out / f"{i + 1:05d}.png"), cv2.IMREAD_GRAYSCALE).astype(np.float32)
                ab, bb = a > 127, b > 127
                u = np.logical_or(ab, bb).sum()
                if u and np.logical_and(ab, bb).sum() / u > 0.88:
                    cv2.imwrite(str(out / f"{i:05d}.png"), ((a + b) / 2 + 0.5).astype(np.uint8))
                    quality[i]["flag"] = False
                    quality[i]["repaired"] = True
        flags = [i for i, q in enumerate(quality) if q["flag"]]
        meta = {"source": str(src), "fingerprint": fingerprint, "t0": t0, "t1": t1, "fps": fps, "frames": n, "width": w, "height": h,
                "model": model, "prompts": prompts, "max_side": max_side, "picked": picked,
                "seconds": round(dt, 2),
                "quality": quality, "flagged_frames": flags,
                "flagged_ranges": _ranges([t0 + i / fps for i in flags], 1.5 / fps)}
        write_json(out / "meta.json", meta)
        log(f"  [mask] {src.name} {t0:.2f}-{t1:.2f}s: {n} frames in {dt:.1f}s ({n / max(dt, 1e-6):.1f} fps), "
            f"{len(flags)} flagged")
        return out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def frame_quality(p: np.ndarray, prev: np.ndarray | None) -> dict:
    """Per-frame mask health: area, temporal IoU, edge uncertainty. flag=True -> unreliable for depth effects."""
    b = p > 0.5
    area = float(b.mean())
    iou = None
    if prev is not None:
        pb = prev > 0.5
        u = np.logical_or(b, pb).sum()
        iou = float(np.logical_and(b, pb).sum() / u) if u else 1.0
    # uncertain band relative to the mask perimeter: soft, indecisive edges score high
    unsure = float(((p > 0.2) & (p < 0.8)).sum())
    perim = float(cv2.Canny(b.astype(np.uint8) * 255, 1, 1).astype(bool).sum()) or 1.0
    soft = unsure / perim
    flag = area < 0.002 or (iou is not None and iou < 0.8)  # final flags are decided per clip in generate()
    return {"area": round(area, 4), "iou_prev": None if iou is None else round(iou, 3), "edge_softness": round(soft, 2),
            "flag": bool(flag)}


def _ranges(times: list[float], gap: float) -> list[list[float]]:
    out: list[list[float]] = []
    for t in sorted(times):
        if out and t - out[-1][1] <= gap:
            out[-1][1] = t
        else:
            out.append([t, t])
    return [[round(a, 3), round(b, 3)] for a, b in out]


class MaskSequence:
    """Read access to a cached mask range: probability at a source time (nearest frame, optional temporal blend)."""

    def __init__(self, cache_dir: Path):
        self.dir = Path(cache_dir)
        self.meta = json.loads((self.dir / "meta.json").read_text())
        self._cache: dict[int, np.ndarray] = {}
        self.head = None                       # HeadSequence when the head close-up pass exists (crisp masks)
        from .head_pass import HEAD_VERSION, HeadSequence
        if (self.dir / HEAD_VERSION / "meta.json").exists():
            self.head = HeadSequence(self.dir / HEAD_VERSION)

    def covers(self, src_t: float) -> bool:
        return self.meta["t0"] - 0.5 / self.meta["fps"] <= src_t < self.meta["t1"] + 0.5 / self.meta["fps"]

    def index(self, src_t: float) -> int:
        return int(min(self.meta["frames"] - 1, max(0, round((src_t - self.meta["t0"]) * self.meta["fps"]))))

    def frame(self, i: int) -> np.ndarray:
        if i not in self._cache:
            if len(self._cache) > 8:
                self._cache.pop(next(iter(self._cache)))
            self._cache[i] = cv2.imread(str(self.dir / f"{i:05d}.png"), cv2.IMREAD_GRAYSCALE).astype(np.float32) / 255
        return self._cache[i]

    def at(self, src_t: float, temporal: float = 0.5) -> np.ndarray:
        """Probability map (float 0..1, mask resolution). temporal in [0,1]: weight of the +-1 frame neighbours
        (removes boundary flicker without lagging motion)."""
        i = self.index(src_t)
        p = self.frame(i)
        if temporal <= 0:
            return p
        n = self.meta["frames"]
        nb = [self.frame(j) for j in (i - 1, i + 1) if 0 <= j < n]
        if not nb:
            return p
        w = temporal / 2
        return (p * (1 - w * len(nb)) + sum(nb) * w).astype(np.float32)

    def flagged(self, src_t: float) -> bool:
        return self.index(src_t) in set(self.meta["flagged_frames"])
