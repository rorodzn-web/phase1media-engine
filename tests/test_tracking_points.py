"""Point tracking against a known trajectory, and the composition schema / effect library basics."""
import numpy as np
import pytest

from p1m.analysis.points import point_at, track_point
from p1m.graphics.effects import META
from p1m.timeline import ops
from p1m.timeline.schema import Timeline


def eye(t, w=1280, h=720):
    cx = w * (0.5 + 0.04 * np.sin(2 * np.pi * t / 6))
    cy = h * 0.36 + 6 * np.sin(2 * np.pi * t * 0.7)
    return (cx - h * 0.04) / w, (cy - 10) / h


def test_point_tracker_follows_known_trajectory(media):
    t = 1.0
    x, y = eye(t)
    tr = track_point(media["talk"], t, x, y, 0.5, 3.0, width=640, radius=0.025)
    errs = []
    for ts in np.arange(0.6, 2.9, 0.25):
        px, py = point_at({"p": tr}, "p", float(ts))
        ex, ey = eye(float(ts))
        errs.append(max(abs(px - ex), abs(py - ey) * 720 / 1280))
    assert max(errs) < 0.01, errs  # < 1 % of frame width over 2.5 s, forwards and backwards
    assert tr["lost_frames"] == 0


def _tl():
    return Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                    "clips": [{"id": "c", "source": "s", "src_in": 0, "src_out": 10}]})


def test_every_effect_example_builds_a_valid_composition():
    for eid, m in META.items():
        tl = ops.add_effect(_tl(), eid, m["example"])
        assert tl.graphics and all(g.effect == eid for g in tl.graphics), eid
        for g in tl.graphics:
            assert g.reason and all(e.id.startswith(g.id.split("_")[0] + "_") for e in g.walk())


def test_effect_ops_add_update_shift_remove():
    tl = ops.add_effect(_tl(), "counter_pill", {"start": 1, "end": 4, "value_to": 6000, "label": "followers"})
    tl = ops.add_effect(tl, "neon_arc", {"start": 1, "end": 4})
    ids = [g.id for g in tl.graphics]
    assert ids[0].startswith("fx001_") and ids[-1].startswith("fx002_")
    tl = ops.update_graphic(tl, "fx001_num", {"props": {"to": 6500}})
    num = next(e for g in tl.graphics for e in g.walk() if e.id == "fx001_num")
    assert num.props["to"] == 6500 and num.props["from"] == 0  # deep merge keeps other props
    tl = ops.shift_graphic(tl, "fx002", 0.5)
    assert next(g for g in tl.graphics if g.id.startswith("fx002")).start == 1.5
    tl = ops.remove_graphic(tl, "fx001")
    assert all(not g.id.startswith("fx001") for g in tl.graphics)


def test_schema_rejects_bad_compositions():
    with pytest.raises(Exception):  # child outlives parent
        ops.add_graphic(_tl(), {"id": "g", "type": "group", "start": 0, "end": 1, "reason": "test group",
                                "children": [{"id": "c", "type": "text", "start": 0, "end": 2, "reason": "child"}]})
    with pytest.raises(Exception):  # no reason
        ops.add_graphic(_tl(), {"id": "g", "type": "text", "start": 0, "end": 1})
    with pytest.raises(Exception):  # beyond the timeline
        ops.add_graphic(_tl(), {"id": "g", "type": "text", "start": 0, "end": 20, "reason": "too long"})


def test_effect_defaults_respect_platform_safe_zones():
    """No effect's default/example placement may put text in the Reels UI zones (the render would warn)."""
    from p1m.render.composite import safe_zone_issues
    for eid, m in META.items():
        tl = ops.add_effect(_tl(), eid, m["example"])
        assert not safe_zone_issues(tl), (eid, safe_zone_issues(tl))
