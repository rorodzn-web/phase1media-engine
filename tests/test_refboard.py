"""Reference style boards (p1m ref-board): URL ids, cut / zoom measurement and the board's final check.
Offline: synthetic frames only (no download)."""
import json

import cv2
import numpy as np
import pytest

from p1m.analysis import refboard as rb


def test_reel_id():
    assert rb.reel_id("https://www.instagram.com/p/DfSU1lKPC2w/") == "DfSU1lKPC2w"
    assert rb.reel_id("https://www.instagram.com/reel/AbC_d-1/?igsh=x") == "AbC_d-1"
    assert rb.reel_id("https://www.instagram.com/someone/reel/XyZ123/") == "XyZ123"
    assert rb.reel_id("https://youtube.com/shorts/abcdef12") == "abcdef12"
    assert rb.reel_id("https://www.tiktok.com/@a/video/7312345678") == "7312345678"


def _texture(h=640, w=360, seed=0):
    rng = np.random.default_rng(seed)
    base = rng.integers(0, 255, (h // 8, w // 8, 3), dtype=np.uint8)
    return cv2.resize(base, (w, h), interpolation=cv2.INTER_NEAREST)


def _zoom(img, s):
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), 0, s)
    return cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REFLECT)


@pytest.fixture
def clip(tmp_path):
    """20 frames: 8 still, 6 frames of a ×1.3 push-in, 6 frames of a different shot."""
    a = _texture(seed=1)
    b = (_texture(seed=2) * np.array([1.0, 0.35, 0.2])).astype(np.uint8)   # a different-looking shot
    scales = [1.0] * 8 + list(np.geomspace(1.0, 1.3, 7)[1:]) + [1.3] * 0
    frames = [_zoom(a, s) for s in scales] + [b] * 6
    d = tmp_path / "frames"
    d.mkdir()
    files = []
    for i, f in enumerate(frames):
        p = d / f"{i + 1:05d}.jpg"
        cv2.imwrite(str(p), f, [cv2.IMWRITE_JPEG_QUALITY, 95])
        files.append(p)
    return d, files, [i / 30 for i in range(len(files))]


def test_measure_cut_and_push_in(clip):
    d, files, times = clip
    rows = rb.measure_frames(files, times, log=None)
    cuts = rb.find_cuts(rows)
    assert [c["frame"] for c in cuts] == [15]
    shots = rb.camera_moves(rows, cuts)
    assert len(shots) == 2
    ev = shots[0]["events"]
    assert len(ev) == 1 and ev[0]["kind"] == "zoom_in"
    assert ev[0]["scale_change"] == pytest.approx(1.3, abs=0.04)
    assert not shots[1]["events"]


def _board(frames_dir):
    sec = lambda sid: {"id": sid, "breakdown": {"frame": 1, "annotate": {"what": "w", "why": "y", "how": "h"}},
                       "principles": [{"heading": "a", "body": "b"}] * 3, "reference": [{"frame": 2}], "rule": "r"}
    secs = [sec(s) for s in rb.SECTION_IDS]
    secs[1] = {"id": "02", "status": "not_in_reference", "why_not": "none", "rule": "don't"}
    secs[5] = {"id": "06", "groups": [{"title": "a", "frames": [1]}, {"title": "b", "frames": [2]}], "rule": "r"}
    return {"meta": {}, "sections": secs, "rules": [{"rule": "x", "evidence": [1]}], "palette": []}


def test_check_board_passes_and_catches(clip):
    d, files, _ = clip
    b = _board(d)
    assert rb.check_board(b, d, len(files)) == []
    im = cv2.imread(str(files[0]))
    px = im[100, 100]
    good = "#{:02X}{:02X}{:02X}".format(int(px[2]), int(px[1]), int(px[0]))
    b["palette"] = [{"name": "ok", "hex": good, "sample": [1, 100 / 360, 100 / 640]}]
    assert rb.check_board(b, d, len(files)) == []
    bad = json.loads(json.dumps(b))
    bad["palette"][0]["hex"] = "#00FF00" if good != "#00FF00" else "#FF00FF"
    bad["sections"].pop(8)                                  # 09 missing
    bad["sections"][0]["reference"].append({"frame": 999})  # frame that doesn't exist
    bad["rules"][0]["evidence"] = []
    bad["sections"][2]["principles"] = bad["sections"][2]["principles"][:2]
    errs = rb.check_board(bad, d, len(files))
    assert any("09" in e and "missing" in e for e in errs)
    assert any("#999" in e for e in errs)
    assert any("evidence" in e for e in errs)
    assert any("3 principle" in e for e in errs)
    assert any("dE" in e for e in errs)
