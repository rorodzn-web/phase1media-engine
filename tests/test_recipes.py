"""Editor rework R1: style recipes build valid batch plans for every catalog combination (no GPU, no renders)."""
import itertools
from pathlib import Path

import pytest

from p1m.recipes import catalog as cat
from p1m.recipes.beats import INTENSITY, auto_beats, clean, load_beats
from p1m.recipes.context import Ctx
from p1m.recipes.effects import TRANSITIONS
from p1m.recipes.styles import STYLES, Selection, build
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline

TEXT = ("What if you can give your child something that lasts a lifetime? At MPMA we're giving a limited number of "
        "families that exact opportunity. Introducing the Legacy Membership. For a one-time investment of $9,997 "
        "your child receives a lifetime membership including eight classes a month.").split()


class StubProject:
    def __init__(self, root: Path):
        self.root = root
        self.meta = {"sources": {}}

    def dir(self, key):
        return self.root / key


def _timeline(n_clips=4, dur=19.0):
    per = dur / n_clips
    clips = [{"id": f"c{i + 1:03d}", "source": "s", "src_in": i * 10.0, "src_out": i * 10.0 + per}
             for i in range(n_clips)]
    step = dur / (len(TEXT) + 1)
    words = [{"text": w, "start": round(0.2 + k * step, 3), "end": round(0.2 + k * step + step * 0.8, 3)}
             for k, w in enumerate(TEXT)]
    items = [{"id": f"cap{k:03d}", "start": ws[0]["start"], "end": ws[-1]["end"], "words": ws}
             for k, ws in enumerate(words[i:i + 3] for i in range(0, len(words), 3))]
    return Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}}, "clips": clips,
                                    "captions": {"items": items}, "output": {"width": 1080, "height": 1920}})


def _ctx(tmp_path, tl):
    words = [{"i": i, "text": w.text, "start": w.start, "end": w.end}
             for i, w in enumerate(w for it in tl.captions.items for w in it.words)]
    starts = tl.clip_starts()
    return Ctx(project=StubProject(tmp_path), tl=tl, words=words, end=round(tl.duration, 3), width=1080, height=1920,
               cuts=[round(s, 3) for s in starts[1:]])


COMBOS = [(s, c, i) for s, spec in STYLES.items() for c in spec.captions_allowed for i in INTENSITY]


@pytest.mark.parametrize("style,captions,intensity", COMBOS)
def test_every_style_caption_intensity_builds_a_valid_plan(tmp_path, style, captions, intensity):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl)
    sel = Selection(style=style, captions=captions, effects=["subtle_zoom", "whip_pan", "soft_wipe", "flicker"],
                    intensity=intensity)
    beats = load_beats(ctx, None, intensity)
    build(STYLES[style], ctx, beats, sel)
    res, _ = apply_batch(tl, {}, {"steps": ctx.steps})
    assert res.duration == tl.duration                         # recipes never change the cut
    texts = {sp["text"] for s in ctx.steps if s["op"] == "add_graphic"
             for sp in s["args"]["element"].get("props", {}).get("spans", [])}
    said = {clean(w).lower() for w in TEXT}
    for t in texts:                                            # every word on screen was said (nothing invented)
        for part in t.split():
            assert clean(part).lower() in said or not clean(part), f"{style}/{captions}: '{part}' was never said"


@pytest.mark.parametrize("effect", [e["id"] for e in cat.catalog()["effects"]])
def test_every_effect_card_applies(tmp_path, effect):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl)
    build(STYLES["talking_head"], ctx, auto_beats(ctx), Selection("talking_head", "gold_heroes", [effect]))
    apply_batch(tl, {}, {"steps": ctx.steps})
    if effect in TRANSITIONS:
        assert any(s["op"] == "set_transition" for s in ctx.steps)


def test_single_take_explains_missing_transitions(tmp_path):
    tl = _timeline(n_clips=1)
    ctx = _ctx(tmp_path, tl)
    build(STYLES["talking_head"], ctx, auto_beats(ctx), Selection("talking_head", None, ["whip_pan"]))
    assert not any(s["op"] == "set_transition" for s in ctx.steps)
    assert any("continuous take" in n for n in ctx.notes)


def test_unfit_caption_falls_back_with_a_note(tmp_path):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl)
    spec = next(s for s in STYLES.values() if "bold_pop" not in s.captions_allowed)
    build(spec, ctx, auto_beats(ctx), Selection(spec.id, "bold_pop", []))
    assert any("don't fit" in n for n in ctx.notes)


def test_auto_heroes_respect_intensity_spacing(tmp_path):
    ctx = _ctx(tmp_path, _timeline())
    for name, cfg in INTENSITY.items():
        hs = auto_beats(ctx, name).heroes
        ts = [ctx.T(h.word) for h in hs]
        assert all(b - a >= cfg["hero_gap"] - 1e-6 for a, b in zip(ts, ts[1:]))
    assert len(auto_beats(ctx, "energetic").heroes) >= len(auto_beats(ctx, "light").heroes)


def test_clean_keeps_numbers_and_contractions():
    assert clean("$9,997") == "$9,997" and clean("lifetime?") == "lifetime" and clean("don't,") == "don't"


def test_catalog_is_consistent():
    c = cat.catalog()
    ids = {o["id"] for o in c["captions"]}
    for s in c["styles"]:
        assert s["captions_default"] in s["captions_allowed"] and set(s["captions_allowed"]) <= ids
        assert s["preview"]["loop"].endswith(f"styles/{s['id']}.mp4")
    assert {e["id"] for e in c["effects"]} >= set(TRANSITIONS)
    assert [o["id"] for o in c["intensity"]] == list(INTENSITY)
    assert len(list(itertools.chain(c["styles"], c["captions"], c["effects"]))) >= 20
