"""Face lock (nose-held camera, the Bold style's stabilizer look) + captions that follow the head."""
import numpy as np
import pytest

from p1m.analysis.facelock import _correction, lock_at, smoothed
from p1m.render.camera import affine_for, lock_zoom_needed
from p1m.timeline.schema import Timeline


def _apply(M, x, y):
    return M @ np.array([x, y, 1.0])


@pytest.mark.parametrize("roll", [0.0, 5.0, -3.0])
def test_lock_puts_the_nose_exactly_on_the_lock_point(roll):
    sw, sh, ow, oh = 1080, 1920, 1080, 1920
    pts = [(0.42, 0.35), (0.55, 0.38), (0.47, 0.33)]
    z = lock_zoom_needed(sw, sh, ow, oh, pts, (0.5, 0.42), [roll] * len(pts))
    for p in pts:
        M = affine_for(sw, sh, ow, oh, (0.5, 0.5), z, (0.5, 0.5), "cover", lock=(p, (0.5, 0.42)), roll=roll)
        assert np.allclose(_apply(M, p[0] * sw, p[1] * sh), (0.5 * ow, 0.42 * oh), atol=1e-6)
        # the whole output stays inside the source (no border) at the needed zoom
        Mi = np.linalg.inv(np.vstack([M, [0, 0, 1]]))
        for cx, cy in [(0, 0), (ow, 0), (0, oh), (ow, oh)]:
            u, v, _ = Mi @ np.array([cx, cy, 1.0])
            assert -1e-6 <= u <= sw + 1e-6 and -1e-6 <= v <= sh + 1e-6


def test_lock_gives_way_at_the_edges_below_the_needed_zoom():
    sw, sh, ow, oh = 1080, 1920, 1080, 1920
    p = (0.40, 0.35)
    z = lock_zoom_needed(sw, sh, ow, oh, [p], (0.5, 0.42))
    assert z > 1.0
    M = affine_for(sw, sh, ow, oh, (0.5, 0.5), 1.0, (0.5, 0.5), "cover", lock=(p, (0.5, 0.42)))
    x, _ = _apply(M, p[0] * sw, p[1] * sh)
    assert abs(x - 0.5 * ow) > 10  # clamped: never shows a border
    assert np.allclose(M[:, :2], np.eye(2))  # zoom 1 cover of a same-aspect source = the whole frame


def test_lock_in_16x9_source_to_9x16_output():
    sw, sh, ow, oh = 1920, 1080, 1080, 1920
    pts = [(0.30, 0.40), (0.36, 0.42)]
    z = lock_zoom_needed(sw, sh, ow, oh, pts, (0.5, 0.42))
    for p in pts:
        M = affine_for(sw, sh, ow, oh, (0.5, 0.5), z, (0.5, 0.5), "cover", lock=(p, (0.5, 0.42)))
        assert np.allclose(_apply(M, p[0] * sw, p[1] * sh), (540, 0.42 * 1920), atol=1e-6)


def test_lock_without_lock_is_unchanged():
    a = affine_for(1920, 1080, 1080, 1920, (0.3, 0.5), 1.3, (0.5, 0.36), "cover")
    b = affine_for(1920, 1080, 1080, 1920, (0.3, 0.5), 1.3, (0.5, 0.36), "cover", lock=None, roll=7.0)
    assert np.array_equal(a, b)


def _path(n=96, fps=24.0):
    t = np.arange(n) / fps
    return {"fps": fps, "samples": [[float(tt), 0.5 + 0.05 * np.sin(tt * 3), 0.36 + 0.01 * np.cos(tt * 2),
                                     2.0 * np.sin(tt), True] for tt in t]}


def test_lock_path_interpolation_and_smoothing():
    p = _path()
    s = p["samples"]
    x, y, r = lock_at(p, (s[10][0] + s[11][0]) / 2)
    assert x == pytest.approx((s[10][1] + s[11][1]) / 2)
    assert lock_at(p, -5)[0] == pytest.approx(s[0][1])
    sm = smoothed(p, 0.5)
    raw = np.array([q[1] for q in s])
    low = np.array([q[1] for q in sm["samples"]])
    assert np.abs(np.diff(low)).max() < np.abs(np.diff(raw)).max()
    assert smoothed(p, 0.0) is p


def test_correction_rejects_a_single_outlier_anchor():
    anchors = {0: 1.0, 6: 1.0, 12: 40.0, 18: 1.0, 24: 1.0}
    c = _correction(25, anchors, 3)
    assert np.abs(c - 1.0).max() < 1e-9


def _tl(**extra) -> Timeline:
    d = {"project": "t", "sources": {"s": {"path": "x.mp4"}},
         "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 4}],
         "captions": {"items": [{"id": "cap001", "start": 0, "end": 1, "words": [{"text": "hi", "start": 0, "end": 1}]}]}}
    d.update(extra)
    return Timeline.model_validate(d)


def test_frame_renderer_holds_the_nose_on_the_lock_point(planned_lock):
    from p1m.render.video import FrameRenderer
    tl, info, res, path = planned_lock
    fr = FrameRenderer(tl, res, info, 270, 480, use_proxies=False, quality="draft", locks={"talk": path})
    seen = 0
    for g, frame, inf in fr.clip_frames(with_info=True):
        if not (0.5 <= g / tl.output.fps < 2.5) or g % 5:
            continue
        x, y, _ = lock_at(path, inf["src_t"])
        ox, oy = _apply(inf["M"], x * inf["dw"], y * inf["dh"])
        assert ox / 270 == pytest.approx(0.5, abs=2e-3) and oy / 480 == pytest.approx(0.42, abs=2e-3)
        seen += 1
    assert seen > 5
    assert fr.lock_report["lock1"]["zoom_needed"] >= 1.0


