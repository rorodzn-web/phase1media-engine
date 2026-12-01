"""Swiss Split recipe (style swiss_split, skill swiss-split): reproduces the owner-approved EyeFly v2 plan from its beat
sheet, builds valid auto plans that keep the style's rules, and the preparation geometry matches the approved plate.
No GPU, no renders."""
import json
from pathlib import Path

import pytest

from p1m.project import ENGINE_ROOT
from p1m.recipes import catalog as cat
from p1m.recipes.beats import clean, load_beats
from p1m.recipes.context import Ctx
from p1m.recipes.styles import STYLES, Selection, build
from p1m.recipes.styles import swiss_split as sw
from p1m.timeline.batch import apply_batch
from p1m.timeline.schema import Timeline

TEXT = ("Welcome to the Masterclass. This is all about how to build a successful coaching practice. And I'm really "
        "excited to share it with you. My name is Eric and I'll be your host. Here's why. You are curious about "
        "growing your practice. Ultimately you want to help people have a better quality of life.").split()
EYEFLY = ENGINE_ROOT / "projects" / "eyefly-swiss"
BEATS = ENGINE_ROOT / ".claude" / "skills" / "swiss-split" / "reference_build" / "beats_eyefly.json"


class StubProject:
    def __init__(self, root: Path):
        self.root = root
        self.meta = {"sources": {}}

    def dir(self, key):
        return self.root / key


def _timeline(sources=None, dur=24.0):
    """4 clips; default = one source with jump cuts (an unprepared pacing cut)."""
    per = dur / 4
    sources = sources or ["s", "s", "s", "s"]
    clips, src_t = [], 0.0
    for i, s in enumerate(sources):
        if i and sources[i - 1] == s:
            src_t += 0.5                                     # same source again = a jump cut
        clips.append({"id": f"c{i + 1:03d}", "source": s, "src_in": round(src_t, 3), "src_out": round(src_t + per, 3)})
        src_t += per
    step = dur / (len(TEXT) + 1)
    words = [{"text": w, "start": round(0.1 + k * step, 3), "end": round(0.1 + k * step + step * 0.8, 3)}
             for k, w in enumerate(TEXT)]
    items = [{"id": f"cap{k:03d}", "start": ws[0]["start"], "end": ws[-1]["end"], "words": ws}
             for k, ws in enumerate(words[i:i + 4] for i in range(0, len(words), 4))]
    return Timeline.model_validate({"project": "t", "sources": {s: {"path": f"{s}.mp4"} for s in set(sources)},
                                    "clips": clips, "captions": {"items": items},
                                    "output": {"width": 1080, "height": 1920}})


def _ctx(root, tl):
    words = [{"i": i, "text": w.text, "start": w.start, "end": w.end}
             for i, w in enumerate(w for it in tl.captions.items for w in it.words)]
    return Ctx(project=StubProject(root), tl=tl, words=words, end=round(tl.duration, 3), width=1080, height=1920,
               cuts=[round(s, 3) for s in tl.clip_starts()[1:]])


def _build(ctx, beats=None, **sel):
    s = Selection(style="swiss_split", **sel)
    build(STYLES["swiss_split"], ctx, load_beats(ctx, beats, s.intensity), s)
    return ctx.steps


def _els(steps):
    return [s["args"]["element"] for s in steps if s["op"] == "add_graphic"]


def test_spec_and_catalog_lock_the_own_captions():
    spec = STYLES["swiss_split"]
    assert (spec.label, spec.skill, spec.captions_default, spec.captions_allowed) == \
        ("Swiss Split", "swiss-split", "swiss_typed", ["swiss_typed"])
    entry = next(s for s in cat.catalog()["styles"] if s["id"] == "swiss_split")
    assert entry["captions_locked"] is True                  # the app shows "Included with Swiss Split"


