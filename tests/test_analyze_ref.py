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
