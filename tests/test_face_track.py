"""Face Tracking effect (2026-12-13): the Bold reel's face lock as an Editor effect. Layouts are planned on the locked
head, the plan ends with lock_face, and styles with their own framing skip it."""
import pytest

from p1m.recipes import effects as fx
from p1m.recipes.beats import load_beats
from p1m.recipes.catalog import catalog
from p1m.recipes.context import Ctx
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline


class _Proj:
    def __init__(self, root):
        self.root, self.meta = root, {"sources": {"s": {"probe": {"video": {"width": 1920, "height": 1080}}}}}

    def dir(self, key):
        return self.root / key


def _ctx(tmp_path):
    ws = [{"text": t, "start": 0.2 + 0.4 * i, "end": 0.5 + 0.4 * i} for i, t in enumerate("this home just sold".split())]
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "c001", "source": "s", "src_in": 0.0, "src_out": 4.0}],
                                  "captions": {"items": [{"id": "cap000", "start": 0.2, "end": 1.8, "words": ws}]},
                                  "output": {"width": 1080, "height": 1920}})
    words = [{"i": i, "text": w["text"], "start": w["start"], "end": w["end"]} for i, w in enumerate(ws)]
    return Ctx(project=_Proj(tmp_path), tl=tl, words=words, end=4.0, width=1080, height=1920, cuts=[]), tl


def test_head_is_planned_where_the_lock_puts_it(tmp_path, monkeypatch):
    import p1m.analysis.tracking as tracking
    monkeypatch.setattr(tracking, "subject_at", lambda tr, t: {"person": [0.55, 0.2, 0.75, 1.0],
                                                               "face": {"x": 0.65, "y": 0.35, "r": 0.04}})
    ctx, _ = _ctx(tmp_path)
    ctx._tracks["s"] = {"samples": [1]}
    before = ctx.head(1.0)
    # the nose (source 0.65, 0.37) is held at (0.5, 0.44) with a 1.2 base zoom
    ctx.face_lock = {"at": (0.5, 0.44), "smoothing": 0.4, "zoom": {"c001": 1.2},
                     "paths": {"s": {"fps": 10, "samples": [[0.0, 0.65, 0.37, 0.0, 1.0], [4.0, 0.65, 0.37, 0.0, 1.0]]}}}
    ctx._head_cache.clear()
    h = ctx.head(1.0)
    assert abs(h.x - 0.5) < 1e-6 and abs(h.face_y - (0.44 - 0.02 * 1080 * 1.2 * (1920 / 1080) / 1920)) < 1e-6
    assert h.face_r > before.face_r                                    # the lock zooms in
    assert abs(before.x - 0.5) > 0.1                                   # unlocked, the face was off-centre


def test_effect_ends_the_plan_with_a_face_lock(tmp_path):
    ctx, tl = _ctx(tmp_path)
    ctx.face_lock = {"at": (0.5, 0.44), "smoothing": 0.4, "zoom": {}, "paths": {}}
    fx.apply(ctx, load_beats(ctx, None, "balanced"), ["subtle_zoom", "face_track"], "balanced")
    assert ctx.steps[-1]["op"] == "lock_face" and ctx.steps[-1]["args"]["at"] == [0.5, 0.44]
    res, _ = apply_batch(tl, {}, {"steps": ctx.steps})
    assert res.camera and all(m.lock is not None for m in res.camera)


def test_no_lock_without_a_tracked_face(tmp_path):
    ctx, _ = _ctx(tmp_path)
    fx.apply(ctx, load_beats(ctx, None, "balanced"), ["face_track"], "balanced")
    assert not any(s["op"] == "lock_face" for s in ctx.steps)


def test_catalog_offers_face_tracking_as_a_camera_effect():
    e = next(e for e in catalog()["effects"] if e["id"] == "face_track")
    assert e["kind"] == "camera" and e["label"] == "Face Tracking"
