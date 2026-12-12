"""Page Cuts (gold-page-cutaway) recipe: paper pages over the jump cuts, plate type cleared under them, the
approved v12 tokens, and a 1:1 rebuild of the approved EyeFly v12 pages from its beat sheet (no GPU, no renders)."""
import json
from pathlib import Path

import pytest

from p1m.recipes.beats import auto_beats, clean, load_beats
from p1m.recipes.context import Ctx
from p1m.recipes.styles import STYLES, Selection, build
from p1m.recipes.styles import page_cuts as pc
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline

ROOT = Path(__file__).resolve().parents[1]
TEXT = ("What if you can give your child something that lasts a lifetime? At MPMA we're giving a limited number of "
        "families that exact opportunity. Introducing the Legacy Membership. For a one-time investment we help you "
        "build a practice right here, and your child receives a lifetime membership including eight classes a "
        "month. Ultimately it is about a better quality of life.").split()


class StubProject:
    def __init__(self, root: Path, sources=None):
        self.root = root
        self.meta = {"sources": sources or {}}

    def dir(self, key):
        return self.root / key


def _timeline(n_clips=3, dur=24.0):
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


def _ctx(tmp_path, tl, sources=None):
    words = [{"i": i, "text": w.text, "start": w.start, "end": w.end}
             for i, w in enumerate(w for it in tl.captions.items for w in it.words)]
    return Ctx(project=StubProject(tmp_path, sources), tl=tl, words=words, end=round(tl.duration, 3), width=1080,
               height=1920, cuts=[round(s, 3) for s in tl.clip_starts()[1:]])


def _els(steps):
    return [s["args"]["element"] for s in steps if s["op"] == "add_graphic"]


def _build(ctx, beats=None, captions=None, effects=("subtle_zoom",)):
    sel = Selection("page_cuts", captions, list(effects), "balanced")
    build(STYLES["page_cuts"], ctx, load_beats(ctx, beats, "balanced"), sel)
    return sel


def test_spec():
    s = STYLES["page_cuts"]
    assert (s.id, s.label, s.skill, s.captions_default) == ("page_cuts", "Page Cuts", "gold-page-cutaway",
                                                           "gold_heroes")
    assert {"gold_heroes", "behind_subject", "bold_pop"} <= set(s.captions_allowed)
    assert Path(pc.PAPER).exists() and Path(pc.WHOOSH).exists()


@pytest.mark.parametrize("captions", ["gold_heroes", "behind_subject", "bold_pop", "none"])
def test_auto_pages_cover_every_cut_and_plan_validates(tmp_path, captions):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl)
    sel = _build(ctx, captions=captions, effects=["subtle_zoom", "whip_pan"])
    res, _ = apply_batch(tl, {}, {"steps": ctx.steps})
    assert res.duration == tl.duration
    pages = [e for e in _els(ctx.steps) if e["type"] == "media"]
    assert pages and all(e["props"]["src"] == pc.PAPER and e["z"] == 10 for e in pages)
    spans = [(p["start"], p["end"]) for p in pages]
    for c in ctx.cuts:                                         # a page over every jump cut
        assert any(a <= c < b for a, b in spans), c
    for p in pages:                                            # approved slide: in from the right in 0.2 s
        assert p["keyframes"][:2] == [{"t": 0, "x": 1.5, "easing": "out_expo"}, {"t": 0.2, "x": 0.5}]
    for a, b in zip(spans, spans[1:]):                         # >= 2.4 s of speaker between pages
        assert b[0] - a[1] >= pc.PLATE_MIN - 1e-6
    # no plate type spoken under a page; every page word starts after the page landed
    for e in _els(ctx.steps):
        if e["type"] == "text" and e.get("z", 0) < 10:
            assert not any(a <= e["start"] + 0.06 < b for a, b in spans), e
            assert not any(e["start"] < a < e["end"] for a, b in spans), e
        if e.get("z", 0) > 10:
            assert any(a + 0.159 <= e["start"] <= b for a, b in spans), e
    # every word on a page was said
    said = {clean(w).lower() for w in TEXT}
    for e in _els(ctx.steps):
        for sp in (e.get("props") or {}).get("spans", []):
            for part in sp["text"].split():
                assert clean(part).lower() in said or not clean(part), part
    whoosh = sorted(s["args"]["at"] for s in ctx.steps if s["op"] == "add_sfx" and s["args"]["tag"] == "whoosh")
    assert round(pages[0]["start"] - 0.08, 3) in whoosh
    assert "whip_pan" not in sel.effects and not any(s["op"] == "set_transition" for s in ctx.steps)
    assert any("only transition" in n for n in ctx.notes)
    gains = {s["args"]["gain_db"] for s in ctx.steps if s["op"] == "add_sfx" and s["args"]["tag"] == "tick"}
    assert -14.0 in gains                                      # page taps


def test_single_take_gets_no_pages_and_a_note(tmp_path):
    tl = _timeline(n_clips=1)
    ctx = _ctx(tmp_path, tl)
    _build(ctx)
    apply_batch(tl, {}, {"steps": ctx.steps})
    assert not any(e["type"] == "media" for e in _els(ctx.steps))
    assert any("continuous take" in n for n in ctx.notes)


