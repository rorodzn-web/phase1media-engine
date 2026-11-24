"""Plans made away from the engine (P1M1 cloud skill): `timeline batch`, phrase anchors, set_caption_page, and the
cloud skill package builder."""
import json
import zipfile
from pathlib import Path

import pytest

from p1m.timeline import ops
from p1m.timeline.batch import apply_batch, resolve_anchors
from p1m.timeline.schema import Timeline
from p1m.util import P1MError

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "skills_cloud" / "p1m1" / "example_plan.json"

# the IMG_0088 line with its real word timings (timeline = source here)
WORDS = [("What", 0.08, 0.3), ("if", 0.3, 0.42), ("you", 0.42, 0.6), ("can", 0.6, 0.8), ("give", 0.8, 1.0),
         ("your", 1.0, 1.3), ("child", 1.3, 1.58), ("something", 1.58, 1.92), ("that", 1.92, 2.1),
         ("lasts", 2.1, 2.3), ("a", 2.3, 2.5), ("lifetime?", 2.5, 2.68)]
TR = {"s": {"segments": [{"words": [{"text": t, "start": a, "end": b} for t, a, b in WORDS]}]}}


def _item(i, k0, k1, end):
    ws = WORDS[k0:k1]
    return {"id": f"cap{i:03d}", "start": ws[0][1], "end": end,
            "words": [{"text": t, "start": a, "end": b} for t, a, b in ws]}


def _tl():
    return Timeline.model_validate({
        "project": "t", "sources": {"s": {"path": "x.mp4", "duration": 3.4}},
        "clips": [{"id": "c", "source": "s", "src_in": 0.0, "src_out": 3.4}],
        "captions": {"enabled": True, "items": [_item(0, 0, 6, 1.3), _item(1, 6, 11, 2.5), _item(2, 11, 12, 3.4)]}})


def _pages(tl):
    return [(round(i.start, 3), round(i.end, 3), " ".join(w.text for w in i.words), i.burn_in) for i in tl.captions.items]


def test_phrase_anchors_resolve_edges_offsets_occurrence_and_errors():
    tl = _tl()
    assert resolve_anchors({"$phrase": "something that", "edge": "start", "offset": -0.03}, tl, TR) == 1.55
    assert resolve_anchors({"$phrase": "LIFETIME", "edge": "end"}, tl, TR) == 2.68  # case/punct-insensitive
    assert resolve_anchors({"a": [{"$phrase": "what if"}]}, tl, TR) == {"a": [0.08]}
    assert resolve_anchors({"$phrase": "lifetime", "edge": "end", "offset": 5}, tl, TR) == tl.duration  # clamped
    with pytest.raises(P1MError, match="not found"):
        resolve_anchors({"$phrase": "swimming pool"}, tl, TR)
    with pytest.raises(P1MError, match="occurrence"):
        resolve_anchors({"$phrase": "child", "occurrence": 1}, tl, TR)


def test_set_caption_page_regroups_across_pages():
    tl = ops.set_caption_page(_tl(), 0.08, 1.58)
    assert _pages(tl) == [(0.08, 1.58, "What if you can give your child", True),
                          (1.58, 2.5, "something that lasts a", True), (2.5, 3.4, "lifetime?", True)]
    # a page in the middle of one item keeps both remainders as their own pages
    tl = ops.set_caption_page(_tl(), 1.92, 2.3)
    assert [p[2] for p in _pages(tl)] == ["What if you can give your", "child something", "that lasts", "a",
                                          "lifetime?"]
    assert len({i.id for i in tl.captions.items}) == len(tl.captions.items)
    starts = [i.start for i in tl.captions.items]
    assert starts == sorted(starts) and all(a.end <= b.start + 1e-9 for a, b in zip(tl.captions.items,
                                                                                  tl.captions.items[1:]))
    with pytest.raises(P1MError):
        ops.set_caption_page(_tl(), 3.5, 4.0)


def test_example_plan_reproduces_the_verified_edit():
    """skills_cloud/p1m1/example_plan.json == the hand-built, render-verified IMG_0088 edit (timeline v17)."""
    tl, log = apply_batch(_tl(), TR, json.loads(EXAMPLE.read_text(encoding="utf-8")))
    assert _pages(tl) == [(0.08, 1.58, "What if you can give your child", True),
                          (1.58, 2.5, "something that lasts a", False), (2.5, 3.4, "lifetime?", False)]
    g = {e.id.split("_", 1)[1]: e for e in tl.graphics}
    assert (g["behind"].start, g["behind"].end, g["behind"].layer) == (1.55, 3.35, "behind_subject")
    assert len(log) == 3


def test_batch_sfx_goes_on_the_new_graphic_and_failures_save_nothing():
    plan = {"steps": [{"op": "add_effect", "sfx": [{"on": "enter", "tag": "impact", "gain_db": -14}],
                       "args": {"effect": "keyword_reveal", "params": {
                           "start": {"$phrase": "lifetime"}, "end": 3.3, "text": "lifetime"}}}]}
    tl, _ = apply_batch(_tl(), TR, plan)
    assert tl.graphics[0].sfx[0].tag == "impact"
    base = _tl()
    bad = {"steps": plan["steps"] + [{"op": "hide_captions", "args": {"start": {"$phrase": "no such words"},
                                                                      "end": 3}}]}
    with pytest.raises(P1MError, match="not found"):
        apply_batch(base, TR, bad)
    assert base.graphics == []  # input untouched (all-or-nothing: the CLI saves only after every step succeeded)
    for broken in ({"steps": []}, {"steps": [{"args": {}}]}, {"steps": [{"op": "find_words"}]},
                   {"steps": [{"op": "hide_captions", "sfx": [{"tag": "pop"}], "args": {"start": 0, "end": 1}}]}):
        with pytest.raises(P1MError):
            apply_batch(_tl(), TR, broken)


def test_cloud_skill_package(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("bcs", ROOT / "scripts" / "build_cloud_skill.py")
    bcs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bcs)
    z = bcs.build(tmp_path)
    with zipfile.ZipFile(z) as zf:
        names = set(zf.namelist())
        skill = zf.read("p1m1/SKILL.md").decode("utf-8")
        effects = json.loads(zf.read("p1m1/references/effects.json"))
    assert {"p1m1/SKILL.md", "p1m1/references/style_profile.json", "p1m1/references/effects.json",
            "p1m1/references/design_tokens.json", "p1m1/references/example_plan.json"} <= names
    front = skill.split("---")[1]
    assert "\nname: p1m1\n" in front and len(front.split("description:")[1].strip()) <= 1024
    assert "{{" not in skill and "## Treatment table" in skill and "## Placement and timing rules" in skill
    ids = {e["id"] for e in effects}
    assert {"text_behind_subject", "editorial_stack", "counter_pill"} <= ids
    assert all({"params", "use_cases", "avoid", "status"} <= set(e) for e in effects)