def test_auto_plan_keeps_the_style_rules(tmp_path):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl)
    steps = _build(ctx, captions="bold_pop", effects=["subtle_zoom", "whip_pan"])
    res, _ = apply_batch(tl, {}, {"steps": steps})
    assert res.duration == tl.duration
    notes = " ".join(ctx.notes)
    assert "preparation" in notes and "don't fit" in notes and "subtle_zoom" in notes
    assert not any(s["op"] == "set_transition" for s in steps)
    st = ctx._swiss
    assert [sc.mode for sc in st.scenes][0] == "split"
    assert any(sc.mode == "full" for sc in st.scenes)        # layout switches on the jump cuts
    cuts = sw._jump_cuts(ctx)
    for c in cuts:
        assert any(sc.mode == "full" and abs(sc.start - c) < 1e-3 for sc in st.scenes)
    # camera only on full-screen scenes, never on the card
    for s in steps:
        if s["op"] == "add_camera_move":
            a = s["args"]
            assert any(sc.mode == "full" and sc.start - 1e-3 <= a["start"] and a["end"] <= sc.end for sc in st.scenes)
            assert max(k["scale"] for k in a["keys"]) <= 1.09
    els = _els(steps)
    fields = [e for e in els if e["layer"] == "background"]
    assert len(fields) == sum(1 for sc in st.scenes if sc.mode == "split")
    assert all(Path(e["props"]["src"]).name.startswith("field_") for e in fields)
    caps = [e for e in els if e.get("z") == 30]
    assert caps and {e["y"] for e in caps} <= {sw.CAP_Y, sw.CAP_Y_FULL}
    assert all(e["props"]["spans"][0]["font"] == "Inter" and e["props"]["spans"][0]["weight"] == 700 for e in caps)
    stage = [e for e in els if e["layer"] == "foreground" and e.get("z") != 30]
    assert stage and all(e["y"] <= sw.STAGE_Y1 for e in stage)
    said = {clean(w).lower() for w in TEXT}
    for e in els:
        for sp in e.get("props", {}).get("spans", []):
            for part in sp["text"].split():
                assert clean(part).lower() in said or not clean(part), f"'{part}' was never said"
    sfx = [s["args"] for s in steps if s["op"] == "add_sfx"]
    keys = [a for a in sfx if "mech_key" in a["path"]]
    assert keys and {a["gain_db"] for a in keys} <= {-22.0, -18.0, -24.0, -20.0}
    assert sum(1 for a in sfx if "bass_boom" in a["path"]) == 1
    assert not any("whoosh" in a["path"] or "swoosh" in a["path"] or "iphone" in a["path"] for a in sfx)
    assert any(s["op"] == "hide_captions" for s in steps)


def test_prepared_base_layout_comes_from_the_plates(tmp_path):
    srcs = ["x_cardplate", "x_vplate", "x_cardplate", "x_cardplate"]
    tl = _timeline(srcs)
    for a, b in zip(tl.clips, tl.clips[1:]):             # layout cuts are continuous in source time
        if a.source != b.source:
            b.src_in, b.src_out = a.src_out, a.src_out + (b.src_out - b.src_in)
    tl = Timeline.model_validate(tl.model_dump())
    ctx = _ctx(tmp_path, tl)
    steps = _build(ctx)
    apply_batch(tl, {}, {"steps": steps})
    assert not any("preparation" in n for n in ctx.notes)
    runs = sw._merge_modes(ctx._swiss.scenes)
    assert [m for _, _, m in runs] == ["split", "full", "split"]
    assert abs(runs[1][0] - 6.0) < 1e-3 and abs(runs[1][1] - 12.0) < 1e-3
    # an explicit beat sheet whose layout differs from the plate is flagged
    ctx2 = _ctx(tmp_path, tl)
    _build(ctx2, {"extra": {"scenes": [{"start": 0.0}, {"start": 3.0, "mode": "full"}, {"start": 8.0}]}})
    assert any("differs from the prepared plate" in n for n in ctx2.notes)


