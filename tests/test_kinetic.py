"""Kinetic toolkit (p1m.graphics.kinetic): camera rig, word moves, knock-aways - valid timeline elements."""
import pytest

from p1m.graphics.kinetic import Scene, beat_times, _value_at
from p1m.timeline.schema import Element


def _scene():
    sc = Scene("s1", 2.0, 4.4, reason="test scene")
    sc.camera(push=(1.0, 1.1), orbit=(-12, 8), dutch=(-2, 2))
    sc.enter_camera("flip")
    sc.exit_camera("whip_left")
    a = sc.word("WHAT IF", 2.0, x=0.16, y=0.55, size=0.07, rotation=-90, move="side_rise")
    b = sc.word("you could give", 2.6, y=0.42, size=0.08, move="slam")
    c = sc.hit("child", 3.2, from_="right", knocks=b, y=0.42, size=0.16)
    return sc, a, b, c


def test_scene_builds_a_valid_camera_group():
    sc, *_ = _scene()
    g = sc.build()
    el = Element.model_validate(g)                       # schema-valid, incl. children
    assert el.type == "group" and el.perspective == 1100 and len(el.children) == 3
    assert all(0 <= ch.start < ch.end <= sc.dur + 1e-6 for ch in el.children)   # group-relative times
    props = {k for kf in g["keyframes"] for k in kf if k not in ("t", "easing")}
    assert {"scale", "rotate_y", "rotation"} <= props
    assert el.enter.motion_blur and el.exit.motion_blur


def test_hit_lands_exactly_when_the_victim_is_knocked():
    sc, a, b, c = _scene()
    land = c.start + c.el["enter"]["duration"] - 0.12          # entrance (d) ends at the hit time
    assert abs(land - 3.2) < 1e-6
    t_hit = 3.2 - 0.18 * (1 - 0.45)                            # victim flies from CONTACT, before the landing
    flight = [k for k in b.el["keyframes"] if k["t"] >= t_hit - b.start - 1e-6]
    assert flight and flight[-1]["opacity"] == 0.0 and flight[-1]["x"] < 0      # knocked LEFT (hitter came from right)
    assert b.el["end"] == pytest.approx(t_hit + 0.34 + 0.02, abs=1e-3) and b.el["exit"]["motion_blur"]
    assert any(abs(t - t_hit) < 1e-3 and k == "impact" for t, k in sc.cues)


def test_sideways_word_keeps_its_rotation_and_rises():
    sc, a, *_ = _scene()
    ys = [k["y"] for k in a.el["keyframes"] if "y" in k]
    assert a.el["rotation"] == -90 and ys[0] > 1.0 and abs(ys[-1] - 0.55) < 1e-6


def test_camera_shake_returns_to_the_track():
    sc = Scene("s", 0, 2, reason="shake")
    sc.camera(push=(1.0, 1.2))
    sc.shake(1.0)
    after = _value_at(sc.cam, "scale", 1.0 + 0.24, 1.0)
    assert abs(after - 1.1) < 0.02                       # back on the push line after the wobble


def test_transition_owns_its_window():
    sc = Scene("s", 0, 2, reason="zoom")
    sc.camera(push=(1.0, 1.2))
    sc.enter_camera("zoom", dur=0.2)
    at0 = [k for k in sc.cam if "scale" in k and k["t"] == 0]
    assert len(at0) == 1 and at0[0]["scale"] == pytest.approx(0.35)


def test_beat_grid():
    assert beat_times(120, 3, 0.5) == [0.5, 1.0, 1.5]


def test_cues_become_group_sfx():
    sc, *_ = _scene()
    g = sc.build(sfx={"impact": {"path": "impact.wav", "gain_db": -16}, "whoosh": {"path": "w.mp3", "offset": -0.1}})
    el = Element.model_validate(g)
    ons = [(float(c.on), c.path) for c in el.sfx]
    assert (round(3.2 - 0.18 * 0.55 - 2.0, 3), "impact.wav") in [(round(o, 3), p) for o, p in ons]   # at contact
    assert all(0 <= o < sc.dur for o, _ in ons) and any(p == "w.mp3" for _, p in ons)