def test_landscape_source_asks_for_the_plate(tmp_path):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl, {"s": {"probe": {"video": {"width": 1920, "height": 1080}}}})
    _build(ctx)
    assert any("plate step" in n and "make_plate" in n for n in ctx.notes)


def test_explicit_pages_every_block_type(tmp_path):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl)
    W = {w["text"].strip(".,?").lower(): w["i"] for w in reversed(ctx.words)}
    t = ctx.T
    beats = {"heroes": [{"word": W["lifetime"], "until": t(W["lifetime"]) + 1.0}],
             "extra": {"support": [{"words": [0, 1], "until": t(2) + 0.5}],
                       "list": [{"word": 0, "until": t(2) + 0.5}],
                       "pages": [
                           {"start": t(W["build"]) - 0.3, "end": t(W["build"]) + 3.4, "blocks": [
                               {"type": "line", "words": [W["build"] - 1]},
                               {"type": "hero", "word": W["build"], "y": 0.26, "impact": True},
                               {"type": "hero", "word": W["practice"], "y": 0.4, "gold": True, "enter": "rise"},
                               {"type": "steps", "on": W["build"], "arrow": W["practice"]},
                               {"type": "pulse", "on": W["here"], "rings": [W["here"]]},
                               {"type": "mark", "text": "?", "on": W["here"]}]},
                           {"start": t(W["ultimately"]) - 0.1, "hold": True, "blocks": [
                               {"type": "bars", "bars": [{"label": [W["better"]]},
                                                         {"label": [W["quality"]], "gold": True}]},
                               {"type": "hub", "labels": ["LEGACY", "MEMBERSHIP", W["classes"]],
                                "pop": W["ultimately"], "centre": W["life"]}]}]}}
    _build(ctx, beats)
    res, _ = apply_batch(tl, {}, {"steps": ctx.steps})
    types = [e["type"] for e in _els(ctx.steps) if e.get("z", 0) >= 10]
    assert types.count("media") == 2 and "line" in types and "shape" in types
    last = [e for e in _els(ctx.steps) if e["type"] == "media"][-1]
    assert last["end"] == ctx.end and len(last["keyframes"]) == 2        # the finale holds (no slide-out)
    assert any(e["props"]["spans"][0]["text"] == "01" for e in _els(ctx.steps) if e["type"] == "text")
    assert any("not under a page" in n for n in ctx.notes)               # explicit pages left cuts uncovered


EYEFLY = ROOT / "projects" / "eyefly-reel"
BEATS = ROOT / ".claude" / "skills" / "gold-page-cutaway" / "reference_build" / "eyefly_v12_beats.json"


@pytest.mark.skipif(not (EYEFLY / "timelines" / "v0008.json").exists() or not BEATS.exists(),
                    reason="EyeFly project not on this machine")
def test_eyefly_v12_pages_rebuild_from_the_beat_sheet():
    from p1m.recipes import make_plan
    from p1m.recipes.context import load_ctx
    ctx = load_ctx("eyefly-reel", 8)
    tl = ctx.tl
    plan = make_plan("eyefly-reel", {"style": "page_cuts", "effects": ["subtle_zoom"]},
                     beats=json.loads(BEATS.read_text(encoding="utf-8")), version=8, ctx=ctx)
    apply_batch(tl, {}, plan)
    appr = json.loads((EYEFLY / "plan.json").read_text(encoding="utf-8"))["steps"]

    def key(e):
        sp = (e.get("props") or {}).get("spans") or [{}]
        return (e["type"], sp[0].get("text") or (e.get("props") or {}).get("kind"), e.get("x"), e.get("y"),
                sp[0].get("size"), sp[0].get("color"), json.dumps(sp[0].get("gradient")), e.get("z"),
                json.dumps(e.get("enter")), json.dumps(e.get("exit")), e.get("width"), e.get("height"))
    ours = sorted(key(e) for e in _els(plan["steps"]) if e.get("z", 0) >= 10)
    approved = sorted(key(e) for e in _els(appr) if e.get("z", 0) >= 10)
    assert ours == approved                                    # 76 page elements, same look
    t_ours = sorted((e["start"], e["end"]) for e in _els(plan["steps"]) if e.get("z", 0) >= 10)
    t_appr = sorted((e["start"], e["end"]) for e in _els(appr) if e.get("z", 0) >= 10)
    moved = [(a, b) for a, b in zip(t_appr, t_ours) if abs(a[0] - b[0]) > 1e-6 or abs(a[1] - b[1]) > 1e-6]
    # only the two intentional fixes: 'you' no longer shown before it is said, ULTIMATELY clamped >= page + 0.18
    assert len(moved) <= 2 and all(b[0] > a[0] for a, b in moved)
    wh = lambda st: sorted((s["args"]["at"], s["args"]["gain_db"]) for s in st  # noqa: E731
                           if s["op"] == "add_sfx" and s["args"].get("tag") == "whoosh")
    assert wh(plan["steps"]) == wh(appr)


def test_auto_beats_on_synthetic_never_crash_at_edges(tmp_path):
    for n in (2, 5, 9):
        tl = _timeline(n_clips=n, dur=12.0)
        ctx = _ctx(tmp_path, tl)
        build(STYLES["page_cuts"], ctx, auto_beats(ctx), Selection("page_cuts", None, ["subtle_zoom"]))
        apply_batch(tl, {}, {"steps": ctx.steps})
