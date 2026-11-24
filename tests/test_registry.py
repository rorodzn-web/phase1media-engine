import json
import typing
from pathlib import Path

from p1m.timeline import schema

REG = json.loads((Path(__file__).resolve().parents[1] / "effects" / "registry.json").read_text())


def test_registry_entries_match_schema():
    ids = {e["id"] for e in REG["effects"]}
    for kind in typing.get_args(schema.CameraMove.model_fields["kind"].annotation):
        assert f"camera.{kind}" in ids
    for mode in typing.get_args(schema.CaptionStyle.model_fields["mode"].annotation):
        assert f"captions.{mode}" in ids
    easings = next(e for e in REG["effects"] if e["id"] == "camera.easings")["values"]
    assert set(easings) == set(typing.get_args(schema.Easing))
    for e in REG["effects"]:
        assert e["status"] in {"tested", "partial", "pending"}
