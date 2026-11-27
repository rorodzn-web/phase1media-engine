"""P2: recipe C as a registry effect renders the same element stack as the owner-approved hand-built V2 words."""
import json
from pathlib import Path

import pytest

from p1m.timeline import ops
from p1m.timeline.schema import Timeline

PLAN = Path(__file__).resolve().parents[1] / "fixtures" / "hormozi-dialed" / "plan_premium_v2.json"
RENDER_KEYS = ("start", "end", "layer", "z", "x", "y", "opacity", "props", "style", "enter", "exit", "keyframes", "sfx")


def _hand_stacks():
    els = [s["args"]["element"] for s in json.loads(PLAN.read_text(encoding="utf-8"))["steps"]
           if s["op"] == "add_graphic"]
    return [els[i:i + 5] for i, e in enumerate(els) if "colorized difference C 1/3" in e.get("reason", "")]


def _render_view(tl: Timeline) -> list[dict]:
    """What the compositor consumes: every element field except ids/reasons/effect bookkeeping."""
    out = []
    for e in tl.model_dump(mode="json")["graphics"]:
        v = {k: e.get(k) for k in RENDER_KEYS}
        # span keys set to null are the same as absent for the renderer (remotion/src/elements/style.ts tests
        # `if (s.shadow)`); the hand-built plan wrote "shadow": null explicitly
        v["props"]["spans"] = [{k: x for k, x in s.items() if x is not None} for s in v["props"]["spans"]]
        out.append(v)
    return out


@pytest.mark.parametrize("stack", _hand_stacks(), ids=lambda s: s[0]["props"]["spans"][0]["text"])
def test_effect_matches_hand_built_recipe_c(stack):
    base = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                    "clips": [{"id": "c", "source": "s", "src_in": 0, "src_out": 31}]})
    hand = base
    for e in stack:
        hand = ops.add_graphic(hand, e)
    d = stack[0]
    sp = d["props"]["spans"][0]
    params = {"start": d["start"], "end": d["end"], "text": sp["text"], "size": sp["size"],
              "gradient": stack[1]["props"]["spans"][0]["gradient"], "x": d["x"], "y": d["y"],
              "fit_width": d["props"]["fit_width"], "enter": d["enter"], "exit": d["exit"],
              "keyframes": d.get("keyframes"), "sfx": d.get("sfx")}
    fx = ops.add_effect(base, "colorized_difference", params)
    assert _render_view(fx) == _render_view(hand)


def test_hand_stacks_found():
    assert len(_hand_stacks()) == 7  # works, crushes, months later, we do, permanent, strategy, dialed


def test_set_light_rays_uses_owner_defaults_and_can_be_removed():
    from p1m.graphics.tokens import LIGHT_RAYS
    base = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                    "clips": [{"id": "c", "source": "s", "src_in": 0, "src_out": 31}]})
    tl = ops.add_graphic(base, {"id": "w", "type": "text", "start": 1, "end": 2, "x": 0.5, "y": 0.26,
                                "reason": "test", "props": {"spans": [{"text": "Thanksgiving"}]}})
    tl = ops.set_light_rays(tl, "w")
    r = tl.graphics[0].style["rays"]
    assert {k: r[k] for k in LIGHT_RAYS} == LIGHT_RAYS and r["origin"] == [0.3, 0.27] and r["origin_to"] == [0.72, 0.27]
    tl = ops.set_light_rays(tl, "w", {"color": "#00A8FF"}, origin=[0.5, 0.3])
    assert tl.graphics[0].style["rays"]["color"] == "#00A8FF" and tl.graphics[0].style["rays"]["origin"] == [0.5, 0.3]
    assert "rays" not in ops.set_light_rays(tl, "w", off=True).graphics[0].style
    with pytest.raises(Exception):
        ops.set_light_rays(tl, "nope")
