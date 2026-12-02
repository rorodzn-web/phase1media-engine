"""KB Fast (2026-12-01): clip labels from the action-to-camera ratio, shot ordering, hang-ramp maths, beat grid."""
from p1m.recipes.montage import ClipScore, Moment, label_set
from p1m.recipes.styles import kb_fast as K


def clip(name, action, pan_share, moments=()):
    return ClipScore(name=name, path=name, duration=10, action=action, action_peak=action * 1.5, pan=1.0,
                     pan_share=pan_share, moments=[Moment(t=t, strength=s, start=t - 0.6, end=t + 0.5)
                                                   for t, s in moments])


def test_labels_separate_action_from_side_pans_and_static():
    s = label_set([clip("bag_closeup", 6.2, 0.19), clip("walk_through", 11.3, 0.60), clip("far_pairs", 2.2, 0.24),
                   clip("medium", 8.0, 0.45)])
    assert [c.label for c in s] == ["action", "side_pan", "static", "mixed"]


def test_pick_shots_skips_pans_and_caps_two_moments_per_clip():
    scores = label_set([clip("a", 9, 0.2, [(1, 9), (4, 8), (7, 7)]), clip("pan", 11, 0.6, [(2, 12)]),
                        clip("b", 8, 0.3, [(3, 6)])])
    shots = K.pick_shots(scores, 10)
    assert {s["name"] for s in shots} == {"a", "b"} and sum(s["name"] == "a" for s in shots) == 2
    assert any(s["hang"] for s in shots)


def test_order_keeps_neighbours_from_the_same_clip_apart():
    shots = [{"name": n, "peak": 1.0, "strength": s, "hang": h} for n, s, h in
             [("a", 9, True), ("a", 8, False), ("b", 7, False), ("c", 6, False), ("b", 5, False), ("c", 4, False)]]
    out = K.order_shots(shots)
    assert out[0]["hang"] and all(x["name"] != y["name"] for x, y in zip(out, out[1:]))


def test_hang_ramp_puts_the_peak_in_the_slow_middle():
    from p1m.timeline.schema import Clip
    D = 5 * K.eighth(133.17)
    peak = 7.25
    src_in = peak - D * 0.275
    c = Clip(id="k", source="s", src_in=src_in, src_out=src_in + D * K._mean_speed(K.HANG_RAMP),
             speed_ramp=K.HANG_RAMP)
    assert abs(c.duration - D) < 1e-6                       # the clip still lasts exactly 5 eighth notes
    assert abs(c.src_at(0.5 * D) - peak) < 0.02            # the action peak plays in the hang
    assert abs(K.eighth(130) - 0.2308) < 1e-3
