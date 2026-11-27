"""P5 reference analysis: event linking, transcript snapping, occlusion joins, colour measurement, placement."""
import cv2
import numpy as np
import pytest

from p1m.analysis import reference as R


def _det(t, text, box, conf=0.95, frame="f.jpg"):
    return {"t": t, "text": text, "box": box, "conf": conf, "frame": frame}


def test_text_events_link_frames_and_split_positions():
    dets = [_det(0.0, "videographer", [0.1, 0.55, 0.8, 0.06]), _det(0.25, "videographer", [0.11, 0.55, 0.8, 0.06]),
            _det(0.5, "videographr", [0.1, 0.56, 0.8, 0.06]),                 # 1-letter OCR slip: same event
            _det(0.25, "STOP", [0.3, 0.18, 0.4, 0.1]), _det(1.5, "STOP", [0.3, 0.18, 0.4, 0.1])]   # gap > 2 steps
    ev = R.text_events(dets, 0.25)
    vid = [e for e in ev if R.norm_text(e["text"]).startswith("videog")]
    assert len(vid) == 1 and vid[0]["start"] == 0.0 and vid[0]["end"] == 0.75 and vid[0]["frames"] == 3
    assert len([e for e in ev if e["text"] == "STOP"]) == 2


def _ev(text, start, end, box, frames=3, conf=0.95):
    return {"text": text, "start": start, "end": end, "box": box, "frames": frames, "conf": conf,
            "height_frac": box[3], "colour": {}, "placement": ""}


def test_snapping_fixes_blurred_reads_but_keeps_confident_ones():
    words = [{"text": "Instagram", "start": 2.8, "end": 3.3}, {"text": "struggling", "start": 1.5, "end": 2.0}]
    evs = [_ev("Irstaaram", 2.75, 3.0, [0.1, 0.5, 0.6, 0.07], frames=2, conf=0.8),
           _ev("SCROLLING", 1.5, 2.5, [0.1, 0.26, 0.8, 0.08], frames=4, conf=0.97),
           _ev("zzqx", 5.0, 5.25, [0.1, 0.2, 0.2, 0.05], frames=1, conf=0.7)]    # one-frame noise
    out, dropped = R.clean_events(evs, words)
    texts = [e["text"] for e in out]
    assert "Instagram" in texts and "SCROLLING" in texts and dropped == 1


def test_occluded_word_fragments_are_joined_and_flagged_behind_subject():
    words = [{"text": "focus", "start": 14.96, "end": 15.2}]
    evs = [_ev("Fo", 15.0, 16.5, [0.18, 0.39, 0.16, 0.12]), _ev("us", 15.0, 17.0, [0.52, 0.41, 0.14, 0.095])]
    out = R.join_occluded(evs, words)
    assert len(out) == 1 and out[0]["text"] == "focus" and out[0]["occluded"]
    assert "behind subject" in out[0]["placement"] and out[0]["ocr_text"] == "Fo | us"


def test_colour_fill_and_gradient_measured_from_pixels(tmp_path):
    img = np.full((400, 720, 3), (200, 205, 200), np.uint8)             # light wall
    grad = np.zeros((80, 600, 3), np.uint8)
    for x in range(600):                                                 # L->R #47BEF6 -> #31D2F5 (BGR)
        f = x / 599
        grad[:, x] = [(1 - f) * 0xF6 + f * 0xF5, (1 - f) * 0xBE + f * 0xD2, (1 - f) * 0x47 + f * 0x31]
    mask = np.zeros((80, 600), np.uint8)
    cv2.putText(mask, "VIDEOGRAPHER", (5, 70), cv2.FONT_HERSHEY_DUPLEX, 2.2, 255, 9)
    roi = img[150:230, 60:660]
    roi[mask > 0] = grad[mask > 0]
    p = tmp_path / "f.png"
    cv2.imwrite(str(p), img)
    c = R.text_colour(str(p), [60 / 720, 150 / 400, 600 / 720, 80 / 400])
    a, b, _ = c["gradient_lr"]
    assert R.delta_e(a, "#47BEF6") < 8 and R.delta_e(b, "#31D2F5") < 8
    assert R.delta_e("#EE2620", "#EE2620") == 0 and R.delta_e("#FFFFFF", "#000000") > 90


@pytest.mark.parametrize("box,expect", [
    ([0.3, 0.05, 0.4, 0.08], "above head"), ([0.2, 0.60, 0.6, 0.06], "below face (chest)"),
    ([0.25, 0.33, 0.5, 0.06], "across the face (check depth / occlusion)"), ([0.75, 0.35, 0.2, 0.05], "beside head")])
