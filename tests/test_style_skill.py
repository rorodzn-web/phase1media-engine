"""Premium Editorial Reel skill support: caption items that yield to a graphic (burn_in), the hide_captions op,
`timeline apply @file` args, and the skill file itself referencing only real effects/tokens/ops."""
import json
import re
from pathlib import Path

import pytest
from click.testing import CliRunner

from p1m.captions.ass import build_ass
from p1m.captions.build import to_srt
from p1m.graphics import tokens
from p1m.graphics.effects import META
from p1m.timeline import ops
from p1m.timeline.schema import Timeline

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".claude" / "skills" / "premium-editorial-reel" / "SKILL.md"


def _w(text, a, b):
    return {"text": text, "start": a, "end": b}


def _tl():
    return Timeline.model_validate({
        "project": "t", "sources": {"s": {"path": "x.mp4"}},
        "clips": [{"id": "c", "source": "s", "src_in": 0, "src_out": 4}],
        "captions": {"enabled": True, "items": [
            {"id": "cap0", "start": 0.0, "end": 1.5, "words": [_w("what", 0.0, 0.5), _w("if", 0.5, 1.5)]},
            {"id": "cap1", "start": 1.5, "end": 2.5, "words": [_w("something", 1.5, 2.5)]},
            {"id": "cap2", "start": 2.5, "end": 3.4, "words": [_w("lifetime", 2.5, 3.4)]}]}})


def test_hide_captions_by_range_and_ids_and_back():
    tl = ops.hide_captions(_tl(), start=1.6, end=3.4)
    assert [i.burn_in for i in tl.captions.items] == [True, False, False]
    tl = ops.hide_captions(tl, item_ids=["cap2"], show=True)
    assert [i.burn_in for i in tl.captions.items] == [True, False, True]
    with pytest.raises(Exception):
        ops.hide_captions(_tl(), start=5, end=6)          # nothing there
    with pytest.raises(Exception):
        ops.hide_captions(_tl())                          # no range / ids


def test_hidden_captions_are_not_burned_in_but_stay_in_sidecars():
    tl = ops.hide_captions(_tl(), item_ids=["cap1"])
    ass = build_ass(tl).lower()  # default style is uppercase
    assert "what" in ass and "lifetime" in ass and "something" not in ass
    assert "something" in to_srt(tl.captions.items)


def test_timeline_apply_reads_args_from_file(tmp_path, monkeypatch):
    from p1m import cli
    calls = {}

    class Store:
        def load(self):
            return _tl()

        def save(self, tl, msg):
            calls["tl"], calls["msg"] = tl, msg
            return tl

        def diff(self, a, b):
            return []
    monkeypatch.setattr(cli, "_store", lambda p: (None, Store()))
    args = tmp_path / "args.json"
    args.write_text(json.dumps({"start": 1.6, "end": 3.4}), encoding="utf-8-sig")  # BOM as PowerShell writes it
    r = CliRunner().invoke(cli.main, ["timeline", "apply", "x", "hide_captions", f"@{args}", "-m", "a b c"])
    assert r.exit_code == 0, r.output
    assert [i.burn_in for i in calls["tl"].captions.items] == [True, False, False]


def test_skill_references_real_effects_styles_gradients_and_ops():
    text = SKILL.read_text(encoding="utf-8")
    # every `effect_id` written in the treatment table exists
    table = text.split("## Treatment table")[1].split("## Placement")[0]
    rows = [r.split("|") for r in table.splitlines() if r.startswith("| ") and not r.startswith("| Page")]
    named = [eid for r in rows for eid in re.findall(r"`([a-z_]+)`", r[2])]  # the "Treatment" column
    assert len(named) >= 15
    for eid in named:
        assert eid in META, f"skill names unknown effect {eid}"
    for style in re.findall(r'"style":"([a-z_]+)"', text):
        assert style in tokens.FONTS, style
    for g in re.findall(r'"gradient":"([a-z_]+)"', text):
        assert g in tokens.GRADIENTS, g
    for op in ("add_effect", "hide_captions", "merge_captions", "update_graphic", "shift_graphic", "remove_graphic"):
        assert op in text and hasattr(ops, op), op
