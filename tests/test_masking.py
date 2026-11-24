"""Subject masking: quality flags, refinement, and SAM 2 accuracy against known geometry (GPU)."""
import cv2
import numpy as np
import pytest

from p1m import testmedia as tm
from p1m.masking.refine import guided_filter, refine
from p1m.masking.sam2_masks import MaskSequence, _ranges, frame_quality, generate
from p1m.util import fingerprint


def _cuda() -> bool:
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def test_frame_quality_flags_jumps_and_empty():
    a = np.zeros((100, 100), np.float32)
    a[20:80, 30:70] = 1
    b = np.roll(a, 30, axis=1)  # big jump
    assert not frame_quality(a, a)["flag"]
    assert frame_quality(b, a)["flag"] and frame_quality(b, a)["iou_prev"] < 0.8
    assert frame_quality(np.zeros_like(a), None)["flag"]  # empty mask


def test_ranges():
    assert _ranges([1.0, 1.033, 1.066, 2.0], 0.05) == [[1.0, 1.066], [2.0, 2.0]]


def test_refine_snaps_soft_mask_to_image_edge():
    """A blurry (low-res) mask over a sharp image edge becomes sharper after the guided filter."""
    # 1080-line frame; mask softness ~ a 1280-px SAM 2 mask upscaled to output (sigma ~3 px)
    img = np.zeros((1080, 216, 3), np.uint8)
    img[:, 108:] = 255
    gt = np.zeros((1080, 216), np.float32)
    gt[:, 108:] = 1
    soft = cv2.GaussianBlur(gt, (0, 0), 3)
    out = refine(soft, img, edge=1.0, feather=0)
    band = slice(100, 116)
    assert np.abs(out[:, band] - gt[:, band]).mean() < np.abs(soft[:, band] - gt[:, band]).mean() * 0.85
    g = guided_filter(img[..., 0].astype(np.float32) / 255, soft, 4, 1e-3)
    assert g.shape == soft.shape


@pytest.mark.skipif(not _cuda(), reason="needs CUDA (SAM 2)")
def test_sam2_matches_known_presenter_geometry(media, tmp_path):
    """SAM 2 (base_plus) prompted with a box + head point segments the synthetic presenter: mean IoU vs the
    analytic ground truth > 0.9 on every frame, and a second call hits the cache."""
    src = media["talk"]  # 1280x720
    t0, t1, fps = 1.0, 2.0, 30.0
    gt0 = tm.presenter_mask(t0, 1280, 720)
    ys, xs = np.nonzero(gt0)
    box = [xs.min() / 1280, ys.min() / 720, xs.max() / 1280, ys.max() / 720]
    head = [float(np.mean(xs[ys < 720 * 0.47])) / 1280, 0.36, 1]
    prompts = [{"t": t0, "box": [round(v, 4) for v in box], "points": [head]}]
    d = generate(src, fingerprint(src), t0, t1, fps, prompts, tmp_path, model="base_plus", max_side=640,
                 log=lambda *a: None)
    ms = MaskSequence(d)
    w, h = ms.meta["width"], ms.meta["height"]
    ious = []
    for i in range(0, ms.meta["frames"], 3):
        t = t0 + i / fps
        gt = cv2.resize(tm.presenter_mask(t, 1280, 720).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
        pm = ms.frame(i) > 0.5
        ious.append((pm & gt).sum() / (pm | gt).sum())
    assert min(ious) > 0.9, ious
    assert not ms.meta["flagged_frames"]
    assert generate(src, fingerprint(src), t0, t1, fps, prompts, tmp_path, model="base_plus", max_side=640) == d
