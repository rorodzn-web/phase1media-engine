"""Gold Dusk recipe (p1m/recipes/styles/gold_dusk.py): reproduces the owner-approved gold-dusk-0088 plan from a beat
sheet, never invents words or an end card, and builds valid plans for every caption option. No GPU, no renders:
the 0088 base timeline (words, clips) is rebuilt synthetically, so no project files are needed."""
from pathlib import Path

import pytest

from p1m.recipes.beats import INTENSITY, clean, load_beats
from p1m.recipes.context import Ctx
from p1m.recipes.styles import STYLES, Selection, build
from p1m.recipes.styles import gold_dusk as gd
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline

# gold-dusk-0088 v2 (= v10): IMG_0088 'What if you can give your child something that lasts a lifetime?'
WORDS = [("What", 0.08, 0.517), ("if", 0.52, 0.677), ("you", 0.68, 0.797), ("can", 0.8, 0.957),
         ("give", 0.96, 1.117), ("your", 1.12, 1.297), ("child", 1.3, 1.577), ("something", 1.58, 1.917),
         ("that", 1.92, 2.077), ("lasts", 2.08, 2.377), ("a", 2.38, 2.497), ("lifetime?", 2.5, 2.677)]
V9_BEATS = {"heroes": [],
            "extra": {"head_top": 0.235,
                      "lockups": [{"setup": [0, 1, 2, 3], "connector": [4, 5], "payoff": 6, "text": "CHILD"},
                                  {"connector": [10], "payoff": 11, "text": "LIFETIME"}],
                      "chest": [[7], [8], [9]],
                      "end_card": {"at": 3.04, "from_last_lockup": True}}}


class StubProject:
    def __init__(self, root: Path):
        self.root = root
        self.meta = {"sources": {}}

    def dir(self, key):
        return self.root / key


def _timeline(words=WORDS, clips=None):
    clips = clips or [{"id": "c001", "source": "s", "src_in": 0.58, "src_out": 3.62},
                      {"id": "c002", "source": "s", "src_in": 3.62, "src_out": 4.06, "speed": 0.3}]
    ws = [{"text": t, "start": a, "end": b} for t, a, b in words]
    items = [{"id": f"cap{k:03d}", "start": c[0]["start"], "end": c[-1]["end"], "words": c}
             for k, c in enumerate(ws[i:i + 8] for i in range(0, len(ws), 8))]
    return Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}}, "clips": clips,
                                    "captions": {"items": items}, "output": {"width": 1080, "height": 1920}})


def _ctx(root, tl):
    words = [{"i": i, "text": w.text, "start": w.start, "end": w.end}
             for i, w in enumerate(w for it in tl.captions.items for w in it.words)]
    return Ctx(project=StubProject(root), tl=tl, words=words, end=round(tl.duration, 3), width=1080, height=1920,
               cuts=[round(s, 3) for s in tl.clip_starts()[1:]])


def _build(tmp_path, beats, captions=None, effects=("subtle_zoom",), intensity="balanced", tl=None):
    tl = tl or _timeline()
    ctx = _ctx(tmp_path, tl)
    sel = Selection("gold_dusk", captions, list(effects), intensity)
    build(STYLES["gold_dusk"], ctx, load_beats(ctx, beats, intensity), sel)
    res, _ = apply_batch(tl, {}, {"steps": ctx.steps})
    return ctx, res


def _texts(ctx):
    return [(s["args"]["element"], s["args"]["element"]["props"]["spans"][0]) for s in ctx.steps
            if s["op"] == "add_graphic" and s["args"]["element"]["type"] == "text"]


