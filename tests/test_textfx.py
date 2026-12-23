"""Text animation library (props.textfx): catalogue, validation, TS/Python parity, registry and kit wiring."""
import re
from pathlib import Path

import pytest

from p1m.graphics import textfx as fx
from p1m.timeline.schema import Element

TS = Path(__file__).resolve().parents[1] / "remotion" / "src" / "elements" / "TextFx.tsx"


def test_catalogue_complete_and_unique():
    assert len(fx.TEXT_FX) == 64
    codes = [v["code"] for v in fx.TEXT_FX.values()]
    assert sorted(codes) == sorted([f"A{i:02d}" for i in range(1, 21)] + [f"B{i:02d}" for i in range(1, 21)]
                                   + [f"C{i:02d}" for i in range(1, 25)])
    assert all(v["job"] in fx.SLOTS for v in fx.TEXT_FX.values())
    assert set(fx.SAMPLE_WORDS) == set(fx.TEXT_FX)


def test_ts_catalogue_matches_python():
    src = TS.read_text(encoding="utf-8")
    ts = dict((m[0], (m[1], m[2], int(m[3]))) for m in
              re.findall(r"(\w+): \{code: '(\w\d\d)', job: '(\w+)', frames: (\d+)\}", src))
    py = {k: (v["code"], v["job"], v["frames"]) for k, v in fx.TEXT_FX.items()}
    assert ts == py
    for k in fx.TEXT_FX:   # every id has a builder
        assert re.search(rf"^\s+{k}: \(x\) =>", src, re.M), k


def test_resolve_and_validate():
    assert fx.resolve("A05") == "bounce_drop" and fx.resolve("b19") == "rise"
    cfg = fx.textfx("B02", hold="letter_wave", out="dust_away", speed=1.5, accent="#FFD400")
    assert cfg == {"in": "fade_up", "hold": "letter_wave", "out": "dust_away", "speed": 1.5, "accent": "#FFD400"}
    with pytest.raises(ValueError):
        fx.textfx("dust_away")            # an out animation in the in slot
    with pytest.raises(ValueError):
        fx.resolve("nope")
    with pytest.raises(ValueError):
        fx.validate({"in": "rise", "colour": "#fff"})
    with pytest.raises(ValueError):
        fx.validate({"in": "rise", "speed": 0})
    assert fx.length({"in": "rise", "speed": 2}, "in") == pytest.approx(17 / 60)
    assert fx.slot_config("split_reveal")["tag"] and fx.slot_config("strike_swap")["swap"]
    assert fx.resolve("C16") == "word_cycle" and fx.slot_config("word_cycle")["swap"] == ["Build", "Ship."]
    assert fx.textfx(hold="word_cycle", swap="Build|Ship")["hold"] == "word_cycle"
    assert fx.length({"hold": "gradient_flow"}, "hold") == 0.0


def _el(textfx):
    return {"id": "t1", "type": "text", "start": 0, "end": 2, "x": 0.5, "y": 0.5, "reason": "test word",
            "props": {"spans": [{"text": "HELLO"}], "textfx": textfx}}


def test_schema_rejects_bad_textfx():
    Element.model_validate(_el({"in": "A01"}))
    with pytest.raises(ValueError, match="t1"):
        Element.model_validate(_el({"in": "pixel_break"}))


def test_registry_entry():
    from p1m.graphics.registry import build_registry
    e = next(e for e in build_registry()["effects"] if e["id"] == "animation.text_fx")
    assert len(e["values"]) == 64 and e["status"] == "built"


def test_kit_word_uses_textfx():
    from p1m.recipes import kit
    import inspect
    assert "textfx" in inspect.signature(kit.word).parameters