def test_title_shortcut_and_components(tmp_path):
    tl = _timeline()
    ctx = _ctx(tmp_path, tl)
    beats = {"extra": {"series": "MASTERCLASS", "scenes": [
        {"start": 0.0, "field": "black", "title": {"setup": [0, 2], "key": [3, 3], "bold": [3]}},
        {"start_word": 4, "field": "grey", "stage": [
            {"type": "typed", "spans": ["How to ", {"b": "build"}], "at": {"w": 9}, "to": {"w": 11, "off": 0.2},
             "y": 0.155, "size": 0.1, "caret": True},
            {"type": "steps", "at": {"w": 11}, "highlight": {"w": 15}, "arrow": {"w": 13}},
            {"type": "swap", "words": [{"w": 13, "at": {"w": 13}}, {"w": 15, "at": {"w": 15}, "dot": True}]},
            {"type": "circles", "items": ["BUILD", "PRACTICE"], "at": {"w": 15}},
            {"type": "boom", "at": {"w": 15}}]},
        {"start_word": 16, "mode": "full", "push": 19},
        {"start_word": 26, "field": "orange", "title": {"key": [26, 28], "bold": [28]}}]}}
    steps = _build(ctx, beats)
    apply_batch(tl, {}, {"steps": steps})
    texts = ["".join(sp["text"] for sp in e["props"]["spans"]) for e in _els(steps) if e["type"] == "text"]
    assert "Welcome to the" in texts and "Masterclass." in texts and "How to build" in texts
    assert "MASTERCLASS" in texts and "01 / 03" in texts                       # explicit scenes: counter on
    carets = [e for e in _els(steps) if e["type"] == "shape" and e.get("keyframes") and e["width"] == 0.0055]
    assert carets and {e["style"]["fill"] for e in carets} <= {sw.ORANGE, sw.WHITE}
    orange_title = next(e for e in _els(steps) if e["type"] == "text" and e["props"]["spans"][-1]["text"] == "."
                        and e["start"] >= ctx.T(26) - 1e-3)
    assert orange_title["props"]["spans"][-1]["color"] == sw.WHITE           # accent is white on the orange field
    assert sum(1 for s in steps if s["op"] == "add_sfx" and "bass_boom" in s["args"]["path"]) == 1
    assert sum(1 for s in steps if s["op"] == "add_camera_move") == 1


def test_card_geometry_matches_the_approved_plate():
    from p1m.recipes.styles import _swiss_prep as prep
    g = prep.card_geometry(1920, 1080, 45.0)                 # EyeFly: 16:9 1080p, head top 45 px
    assert (g["cx0"], g["cx1"], g["cy0"], g["cy1"], g["rad"], g["scale"], g["top"]) == \
        (72, 1009, 1411, 1763, 30, 0.64, 1324)
    a = prep.hole_alpha(108, 192, k=2)
    assert a[int(0.82 * 192), 54] == 0 and a[20, 54] == 255   # hole in the card, field everywhere else


@pytest.mark.skipif(not (EYEFLY / "plan.json").exists() or not BEATS.exists(), reason="EyeFly v2 project not here")
def test_reproduces_the_approved_eyefly_plan():
    from p1m.recipes import load_ctx, make_plan

    def canon(v):
        if isinstance(v, float):
            return round(v, 3)
        if isinstance(v, dict):
            return {k: canon(x) for k, x in sorted(v.items()) if k not in ("id", "reason")}
        if isinstance(v, list):
            return [canon(x) for x in v]
        return v

    def keyset(steps, op):
        if op == "add_graphic":
            return sorted(json.dumps(canon(s["args"]["element"]), sort_keys=True) for s in steps if s["op"] == op)
        if op == "add_sfx":
            return sorted((Path(s["args"]["path"]).name, round(s["args"]["at"], 3), s["args"]["gain_db"])
                          for s in steps if s["op"] == op)
        return sorted(json.dumps(canon(s["args"]), sort_keys=True) for s in steps if s["op"] == op)

    approved = json.loads((EYEFLY / "plan.json").read_text(encoding="utf-8"))["steps"]
    beats = json.loads(BEATS.read_text(encoding="utf-8"))
    ctx = load_ctx("eyefly-swiss", 10)
    ref = json.loads((ENGINE_ROOT / "projects/eyefly-reel/timelines/v0008.json").read_text(encoding="utf-8"))
    for w, r in zip(ctx.words, (w for it in ref["captions"]["items"] for w in it["words"])):
        w["start"], w["end"] = round(r["start"], 3), round(r["end"], 3)   # the approved script's word source
    plan = make_plan("eyefly-swiss", {"style": "swiss_split"}, beats, version=10, ctx=ctx)
    assert not plan["notes"]
    for op in ("add_graphic", "add_sfx", "add_camera_move"):
        assert keyset(plan["steps"], op) == keyset(approved, op), op