def test_reproduces_the_approved_0088_plan(tmp_path):
    ctx, res = _build(tmp_path, V9_BEATS)
    assert res.duration == pytest.approx(4.507, abs=1e-3)
    # grade: generated look LUT in the project + background dim / blur / vignette / grain
    lut = tmp_path / "luts" / "gold_dusk.cube"
    assert lut.exists() and res.color.lut == str(lut.resolve())
    assert len(lut.read_text().splitlines()) == 5 + 33 ** 3
    fx = {s["args"]["effect"]: s["args"]["params"] for s in ctx.steps if s["op"] == "add_effect"}
    assert fx["depth_blur"] == {"start": 0.0, "end": 3.14, "focus": 0.42, "blur": 18}
    assert fx["vignette"]["strength"] == 0.62 and fx["grain"]["opacity"] == 0.05
    # text: every element of v9 with its exact position, size, timing
    els = {(sp["text"], e["start"]): (e, sp) for e, sp in _texts(ctx)}
    exp = {("What", 0.03): (0.2719, 0.195, 0.088, 1.58), ("if", 0.5): (0.4426, 0.195, 0.088, 1.58),
           ("give", 0.94): (0.52, 0.248, 0.062, 1.58), ("your", 1.1): (0.6752, 0.248, 0.062, 1.58),
           ("CHILD", 1.24): (0.5, 0.33, 0.34, 1.78), ("something", 1.57): (0.5, 0.675, 0.095, 1.91),
           ("that", 1.91): (0.5, 0.675, 0.095, 2.07), ("lasts", 2.07): (0.5, 0.675, 0.095, 2.37),
           ("a", 2.36): (0.1605, 0.25, 0.075, 3.04), ("LIFETIME", 2.44): (0.4076, 0.338, 0.21, 3.04),
           ("?", 2.697): (0.808, 0.338, 0.21, 3.04), ("LIFETIME", 3.04): (0.4076, 0.338, 0.21, 4.507)}
    assert len(els) == 16
    for key, (x, y, size, end) in exp.items():
        e, sp = els[key]
        assert (e["x"], e["y"], sp["size"], e["end"]) == pytest.approx((x, y, size, end), abs=2e-4), key
    child, _ = els[("CHILD", 1.24)]
    assert child["layer"] == "behind_subject" and child["rotate_y"] == 7 and child["props"]["spans"][0]["color"] \
        == "#F5CC11" and child["props"]["spans"][0]["font"] == "Anton"
    assert [k["opacity"] for k in child["keyframes"]] == [1, 0.15, 1, 0, 0.7, 0]
    assert els[("What", 0.03)][0]["exit"]["preset"] == "slide_left"
    assert els[("give", 0.94)][0]["exit"]["preset"] == "slide_right"
    assert els[("?", 2.697)][0]["sfx"] == [{"on": "enter", "tag": "impact", "gain_db": -18}]
    assert els[("LIFETIME", 2.44)][0]["rotate_y"] == -6 and els[("something", 1.57)][0]["enter"]["preset"] == "none"
    # camera: the v9 breathing keys, head top held at y 0.30 (plate head top 0.235)
    cams = [s["args"] for s in ctx.steps if s["op"] == "add_camera_move"]
    assert len(cams) == 1 and len(res.camera) == 1
    keys = [(k["t"], k["scale"], k["anchor"][1]) for k in cams[0]["keys"]]
    assert keys == [(0.0, 1.8, 0.1537), (0.867, 1.32, 0.0319), (1.1, 1.32, 0.0319), (1.52, 1.66, 0.1365),
                    (1.62, 1.66, 0.1365), (2.22, 1.24, 0.0), (2.32, 1.24, 0.0), (2.9, 1.72, 0.1447),
                    (3.04, 1.74, 0.1472), (4.507, 1.74, 0.1472)]
    # end card + sound
    assert [(c.transition.kind, c.transition.duration) for c in res.clips if c.transition] == [("glitch", 0.26)]
    sfx = sorted((round(s.at, 3), s.gain_db, Path(s.path).name) for s in res.audio.sfx)
    assert sfx == [(0.49, -20.0, "riser_rizzard_soft.wav"), (1.14, -16.0, "swoosh_air_qubodup.mp3"),
                   (1.58, -17.0, "iphone_typing_caitlin_01.wav"), (1.92, -17.0, "iphone_typing_caitlin_02.wav"),
                   (2.08, -17.0, "iphone_typing_caitlin_03.wav"), (2.94, -14.0, "swoosh_air_qubodup.mp3")]
    assert ctx.notes == []