def test_placement_relative_to_face(box, expect):
    subj = {"face": {"x": 0.5, "y": 0.36, "r": 0.06}}                     # r in frame-width units
    assert R.placement(box, subj, 9 / 16) == expect


def test_caption_timing_lead():
    evs = [{"text": "videographer", "start": 0.25}, {"text": "WHY ?", "start": 7.75}]
    words = [{"text": "videographer,", "start": 0.4}, {"text": "Why?", "start": 7.6}]
    t = R.caption_timing(evs, words)
    assert [round(x["lead"], 2) for x in t] == [-0.15, 0.15]


def _m(score, dx=0.0, dy=0.0, scale=1.0, sharp=100.0):
    return {"score": score, "dx": dx, "dy": dy, "scale": scale, "sharp": sharp}


def test_motion_classifier_reads_entrances_and_exits():
    fps = 30.0
    # entrance, ordered settled -> appearing: last visible state = 115 % and blurry -> blur scale-down in
    tin = [_m(0.9)] * 4 + [_m(0.8, scale=1.05, sharp=60), _m(0.7, scale=1.1, sharp=30), _m(0.6, scale=1.15, sharp=20),
                           _m(0.2, dx=0.3, scale=0.6)]          # then gone (weak, jumping) -> ignored
    r = R._classify(tin, "in", fps, 100.0)
    assert r["kind"] == "blur_scale_down_in" and abs(r["duration_s"] - 0.067) < 1e-6 and r["from"]["scale"] == 1.15
    tout = [_m(0.9)] * 3 + [_m(0.8, dy=-0.03), _m(0.7, dy=-0.07), _m(0.65, dy=-0.12, sharp=40)]
    assert R._classify(tout, "out", fps, 100.0)["kind"] == "drift_up_out"
    slide = [_m(0.9)] * 2 + [_m(0.8, dx=-0.04), _m(0.7, dx=-0.09)]
    assert R._classify(slide, "in", fps, 100.0)["kind"] == "slide_from_left"
    assert R._classify([_m(0.9)] * 3 + [_m(0.1)], "in", fps, 100.0)["kind"] == "cut"


def _word_frame(x_off=0, blur=0, W=360, H=640, colour=(40, 140, 250)):
    """Grey wall with an orange word at x_off px from its settled place, optionally smeared horizontally."""
    img = np.full((H, W, 3), (205, 205, 200), np.uint8)
    layer = np.zeros_like(img)
    cv2.putText(layer, "camera", (60 + x_off, 340), cv2.FONT_HERSHEY_DUPLEX, 1.6, colour, 5)
    if blur:
        layer = cv2.filter2D(layer, -1, np.ones((1, blur), np.float32) / blur)
    a = layer.max(axis=2, keepdims=True).astype(np.float32) / max(1, layer.max())
    out = img * (1 - a) + layer.astype(np.float32) / np.maximum(a, 1e-3) * a
    return np.clip(out, 0, 255).astype(np.uint8)


def test_locate_finds_smeared_and_half_offscreen_word():
    H, W = 640, 360
    g0 = cv2.cvtColor(_word_frame(), cv2.COLOR_BGR2GRAY)
    box = (55, 300, 220, 55)
    tmpl = g0[box[1]:box[1] + box[3], box[0]:box[0] + box[2]]
    smeared = cv2.cvtColor(_word_frame(x_off=-90, blur=50), cv2.COLOR_BGR2GRAY)
    m = R._locate(smeared, tmpl, box, [1.0], smear=True)
    assert m["smear"] and m["smear"].startswith("h") and abs(m["dx"] + 90 / W) < 0.04
    off = cv2.cvtColor(_word_frame(x_off=-150), cv2.COLOR_BGR2GRAY)          # left part off-screen
    m2 = R._locate(off, tmpl, box, [1.0])
    assert m2["score"] > 0.5 and abs(m2["dx"] + 150 / W) < 0.02


def test_colour_mass_reads_a_smeared_slide_from_left():
    labs = [(i / 30, R._cielab(_word_frame(x_off=off, blur=b)))
            for i, (off, b) in enumerate([(-200, 60), (-140, 60), (-80, 40), (-30, 15), (0, 0)])]
    cols = [R._lab(np.array([40, 140, 250]))]
    r = R._mass_motion(labs, cols, (0, 250, 360, 400), 4, -1, 15, 30.0, "in", 360, 640)
    assert r["kind"] == "slide_from_left" and r["method"] == "colour_mass" and r["duration_s"] >= 0.066


