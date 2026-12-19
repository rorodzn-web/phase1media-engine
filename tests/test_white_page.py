"""White Page builder: caption grouping, entrance cycle, page layout, and that the plan is a valid timeline."""
import importlib.util
import json
from pathlib import Path

import pytest

from p1m.timeline.schema import MOTION_PRESETS, Element

BUILD = Path(__file__).resolve().parents[1] / ".claude" / "skills" / "white-page" / "build"


@pytest.fixture(scope="module")
def wp():
    spec = importlib.util.spec_from_file_location("white_page", BUILD / "white_page.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def words(text, step=0.3):
    return [{"text": t, "start": round(i * step, 3), "end": round(i * step + step - 0.02, 3)} for i, t in enumerate(text.split())]


def plan(wp, text, beats, end=None):
    w = words(text)
    return wp.Plan(w, end or w[-1]["end"] + 1.0, {"punches": [], "opening_flash": False, **beats}, sound=False).build()


def els(p):
    return [s["args"]["element"] for s in p["steps"] if s["op"] == "add_graphic"]


def test_captions_group_small_words_with_the_next_strong_word(wp):
    got = [e["props"]["spans"][0]["text"] for e in els(plan(wp, "AI is not coming for video agencies. It works", {}))]
    assert got == ["AI", "is not coming", "for video", "agencies.", "It works"]


def test_entrances_follow_the_measured_cycle_and_captions_never_overlap(wp):
    e = els(plan(wp, "one two three four five six seven eight", {}))
    assert [x["enter"]["preset"] for x in e[:7]] == ["scale", "slide_right", "drop", "slide_left", "scale", "rise", "scale"]
    assert all(a["end"] <= b["start"] + 1e-6 for a, b in zip(e, e[1:]))


def test_emphasis_word_stands_alone_in_italic(wp):
    e = els(plan(wp, "making a minimum of ten", {"italic": [2]}))
    it = [x for x in e if x["props"]["spans"][0].get("italic")]
    assert len(it) == 1 and it[0]["props"]["spans"][0]["text"] == "minimum"


def test_page_layout_fits_centres_and_slams_the_payoff(wp):
    p = plan(wp, "you are the first invoice they're going to cut and then we talk", {
        "pages": [{"label": [2, 4], "lines": [[5, 7], [8, 8]]}]})
    page = next(e for e in els(p) if e["type"] == "group")
    kids = page["children"][1]["children"]
    assert kids[0]["props"]["spans"][0]["text"] == "THE FIRST INVOICE"
    assert [k["enter"]["preset"] for k in kids] == ["fade", "reveal_up", "reveal_up", "reveal_up", "blur"]
    assert "reveal_up" in MOTION_PRESETS
    lead, cut = kids[1:4], kids[4]
    assert cut["props"]["spans"][0]["size"] > lead[0]["props"]["spans"][0]["size"]
    assert all(0.06 < k["x"] < 0.94 for k in kids)
    shown = [e["props"]["spans"][0]["text"] for e in els(p) if e["type"] == "text"]
    assert not {"invoice", "cut"} & {w for t in shown for w in t.split()}          # page words are not captioned too


def test_every_element_is_valid(wp):
    beats = json.loads((BUILD / "example_beats.json").read_text(encoding="utf-8"))
    text = " ".join(f"word{i}" for i in range(133))
    for e in els(plan(wp, text, {**beats, "opening_flash": True})):
        Element.model_validate(e)