def test_lut_matches_the_approved_look(tmp_path):
    """The generated cube is the approved one (make_look_lut.py): spot-check the grade's signature."""
    import numpy as np
    out = gd.look(np.array([[0.0, 0.0, 0.0], [1.0, 1.0, 1.0], [0.8, 0.6, 0.5], [0.9, 0.85, 0.3]], np.float32))
    assert out[0].max() < 0.01                       # crushed blacks
    assert 0.85 < out[1].min() and out[1].max() <= 0.9   # whites pulled down (power 1.35 + shoulder), unclipped
    skin, wall = out[2], out[3]
    assert skin[0] - skin[2] > 0.8 - 0.5             # owner v9: skin warmer / more vibrant than the source
    assert (wall.max() - wall.min()) / wall.max() < 0.35   # the bright yellow wall is muted (source 0.67)


@pytest.mark.parametrize("captions", STYLES["gold_dusk"].captions_allowed)
@pytest.mark.parametrize("intensity", list(INTENSITY))
def test_auto_beats_build_valid_plans_without_inventing(tmp_path, captions, intensity):
    words = [(w, round(0.2 + k * 0.31, 3), round(0.2 + k * 0.31 + 0.26, 3)) for k, w in enumerate(
        ("What if you can give your child something that lasts a lifetime? At MPMA we're giving a limited number "
         "of families that exact opportunity. Introducing the Legacy Membership for your whole family.").split())]
    tl = _timeline(words, [{"id": "c001", "source": "s", "src_in": 0.0, "src_out": 6.0},
                           {"id": "c002", "source": "s", "src_in": 10.0, "src_out": 20.0}])
    ctx, res = _build(tmp_path, {"extra": {"lut": "look.cube"}}, captions=captions, intensity=intensity, tl=tl)
    said = {clean(w).lower() for w, _, _ in words}
    for _, sp in _texts(ctx):
        for part in sp["text"].split():
            assert clean(part).lower() in said or not clean(part), part
    assert any("no end card" in n for n in ctx.notes)                    # never invents an outro
    assert not any(e["props"].get("kind") == "rect" and e["layer"] == "foreground"
                   for s in ctx.steps if s["op"] == "add_graphic" for e in [s["args"]["element"]])
    assert sum(s["op"] == "add_camera_move" for s in ctx.steps) == 1      # the style camera, not subtle_zoom too
    if captions == "gold_dusk_lockups":
        gold = [sp for _, sp in _texts(ctx) if sp.get("color") == gd.GOLD]
        assert gold and all(sp["font"] == "Anton" for sp in gold)
        taps = [s.gain_db for s in res.audio.sfx if s.tag == "tick"]
        assert taps and set(taps) == {-17.0}


def test_end_card_uses_only_given_text_and_no_camera_when_unticked(tmp_path):
    beats = {"extra": {"lut": "look.cube", "head_top": 0.235,
                       "lockups": [{"connector": [10], "payoff": 11}],
                       "end_card": {"lines": [{"text": "@phase1.media", "color": "white"}]}}}
    ctx, res = _build(tmp_path, beats, effects=())
    assert not res.camera
    texts = [sp["text"] for _, sp in _texts(ctx)]
    assert texts.count("LIFETIME") == 2 and texts.count("?") == 2 and "@phase1.media" in texts
    card = [e for e, sp in _texts(ctx) if e["start"] >= 3.04]
    assert {sp["text"] for e, sp in _texts(ctx) if e["start"] >= 3.04} == {"a", "LIFETIME", "?", "@phase1.media"}
    assert all(e["end"] == pytest.approx(4.507, abs=1e-3) for e in card)
    # without the camera the head band follows the plate head top (0.235 instead of 0.30)
    lif = next(e for e, sp in _texts(ctx) if sp["text"] == "LIFETIME")
    assert lif["y"] == pytest.approx(0.338 - 0.065, abs=1e-3)