def test_weak_matches_continue_a_trajectory_but_do_not_start_one():
    fps = 30.0
    # explode exit: grows and rises; blur drops the score to 0.4 on the last frames
    tout = [_m(0.9)] * 3 + [_m(0.7, dy=-0.02, scale=1.06), _m(0.45, dy=-0.04, scale=1.12),
                            _m(0.4, dy=-0.07, scale=1.2)]
    r = R._classify(tout, "out", fps, 100.0)
    assert r["kind"] == "explode_out" and r["to"]["scale"] == 1.2
    # a weak first move is not trusted
    assert R._classify([_m(0.9)] * 3 + [_m(0.42, dx=-0.1)], "in", fps, 100.0)["kind"] == "cut"
    # a jump back toward the held state ends the move (matcher latched onto something else)
    back = [_m(0.9)] * 2 + [_m(0.7, dx=-0.03), _m(0.7, dx=-0.07), _m(0.7, dx=-0.1), _m(0.7, dx=-0.02)]
    assert R._classify(back, "in", fps, 100.0)["from"]["dx"] == -0.1


def test_lockup_members_share_the_measured_exit():
    ex = {"kind": "explode_out", "duration_s": 0.13, "to": {"scale": 1.14}}
    evs = [{"text": "who", "box": [0.3, 0.33, 0.28, 0.05], "end": 17.5, "visible": [17.2, 17.62],
            "exit": {"kind": "cut"}},
           {"text": "buy", "box": [0.55, 0.43, 0.33, 0.08], "end": 18.0, "visible": [17.1, 17.78], "exit": ex},
           {"text": "far", "box": [0.1, 0.85, 0.2, 0.04], "end": 18.0, "visible": [17.1, 17.78],
            "exit": {"kind": "fade_out"}}]
    assert R.group_exits(evs, 30.0) == 1
    assert evs[0]["exit"]["kind"] == "explode_out" and evs[0]["exit"]["from_group"] == "buy"
    assert evs[2]["exit"]["kind"] == "fade_out"                          # not part of the lockup


def test_in_place_word_swap_is_a_cut_but_a_push_is_kept():
    small = {"kind": "slide_from_left", "duration_s": 0.5, "from": {"dx": -0.03, "dy": 0.0, "scale": 1.0}}
    push = {"kind": "slide_from_left", "duration_s": 0.2, "from": {"dx": -0.2, "dy": 0.0, "scale": 1.0}}
    evs = [{"text": "Please,", "box": [0.3, 0.5, 0.3, 0.04], "start": 20.0, "end": 21.0, "visible": [20.0, 21.02],
            "exit": {"kind": "cut"}},
           {"text": "do", "box": [0.42, 0.5, 0.1, 0.04], "start": 21.0, "end": 21.25, "visible": [21.05, 21.2],
            "enter": dict(small)},
           {"text": "Realtor", "box": [0.2, 0.5, 0.6, 0.07], "start": 22.0, "end": 24.0, "visible": [22.0, 23.9],
            "exit": {"kind": "cut"}},
           {"text": "hire", "box": [0.2, 0.5, 0.5, 0.08], "start": 24.0, "end": 25.0, "visible": [23.95, 25.0],
            "enter": dict(push)}]
    assert R.word_swaps(evs, 30.0) == 1
    assert evs[1]["enter"]["kind"] == "cut" and evs[1]["enter"]["swap_from"] == "Please,"
    assert evs[3]["enter"]["kind"] == "slide_from_left"


def test_big_travel_with_some_scale_is_a_slide_not_a_scale():
    tin = [_m(0.9)] * 2 + [_m(0.8, dx=-0.08, scale=0.95), _m(0.7, dx=-0.16, scale=0.9), _m(0.6, dx=-0.23, scale=0.86)]
    assert R._classify(tin, "in", 30.0, 100.0)["kind"] == "slide_from_left"


def test_lockup_neighbours_are_not_swaps():
    evs = [{"text": "hire", "box": [0.3, 0.5, 0.3, 0.07], "start": 23.0, "end": 25.0, "visible": [23.0, 24.32],
            "exit": {"kind": "drift_up_out", "to": {"dx": 0.0, "dy": -0.02, "scale": 1.0}}},
           {"text": "you", "box": [0.4, 0.55, 0.15, 0.04], "start": 23.25, "end": 25.0, "visible": [24.3, 25.0],
            "enter": {"kind": "cut"}}]
    assert R.word_swaps(evs, 30.0) == 0 and evs[0]["exit"]["kind"] == "drift_up_out"
