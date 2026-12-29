"""Cutout hints (2026-12-20): a cap the tracker's box slices through was left out, so a word landed on top of it."""
import numpy as np
import pytest

from p1m.jobs.caption_check import check_cutouts
from p1m.masking import hints
from p1m.timeline.schema import Timeline

W, H, HEAD = 720, 1280, (360.0, 540.0, 220.0)
TRACK = {"fps": 6, "samples": [{"t": t, "person": [0.1, 0.28, 0.9, 1.0], "face": {"x": 0.5, "y": 540 / H, "r": 220 / W}}
                               for t in (0.0, 1.0, 2.0)]}


def person(cap=1.0, wall=0.0):
    yy, xx = np.mgrid[0:H, 0:W]
    p = np.full((H, W), wall, np.float32)
    p[((xx - 360) ** 2 / 200 ** 2 + (yy - 330) ** 2 / 90 ** 2 < 1) & (yy < 400)] = cap
    p[((xx - 360) ** 2 + (yy - 540) ** 2 < 200 ** 2) & (yy >= 400) | (yy > 730)] = 1.0
    return p


def test_unsure_head_sees_a_half_sure_cap_but_not_a_clean_one():
    assert hints.unsure_head(person(), HEAD) < 0.01
    assert hints.unsure_head(person(cap=0.25), HEAD) > hints.BAD_HEAD


def test_the_hint_that_keeps_the_cap_wins():
    assert hints.best({"tracker": person(cap=0.25), "tall box": person()}, HEAD)[0] == "tall box"
    assert hints.best({"tracker": person(cap=0.0), "tall box": person()}, HEAD)[0] == "tall box"     # surely missing


def test_the_trackers_hint_stays_unless_another_is_clearly_better():
    assert hints.best({"tracker": person(), "tall box": person()}, HEAD)[0] == "tracker"
    assert hints.best({"tracker": person(), "tall box": person(wall=0.4)}, HEAD)[0] == "tracker"     # grabs the tree
    without_person = person(wall=1.0)
    without_person[400:] = 0.0
    assert hints.best({"tracker": person(), "tall box": without_person}, HEAD)[0] == "tracker"


def test_candidates_start_with_the_tracker_and_stay_in_the_picture():
    p = {"t": 0.0, "box": [0.1, 0.01, 0.9, 1.0], "points": [[0.5, 0.42, 1]]}
    c = hints.candidates(p, W, H, HEAD)
    assert next(iter(c)) == "tracker" and c["tracker"] == p
    assert all(0 <= v <= 1 for x in c.values() for v in x["box"])
    assert hints.candidates(p, W, H, None) == {"tracker": p}


class Seq:
    def __init__(self, main, close=None):
        self.main, self.meta, self.head = main, {"width": W, "height": H, "fps": 24.0, "t0": 0.0, "frames": len(main)}, None
        if close is not None:
            self.head = type("C", (), {})()
            self.head.meta = {"frames": {str(i): [0, 0, 1, 1] for i in range(len(close))}}
            self.head.at = lambda i: (close[i], [0, 0, 1, 1]) if str(i) in self.head.meta["frames"] else None

    def frame(self, i):
        return self.main[i]


def test_check_head_lists_sustained_unsure_frames_only():
    good, bad = person(), person(cap=0.25)
    assert hints.check_head(Seq([good] * 6), TRACK) == []
    assert hints.check_head(Seq([good, bad, good, good, good, good]), TRACK) == []
    assert hints.check_head(Seq([good, bad, bad, bad, bad, good]), TRACK) == [[round(1 / 24, 3), round(5 / 24, 3)]]


def test_a_close_up_that_lost_the_cap_is_dropped_and_never_settles_a_doubt():
    s = Seq([person()] * 5, [person(cap=0.0)] * 5)
    assert hints.check_head(s, TRACK) == [] and s.dropped == [0, 1, 2, 3, 4] and not s.head.meta["frames"]
    s = Seq([person(cap=0.25)] * 5, [person(cap=0.0)] * 5)
    assert hints.check_head(s, TRACK)                                  # unsure, then confidently wrong: still a problem
    s = Seq([person(cap=0.25)] * 5, [person()] * 5)
    assert hints.check_head(s, TRACK) == [] and s.dropped == []        # the close-up found the cap


@pytest.mark.parametrize("unsure,layer,n", [([[1.2, 2.0]], "behind_subject", 1), ([[1.2, 2.0]], "foreground", 0),
                                            ([[4.0, 4.5]], "behind_subject", 0), ([], "behind_subject", 0)])
def test_an_unsure_cutout_behind_a_word_is_a_problem(unsure, layer, n):
    tl = Timeline.model_validate({
        "project": "t", "version": 1, "output": {"width": 1080, "height": 1920, "fps": 24}, "sources": {"a": {"path": "a.mp4"}},
        "clips": [{"id": "c0", "source": "a", "src_in": 1.0, "src_out": 6.0}],
        "graphics": [{"id": "g", "type": "text", "start": 0.1, "end": 1.5, "layer": layer, "x": .5, "y": .2,
                      "reason": "sandwich: X", "props": {"spans": [{"text": "X", "font": "Montserrat", "weight": 900, "size": .3}]}}]})
    assert len(check_cutouts(tl, [{"source": "a", "unsure_head": unsure}])) == n


def test_the_newest_render_of_the_version_is_read_drafts_and_finals(tmp_path):
    import json
    import os
    from types import SimpleNamespace

    from p1m.jobs.caption_check import _last_render
    proj = SimpleNamespace(dir=lambda d: tmp_path / d)
    assert _last_render(proj, 2) == {}                                  # nothing rendered yet
    for k, (d, v, s) in enumerate([("previews", 2, "draft"), ("exports", 2, "final"), ("previews", 3, "other")]):
        (tmp_path / d).mkdir(exist_ok=True)
        f = tmp_path / d / f"{s}.render.json"
        f.write_text(json.dumps({"timeline_version": v, "composite": {"masks": [{"source": s}]}}), encoding="utf-8")
        os.utime(f, (1000 + k, 1000 + k))
    assert _last_render(proj, 2)["masks"] == [{"source": "final"}]
