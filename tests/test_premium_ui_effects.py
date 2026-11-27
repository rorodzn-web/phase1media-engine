"""Premium Reel UI / depth effects: neon_pill_list, glass_notification, hologram_ghost, countdown_screen
(+ the quad pin they rely on: schema field, compositor corner tracks, Remotion quad maths)."""
import json
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from p1m.graphics.effects import META, build
from p1m.render.composite import QUAD_KEY, track_specs
from p1m.timeline import ops
from p1m.timeline.schema import Element, Timeline

NEW = ("neon_pill_list", "glass_notification", "hologram_ghost", "countdown_screen")
ROOT = Path(__file__).resolve().parents[1] / "remotion"
runner = shutil.which("tsx", path=str(ROOT / "node_modules" / ".bin")) or shutil.which("tsx")


def _tl(dur=12.0) -> Timeline:
    return Timeline.model_validate({
        "project": "t", "output": {"width": 1080, "height": 1920, "fps": 30},
        "sources": {"s": {"path": "x.mp4", "duration": dur, "fps": 30.0}},
        "clips": [{"id": "c1", "source": "s", "src_in": 0.0, "src_out": dur}], "captions": {"enabled": False}})


def _kid(group: dict, name: str) -> dict:
    return next(c for c in group["children"] if c["id"] == name or c["id"].endswith("_" + name))


@pytest.mark.parametrize("eid", NEW)
def test_registry_example_builds_into_a_valid_timeline(eid):
    tl = ops.add_effect(_tl(40), eid, META[eid]["example"])
    assert tl.graphics and all(g.effect == eid for g in tl.graphics)


# ------------------------------------------------------------------ neon pills
def test_neon_pills_build_order_and_group_exit():
    items = [{"text": "Marketing Plan", "start": 1.0, "x": 0.27, "y": 0.4},
             {"text": "Strategy", "start": 2.3, "x": 0.74, "y": 0.58}]
    out = build("neon_pill_list", {"end": 5.0, "items": items})
    assert [g["start"] for g in out] == [1.0, 2.3]          # each pill starts on its own word
    assert max(g["end"] for g in out) - min(g["end"] for g in out) <= 0.1  # the group leaves together
    for g in out:
        ring, dot, cap, lab = (_kid(g, k) for k in ("ring", "dot", "capsule", "label"))
        # ring -> dot -> capsule -> label, all inside ~0.5 s
        assert ring["start"] < dot["start"] < cap["start"] < lab["start"] <= 0.5
        assert lab["start"] + lab["enter"]["duration"] <= 0.5 + 1e-6
        assert cap["enter"]["preset"] == "grow" and cap["props"]["kind"] == "pill"
        assert ring["props"]["kind"] == "circle" and ring["style"]["stroke"]["color"] == "#FF35BE"
        assert cap["style"]["fill"] == "#080808" and cap["style"]["glow"]["color"] == "#D600FF"
        assert 2 <= cap["style"]["stroke"]["width"] <= 3
        assert lab["props"]["spans"][0]["color"] == "#FFFFFF" and lab["props"]["spans"][0]["weight"] >= 700
        # reverse exit: label leaves first, then the capsule shrinks, the dot goes last
        assert lab["exit"]["delay"] > cap["exit"]["delay"] > dot["exit"]["delay"] == 0
        # the dot is a circle: its width (fraction of the pill) times the pill width equals the pill height in W units
        assert dot["width"] * g["width"] == pytest.approx(g["height"] * 16 / 9, rel=0.01)
    assert out[0]["width"] > out[1]["width"]                  # longer label, wider pill


def test_neon_pills_need_a_start_per_item_and_room_to_build():
    with pytest.raises(ValueError):
        build("neon_pill_list", {"end": 3, "items": [{"text": "A", "x": 0.3, "y": 0.4}]})
    with pytest.raises(ValueError):
        build("neon_pill_list", {"end": 1.5, "items": [{"text": "A", "start": 1.0, "x": 0.3, "y": 0.4}]})


# ------------------------------------------------------------------ glass notification
def test_glass_notification_look_and_motion():
    g = build("glass_notification", {"start": 1, "end": 4, "name": "Your Name",
                                      "body": "You may need another agent if they keep suggesting you overprice",
                                      "avatar": "media/avatar.jpg"})[0]
    assert (g["width"], g["height"]) == (0.70, 0.065)
    bg = _kid(g, "bg")
    assert bg["props"]["kind"] == "pill" and bg["style"]["glass"]["blur"] > 0
    assert bg["enter"]["preset"] == "grow" and bg["enter"]["duration"] <= 0.25   # pops open in a few frames
    assert bg["exit"]["preset"] == "grow"                                        # collapses back to a pill
    assert _kid(g, "avatar")["type"] == "media"
    body = _kid(g, "text")["props"]["spans"][1]["text"]
    assert body.endswith("…") and len(body) <= 40
    xs = [k["x"] for k in g["keyframes"]]
    assert xs[0] != xs[1] and abs(xs[1] - xs[0]) <= 0.1                         # slow drift
    no_avatar = build("glass_notification", {"start": 1, "end": 4, "name": "kelsie", "body": "Hi"})[0]
    assert _kid(no_avatar, "initial")["props"]["spans"][0]["text"] == "K"


