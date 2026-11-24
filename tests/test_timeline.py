import json

import numpy as np
import pytest
from pydantic import ValidationError

from p1m.captions.build import build_items, rebuild_captions, to_srt, to_vtt, words_on_timeline
from p1m.render.camera import affine_for, camera_at, ease
from p1m.timeline import ops
from p1m.timeline.schema import CaptionStyle, Timeline, json_schema
from p1m.timeline.store import TimelineStore


def make_tl(**kw) -> Timeline:
    d = {"project": "t", "sources": {"s": {"path": "s.mp4", "duration": 12.0}},
         "clips": [{"id": "a", "source": "s", "src_in": 3.0, "src_out": 5.47},
                   {"id": "b", "source": "s", "src_in": 6.3, "src_out": 9.0}]}
    d.update(kw)
    return Timeline.model_validate(d)


# ---------------------------------------------------------------- schema
def test_schema_defaults_and_duration():
    tl = make_tl()
    assert tl.output.aspect == "9:16" and abs(tl.duration - 5.17) < 1e-9
    assert tl.clip_starts() == [0.0, 2.4699999999999998] or abs(tl.clip_starts()[1] - 2.47) < 1e-9


@pytest.mark.parametrize("bad", [
    {"clips": [{"id": "a", "source": "nope", "src_in": 0, "src_out": 1}]},
    {"clips": [{"id": "a", "source": "s", "src_in": 2, "src_out": 1}]},
    {"clips": [{"id": "a", "source": "s", "src_in": 0, "src_out": 13}]},
    {"camera": [{"id": "c", "kind": "punch_in", "start": 1, "end": 2, "reason": ""}]},
    {"camera": [{"id": "c", "kind": "punch_in", "start": 1, "end": 2, "reason": "x1"},
                {"id": "d", "kind": "punch_in", "start": 1.5, "end": 2.5, "reason": "x2"}]},
    {"camera": [{"id": "c", "kind": "keyframes", "start": 1, "end": 2, "reason": "pan"}]},
    {"output": {"width": 1081, "height": 1920}},
    {"captions": {"items": [{"id": "x", "start": 0, "end": 99, "words": []}]}},
])
def test_schema_rejects_invalid(bad):
    with pytest.raises(ValidationError):
        make_tl(**bad)


def test_json_schema_export_validates_a_timeline():
    import jsonschema
    schema = json_schema()
    jsonschema.validate(json.loads(make_tl().model_dump_json()), schema)


# ---------------------------------------------------------------- store
def test_store_versions_diff_revert(project):
    st = TimelineStore(project)
    v1 = st.save(make_tl(), "first")
    v2 = st.save(ops.add_camera_move(v1, kind="push_in", start=0, end=2, to_scale=1.1, reason="hook"), "zoom")
    assert (v1.version, v2.version, v2.meta.parent_version) == (1, 2, 1)
    diff = st.diff(1, 2)
    assert any(d.startswith("+ .camera[cam001]") for d in diff) and len(diff) == 1
    v3 = st.revert(1)
    assert v3.version == 3 and v3.camera == [] and st.load(2).camera  # nothing overwritten
    assert [h["version"] for h in st.history()] == [1, 2, 3]


# ---------------------------------------------------------------- camera maths
def test_easing_endpoints():
    for k in ("linear", "ease_in", "ease_out", "ease_in_out", "ease_out_back", "spring"):
        assert abs(ease(k, 0)) < 1e-9 and abs(ease(k, 1) - 1) < 1e-9
    assert max(ease("spring", x / 100) for x in range(101)) > 1.0  # overshoot


def test_affine_anchor_stays_fixed_and_no_borders():
    sw, sh, w, h = 1920, 1080, 1080, 1920
    anchor = (0.5, 0.4)
    m1 = affine_for(sw, sh, w, h, (0.5, 0.5), 1.0, anchor)
    m2 = affine_for(sw, sh, w, h, (0.5, 0.5), 1.3, anchor)
    inv1 = np.linalg.inv(np.vstack([m1, [0, 0, 1]]))
    src_pt = inv1 @ np.array([anchor[0] * w, anchor[1] * h, 1])
    out2 = m2 @ src_pt
    assert np.allclose(out2, [anchor[0] * w, anchor[1] * h], atol=1e-6)
    for m in (m1, m2):
        inv = np.linalg.inv(np.vstack([m, [0, 0, 1]]))
        for corner in ([0, 0, 1], [w, 0, 1], [0, h, 1], [w, h, 1]):
            x, y, _ = inv @ np.array(corner)
            assert -1e-6 <= x <= sw + 1e-6 and -1e-6 <= y <= sh + 1e-6


def test_affine_clamps_edge_anchor():
    m = affine_for(1920, 1080, 1080, 1920, (0.5, 0.5), 1.5, (0.0, 0.0))
    inv = np.linalg.inv(np.vstack([m, [0, 0, 1]]))
    x, y, _ = inv @ np.array([0, 0, 1])
    assert x >= -1e-6 and y >= -1e-6


