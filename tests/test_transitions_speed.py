"""P4: clip transitions (centred on the cut, timeline unchanged) and speed / speed ramps."""
import hashlib

import numpy as np
import pytest

from p1m.media.probe import probe
from p1m.render import transitions as T
from p1m.render.video import FrameRenderer
from p1m.timeline import ops
from p1m.timeline.schema import Clip, Timeline

W, H = 320, 180


def _tl(media, clips, fps=25):
    return Timeline.model_validate({"project": "t", "sources": {"s": {"path": str(media["talk"])}},
                                    "clips": clips, "output": {"width": W, "height": H, "fps": fps}})


def _frames(tl, media):
    info = {"s": probe(media["talk"])}
    fr = FrameRenderer(tl, lambda src, p: __import__("pathlib").Path(src.path), info, W, H, False, quality="draft")
    return list(fr.clip_frames(with_info=True))


@pytest.mark.parametrize("kind", sorted(T.KINDS))
def test_every_kind_is_deterministic_and_spans_a_to_b(kind):
    rng = np.random.default_rng(0)
    a = rng.integers(0, 255, (H, W, 3), dtype=np.uint8)
    b = rng.integers(0, 255, (H, W, 3), dtype=np.uint8)
    out = [T.apply(kind, a, b, w, step=i) for i, w in enumerate((0.05, 0.5, 0.95))]
    assert all(o.shape == a.shape and o.dtype == np.uint8 for o in out)
    again = T.apply(kind, a, b, 0.5, step=1)
    assert np.array_equal(again, out[1])
    if kind in ("dissolve", "light_leak"):   # early frames look like A, late ones like B
        assert np.abs(out[0].astype(int) - a).mean() < np.abs(out[0].astype(int) - b).mean()
        assert np.abs(out[2].astype(int) - b).mean() < np.abs(out[2].astype(int) - a).mean()


def test_transition_keeps_timeline_and_only_touches_its_window(media):
    clips = [{"id": "a", "source": "s", "src_in": 1.0, "src_out": 3.0},
             {"id": "b", "source": "s", "src_in": 6.0, "src_out": 8.0}]
    plain = _tl(media, clips)
    tr = _tl(media, [{**clips[0], "transition": {"kind": "dissolve", "duration": 0.4}}, clips[1]])
    assert tr.duration == plain.duration == 4.0
    fa, fb = _frames(plain, media), _frames(tr, media)
    assert [g for g, _, _ in fa] == [g for g, _, _ in fb] == list(range(100))
    md5 = lambda f: hashlib.md5(f.tobytes()).hexdigest()  # noqa: E731
    changed = [g for (g, x, _), (_, y, _) in zip(fa, fb) if md5(x) != md5(y)]
    assert changed and min(changed) >= 45 and max(changed) < 55   # 0.4 s window centred on the cut at frame 50
    # inside the window the outgoing clip runs past its out point (handle), so its source time keeps going
    info_in = {g: i for g, _, i in fb}
    assert info_in[47]["clip"] == "a" and info_in[52]["clip"] == "b"


def test_constant_speed_and_ramp_durations_and_mapping(media):
    c = Clip(id="c", source="s", src_in=2.0, src_out=6.0, speed=2.0)
    assert c.duration == 2.0 and c.src_at(1.0) == 4.0 and c.tau_at(5.0) == 1.5
    r = Clip(id="r", source="s", src_in=0.0, src_out=4.0,
             speed_ramp=[{"u": 0, "speed": 1}, {"u": 0.4, "speed": 4}, {"u": 0.6, "speed": 4}, {"u": 1, "speed": 1}])
    assert abs(r.duration - 4.0 / 2.8) < 1e-9
    ts = [r.src_at(t) for t in np.linspace(0, r.duration, 50)]
    assert ts[0] == 0.0 and abs(ts[-1] - 4.0) < 1e-9 and all(b >= a for a, b in zip(ts, ts[1:]))
    assert abs(r.src_at(r.tau_at(2.7)) - 2.7) < 1e-6
    with pytest.raises(Exception):
        Clip(id="x", source="s", src_in=0, src_out=1, speed_ramp=[{"u": 0.2, "speed": 1}, {"u": 1, "speed": 2}])


def test_retimed_clip_renders_its_frames_at_the_right_source_times(media):
    tl = _tl(media, [{"id": "f", "source": "s", "src_in": 1.0, "src_out": 5.0, "speed": 2.0}])
    fr = _frames(tl, media)
    assert len(fr) == 50                                            # 4 s of source at 2x = 2 s at 25 fps
    src = [i["src_t"] for _, _, i in fr]
    assert abs(src[10] - (1.0 + 10 / 25 * 2)) < 1e-6
    slow = _tl(media, [{"id": "s1", "source": "s", "src_in": 1.0, "src_out": 2.0, "speed": 0.5}])
    assert len(_frames(slow, media)) == 50                          # 1 s at half speed = 2 s


def test_ops_and_captions_follow_speed(media):
    tl = _tl(media, [{"id": "a", "source": "s", "src_in": 0.0, "src_out": 2.0},
                     {"id": "b", "source": "s", "src_in": 4.0, "src_out": 8.0, "speed": 2.0}])
    assert ops.timeline_to_source(tl, 3.0)[2] == 6.0             # 1 s into clip b at 2x -> source 6.0
    assert ops.source_to_timeline(tl, "s", 7.0, snap=False) == 3.5


def test_transition_and_speed_ops(media):
    tl = _tl(media, [{"id": "a", "source": "s", "src_in": 0.0, "src_out": 2.0},
                     {"id": "b", "source": "s", "src_in": 4.0, "src_out": 6.0},
                     {"id": "c", "source": "s", "src_in": 8.0, "src_out": 10.0}])
    t2 = ops.set_transition(tl, "whip_left", at=3.9, duration=0.25)
    assert t2.clips[1].transition.kind == "whip_left" and t2.clips[0].transition is None
    assert ops.set_transition(t2, None, clip_id="b").clips[1].transition is None
    with pytest.raises(Exception):
        ops.set_transition(tl, "dissolve", clip_id="c")             # last clip has no cut after it
    t3 = ops.set_clip_speed(tl, "b", 2.0)
    assert t3.duration == 5.0 and t3.clip_starts()[2] == 3.0


def test_constant_speed_dialogue_keeps_length(media):
    from p1m.render.audio import SR, dialogue_bus
    tl = _tl(media, [{"id": "a", "source": "s", "src_in": 1.0, "src_out": 5.0, "speed": 2.0}])
    import pathlib
    bus = dialogue_bus(tl, lambda src, p: pathlib.Path(src.path))
    assert abs(len(bus) / SR - 2.0) < 0.05 and np.abs(bus).max() > 0.01