# ------------------------------------------------------------------ hologram ghost
def test_hologram_ghost_defaults_match_the_reference():
    g = build("hologram_ghost", {"start": 0.5, "end": 3.0, "src": "media/ghost.png"})[0]
    assert g["type"] == "media" and g["layer"] == "background"
    assert g["opacity"] == pytest.approx(0.8)
    sl = g["style"]["scanlines"]
    assert sl["period"] == pytest.approx(0.0047) and sl["fade_bottom"] == pytest.approx(0.15)
    assert g["props"]["mosaic"]["in"] == pytest.approx(0.33) and g["props"]["mosaic"]["out"] > 0
    assert g["props"]["position"].endswith("100%")  # bottom-aligned: the bottom fade lands on the cut-out
    with pytest.raises(ValueError):
        build("hologram_ghost", {"start": 0, "end": 3, "src": "x.png", "layer": "overlay"})
    with pytest.raises(ValueError):
        build("hologram_ghost", {"start": 0, "end": 0.5, "src": "x.png"})


# ------------------------------------------------------------------ countdown on a screen quad
CORNERS = [[0.05, 0.62], [0.36, 0.63], [0.36, 0.78], [0.05, 0.77]]


def test_countdown_ticks_from_the_start_value_to_zero_in_real_time():
    g = build("countdown_screen", {"start": 4.0, "end": 35.0, "seconds": 30, "corners": CORNERS})[0]
    d, ring = _kid(g, "digits"), _kid(g, "ring")
    assert (d["props"]["from"], d["props"]["to"]) == (30, 0)
    assert d["props"]["duration"] == 30 and d["props"]["easing"] == "linear"    # one digit per real second
    assert d["props"]["format"] == "mm:ss" and d["props"]["rounding"] == "ceil"
    assert ring["props"]["progress"] == [1, 0] and ring["props"]["duration"] == 30
    assert ring["style"]["color"].upper() == "#F0B0C0"
    # the unwarped box has the screen's proportions (W units: 0.31 wide; H units: 0.15 tall)
    assert g["width"] == pytest.approx(0.31, abs=0.01) and g["height"] == pytest.approx(0.15, abs=0.01)
    assert g["quad"]["corners"] == CORNERS
    with pytest.raises(ValueError):
        build("countdown_screen", {"start": 0, "end": 5})


def test_quad_schema_validation():
    base = {"id": "q", "type": "group", "start": 0, "end": 1, "reason": "screen pin", "width": 0.3, "height": 0.1}
    Element.model_validate({**base, "quad": {"corners": CORNERS}})
    Element.model_validate({**base, "quad": {"targets": ["point:a", "point:b", "point:c", "point:d"]}})
    for bad in ({"corners": CORNERS[:3]}, {}, {"targets": ["point:a"]}):
        with pytest.raises(ValueError):
            Element.model_validate({**base, "quad": bad})
    with pytest.raises(ValueError):  # a quad needs its unwarped box size
        Element.model_validate({**{k: v for k, v in base.items() if k != "width"}, "quad": {"corners": CORNERS}})


def test_track_specs_resolve_quad_corners():
    tgts = ["point:tl", "point:tr", "point:br", "point:bl"]
    tl = ops.add_effect(_tl(), "countdown_screen", {"start": 1, "end": 9, "seconds": 5, "targets": tgts})
    tl = ops.add_effect(tl, "countdown_screen", {"start": 1, "end": 9, "seconds": 5, "targets": tgts,
                                                 "corners": CORNERS})
    specs = track_specs(tl)
    a, b = tl.graphics[0].id, tl.graphics[1].id
    for i, t in enumerate(tgts):
        trk, s, e, required = specs[QUAD_KEY.format(id=a, i=i)]
        assert trk.target == t and (s, e) == (1, 9) and required          # no static fallback -> required
        assert specs[QUAD_KEY.format(id=b, i=i)][3] is False              # static corners are the fallback


@pytest.mark.skipif(runner is None, reason="tsx not installed (cd remotion && npm install)")
def test_quad_ts_matches_opencv_homography():
    out = json.loads(subprocess.run([runner, "quad.parity.ts"], cwd=ROOT, capture_output=True, text=True,
                                    check=True).stdout)
    cases = [([[100, 200], [500, 220], [520, 480], [90, 450]], 400, 260),
             ([[0, 0], [300, 0], [300, 200], [0, 200]], 300, 200),
             ([[54, 1190], [389, 1210], [395, 1500], [60, 1470]], 389, 250)]
    for ts, (q, w, h) in zip(out, cases):
        M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32(q))
        a, b, c, d, e, f, g, hh = ts
        assert np.allclose([a, b, c, d, e, f, g, hh], [M[0, 0], M[0, 1], M[0, 2], M[1, 0], M[1, 1], M[1, 2],
                                                     M[2, 0], M[2, 1]], rtol=1e-5, atol=1e-7)