def test_camera_punch_ramps_then_holds():
    tl = ops.add_camera_move(make_tl(), kind="punch_in", start=1.0, end=2.0, to_scale=1.2, easing="linear",
                             ramp=0.1, reason="emphasis")
    assert camera_at(tl, 0.99)[0] == 1.0
    assert abs(camera_at(tl, 1.05)[0] - 1.1) < 1e-6
    assert abs(camera_at(tl, 1.5)[0] - 1.2) < 1e-9
    assert camera_at(tl, 2.0)[0] == 1.0


# ---------------------------------------------------------------- captions
def test_words_follow_the_cut(transcript):
    tl = make_tl()
    words = words_on_timeline(tl, {"s": transcript})
    texts = [w["text"] for w in words]
    assert texts[0] == "This" and "um" not in texts and texts[-1] == "views."
    it = next(w for w in words if w["text"] == "It")
    assert abs(it["start"] - (2.47 + 6.4 - 6.3)) < 1e-6


def test_caption_pages_respect_limits_and_sentences(transcript):
    tl = make_tl()
    items = build_items(words_on_timeline(tl, {"s": transcript}), CaptionStyle(max_words=3, max_chars=14),
                        timeline_end=tl.duration)
    for a, b in zip(items, items[1:]):
        assert a.end <= b.start + 1e-9
    assert all(len(i.words) <= 3 for i in items)
    # the price stays with its unit on one page (page was full after "$1.2" -> the number is carried over)
    price = next(i for i in items if any(w.text == "$1.2" for w in i.words))
    assert [w.text for w in price.words] == ["$1.2", "million"]
    nxt = items[items.index(price) + 1]
    assert nxt.words[0].text == "It"  # sentence break after "million."
    emph = [w.text for i in items for w in i.words if w.emphasis]
    assert "$1.2" in emph and "million" in emph
    srt, vtt = to_srt(items), to_vtt(items)
    assert srt.startswith("1\n00:00:00,") and vtt.startswith("WEBVTT")


def test_ass_generation_modes(transcript):
    from p1m.captions.ass import build_ass, safe_rect
    tl = rebuild_captions(make_tl(), {"s": transcript})
    for mode in ("highlight", "karaoke", "word", "phrase"):
        t2 = ops.set_caption_style(tl, mode=mode)
        ass = build_ass(t2)
        ev = [l for l in ass.splitlines() if l.startswith("Dialogue:")]
        assert ev
        if mode == "karaoke":
            assert "\\kf" in ass and len(ev) == len(tl.captions.items)
        if mode == "highlight":
            assert len(ev) >= sum(len(i.words) for i in tl.captions.items) - 1
    x0, y0, x1, y1 = safe_rect(tl.output, "tiktok")
    assert y1 == 1920 - 480 and x1 == 1080 - 150
    # every caption position sits inside the safe zone
    import re
    for m in re.finditer(r"\\pos\(([\d.]+),([\d.]+)\)", build_ass(tl)):
        x, y = float(m.group(1)), float(m.group(2))
        sx0, sy0, sx1, sy1 = safe_rect(tl.output, tl.captions.style.platform)
        assert sx0 <= x <= sx1 and sy0 <= y <= sy1


# ---------------------------------------------------------------- ops
def test_find_and_zoom_on_word(transcript):
    tl = make_tl()
    trs = {"s": transcript}
    hits = ops.find_words(tl, trs, "ocean views")
    assert len(hits) == 1
    t2 = ops.zoom_on_word(tl, trs, "ocean views", kind="push_in", scale=1.1)
    assert len(t2.camera) == 1 and "ocean views" in t2.camera[0].reason
    assert t2.clips == tl.clips  # only the camera track changed


def test_sfx_add_remove(transcript):
    tl = ops.add_sfx(make_tl(), "w.wav", 3.0, tag="whoosh")
    tl = ops.add_sfx(tl, "p.wav", 4.5, tag="pop")
    t2, removed = ops.remove_sfx_near(tl, 3.1)
    assert removed == ["sfx001"] and [s.id for s in t2.audio.sfx] == ["sfx002"]
    with pytest.raises(Exception):
        ops.remove_sfx_near(t2, 1.0)


def test_tighten_pacing_keeps_every_word(transcript):
    trs = {"s": transcript}
    loose = Timeline.model_validate({**make_tl().model_dump(), "clips": [
        {"id": "a", "source": "s", "src_in": 2.9, "src_out": 10.7}]})
    loose = rebuild_captions(loose, trs)
    loose = ops.zoom_on_word(loose, trs, "pool", scale=1.2)
    tight = ops.tighten_pacing(loose, trs, max_gap=0.25)
    assert tight.duration < loose.duration - 1.0
    w_before = [w["text"] for w in words_on_timeline(loose, trs)]
    w_after = [w["text"] for w in words_on_timeline(tight, trs)]
    assert w_before == w_after
    # the punch-in still lands on "pool"
    pool = ops.find_words(tight, trs, "pool")[0]
    assert abs(tight.camera[0].start - (pool["start"] - 0.05)) < 0.02


def test_remove_clip_drops_its_captions(transcript):
    trs = {"s": transcript}
    tl = rebuild_captions(make_tl(), trs)
    t2 = ops.remove_clip(tl, "a")
    texts = [w.text for i in t2.captions.items for w in i.words]
    assert "million" not in texts and "views" in texts and abs(t2.captions.items[0].start - 0.1) < 1e-6
