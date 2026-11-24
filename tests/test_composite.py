"""End-to-end compositor: masks only where needed, subject occludes behind-subject text, QA passes, deterministic."""
import json

import cv2
import numpy as np
import pytest

from p1m import testmedia as tm
from p1m.media.probe import probe
from p1m.render.composite import depth_intervals, mask_plan
from p1m.render.pipeline import render
from p1m.timeline import ops
from p1m.timeline.schema import Timeline
from p1m.util import ffmpeg_base, run

pytestmark = pytest.mark.slow


def _cuda():
    try:
        import torch
        return torch.cuda.is_available()
    except Exception:
        return False


def _tl(media, behind=True):
    src = str(media["talk"])
    d = {"project": "comp", "output": {"width": 360, "height": 640, "fps": 30},
         "sources": {"talk": {"path": src, "duration": 12.0, "fps": 30.0}},
         "clips": [{"id": "c1", "source": "talk", "src_in": 1.0, "src_out": 2.5}],
         "captions": {"enabled": False}, "audio": {"dialogue": {"normalize_lufs": -16}},
         "masks": [{"id": "m1", "source": "talk", "src_in": 1.0, "src_out": 2.5, "model": "base_plus",
                    "prompts": [{"t": 1.0, "box": [0.33, 0.25, 0.67, 1.0], "points": [[0.5, 0.36, 1]]}]}]}
    tl = Timeline.model_validate(d)
    # a solid pure-green bar behind the presenter's head (easy to detect in pixels)
    tl = ops.add_graphic(tl, {"id": "bar", "type": "shape", "start": 0.0, "end": 1.5,
                              "layer": "behind_subject" if behind else "foreground", "x": 0.5, "y": 0.36,
                              "width": 0.9, "height": 0.08, "props": {"kind": "rect"}, "style": {"fill": "#00FF00"},
                              "reason": "occlusion probe"})
    return ops.add_effect(tl, "counter_pill", {"start": 0.2, "end": 1.45, "value_to": 6000, "x": 0.3, "y": 0.75})


def test_mask_plan_covers_only_depth_ranges(media):
    tl = _tl(media)
    iv = depth_intervals(tl)
    assert iv == [[0.0, 1.5]]
    plan = mask_plan(tl, iv)
    assert [m.id for m in plan] == ["m1"]  # explicit mask covering the range is reused (manual prompts)


@pytest.mark.skipif(not _cuda(), reason="needs CUDA (SAM 2)")
def test_subject_occludes_behind_subject_graphics(media, tmp_path):
    out_b, out_f = tmp_path / "behind.mp4", tmp_path / "front.mp4"
    rb = render(_tl(media, True), out_b, media["dir"], mode="final", log=lambda *a: None)
    rf = render(_tl(media, False), out_f, media["dir"], mode="final", log=lambda *a: None)
    assert rb["validation"]["ok"], rb["validation"]
    assert rb["renderer"] == "remotion" and rb["composite"]["subject_frames"] >= 40
    assert not rb["composite"]["warnings"]

    def frame(p, t):
        raw = run(ffmpeg_base() + ["-ss", f"{t}", "-i", str(p), "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                   "-"]).stdout
        return np.frombuffer(raw, np.uint8).reshape(640, 360, 3).astype(int)
    t = 0.6
    fb, ff = frame(out_b, t), frame(out_f, t)
    # presenter's head region (analytic geometry, mapped from 1280x720 cover-crop into 360x640)
    head = cv2.resize(tm.presenter_mask(1.0 + t, 1280, 720).astype(np.uint8), (1138, 640),
                      interpolation=cv2.INTER_NEAREST)[:, 389:749] > 0
    band = np.zeros((640, 360), bool)
    band[int(640 * 0.36 - 640 * 0.04) + 3:int(640 * 0.36 + 640 * 0.04) - 3, 30:330] = True
    inside = band & cv2.erode(head.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
    outside = band & ~cv2.dilate(head.astype(np.uint8), np.ones((7, 7), np.uint8)).astype(bool)
    green = lambda img: (img[..., 1] > 200) & (img[..., 0] < 80) & (img[..., 2] < 80)
    assert green(ff)[inside].mean() > 0.95          # in front: the bar covers the head
    assert green(fb)[inside].mean() < 0.05          # behind: the head covers the bar
    assert green(fb)[outside].mean() > 0.95         # ... and the bar is still there around the head


@pytest.mark.skipif(not _cuda(), reason="needs CUDA (SAM 2)")
def test_composite_render_is_deterministic(media, tmp_path):
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    tl = _tl(media)
    render(tl, a, media["dir"], mode="final", validate=False, log=lambda *x: None)
    render(tl, b, media["dir"], mode="final", validate=False, log=lambda *x: None)

    def frames(p):
        return run(ffmpeg_base() + ["-i", str(p), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]).stdout
    fa, fb = np.frombuffer(frames(a), np.uint8).astype(int), np.frombuffer(frames(b), np.uint8).astype(int)
    assert fa.shape == fb.shape and np.abs(fa - fb).mean() < 0.5  # identical up to encoder noise