@pytest.fixture(scope="module")
def planned_lock(media):
    from p1m.media.probe import probe
    from p1m.render.pipeline import make_resolver
    info = probe(media["talk"])
    tl = Timeline.model_validate({
        "project": "lock", "output": {"width": 1080, "height": 1920, "fps": 24},
        "sources": {"talk": {"path": str(media["talk"])}},
        "clips": [{"id": "c1", "source": "talk", "src_in": 0, "src_out": 3}],
        "camera": [{"id": "lock1", "kind": "keyframes", "start": 0.5, "end": 2.5, "keys": [{"t": 0.5, "scale": 1.0}],
                    "lock": {"at": [0.5, 0.42]}, "reason": "hold the nose centred (Bold stabilizer)"}]})
    n = int(info["duration"] * 24)
    path = {"fps": 24.0, "samples": [[i / 24, 0.45 + 0.04 * np.sin(i / 9), 0.35 + 0.02 * np.cos(i / 7), 0.0, True]
                                     for i in range(n)]}
    return tl, {"talk": info}, make_resolver(media["dir"]), path


def test_caption_follow_offsets_and_renderer_choice():
    from p1m.render.composite import CAPTIONS_KEY, caption_follow_offsets, track_specs, uses_remotion
    tl = _tl()
    assert not uses_remotion(tl) and CAPTIONS_KEY not in track_specs(tl)
    tl = _tl(captions={"style": {"follow": {"ref": [0.5, 0.42], "smoothing": 0}},
                       "items": [{"id": "cap001", "start": 0, "end": 1, "words": [{"text": "hi", "start": 0, "end": 1}]}]})
    assert uses_remotion(tl)
    spec = track_specs(tl)[CAPTIONS_KEY]
    assert spec[0].target == "nose" and spec[1] == 0.0 and spec[2] == pytest.approx(tl.duration)
    off = caption_follow_offsets([[0, 0.5, 0.42], [1, 0.53, 0.40]], tl.captions.style.follow, 24)
    assert off == [[0, 0.0, 0.0], [1, 0.03, -0.02]]
    fol = tl.captions.style.follow.model_copy(update={"axes": "x", "strength": 0.5})
    assert caption_follow_offsets([[1, 0.54, 0.30]], fol, 24) == [[1, 0.02, 0.0]]


def test_lock_face_op_locks_moves_and_fills_gaps():
    from p1m.timeline import ops
    tl = _tl()
    tl = ops.add_camera_move(tl, kind="punch_in", start=1.0, end=2.0, to_scale=1.2, reason="punch on the claim")
    tl = ops.lock_face(tl, at=(0.5, 0.44))
    assert all(m.lock and m.lock.at == (0.5, 0.44) for m in tl.camera)
    spans = sorted((m.start, m.end) for m in tl.camera)
    assert spans == [(0.0, 1.0), (1.0, 2.0), (2.0, 4.0)]
    tl = ops.unlock_face(tl, start=1.5, end=1.6)
    assert [m.lock is None for m in sorted(tl.camera, key=lambda m: m.start)] == [False, True, False]


def test_lowpass_is_zero_phase_and_removes_jitter():
    from p1m.render.composite import lowpass, lowpass_track
    fps = 24.0
    n = 120
    ramp = np.linspace(0, 1, n)
    out = lowpass(ramp, 0.5, fps)
    assert np.allclose(out[20:-20], ramp[20:-20], atol=1e-9)  # a steady move is kept exactly: no lag
    rng = np.random.default_rng(1)
    noisy = ramp + rng.normal(0, 0.01, n)
    sm = lowpass(noisy, 0.5, fps)
    assert np.abs(np.diff(sm, 2)).mean() < 0.1 * np.abs(np.diff(noisy, 2)).mean()
    assert lowpass(noisy, 0.0, fps) is noisy
    tr = [[i, float(noisy[i]), 0.5] for i in range(50)] + [[i, float(noisy[i]), 0.5] for i in range(60, n)]
    out = lowpass_track(tr, 0.5, fps)
    assert [p[0] for p in out] == [p[0] for p in tr]  # per contiguous run, frames preserved
    assert abs(out[50][1] - noisy[60]) < 0.05  # the second run starts at its own data, not smeared from the first


def test_caption_follow_smoothing_glides():
    from p1m.render.composite import caption_follow_offsets
    tl = _tl(captions={"style": {"follow": {"ref": [0.5, 0.42], "smoothing": 0.5}},
                       "items": [{"id": "cap001", "start": 0, "end": 1, "words": [{"text": "hi", "start": 0, "end": 1}]}]})
    rng = np.random.default_rng(2)
    samples = [[i, 0.5 + rng.normal(0, 0.002), 0.42] for i in range(96)]
    off = np.array(caption_follow_offsets(samples, tl.captions.style.follow, 24))
    raw = np.array([s[1] - 0.5 for s in samples])
    assert np.abs(np.diff(off[:, 1])).max() < 0.35 * np.abs(np.diff(raw)).max()
