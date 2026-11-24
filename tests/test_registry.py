import json
import typing
from pathlib import Path

from p1m.graphics.registry import REQUIRED, build_registry
from p1m.timeline import schema

REG = json.loads((Path(__file__).resolve().parents[1] / "effects" / "registry.json").read_text(encoding="utf-8"))


def test_registry_entries_match_schema():
    ids = {e["id"] for e in REG["effects"]}
    for kind in typing.get_args(schema.CameraMove.model_fields["kind"].annotation):
        assert f"camera.{kind}" in ids
    for mode in typing.get_args(schema.CaptionStyle.model_fields["mode"].annotation):
        assert f"captions.{mode}" in ids
    easings = next(e for e in REG["effects"] if e["id"] == "camera.easings")["values"]
    assert set(easings) == set(typing.get_args(schema.Easing))
    for e in REG["effects"]:
        assert e["status"] in {"tested", "built", "partial", "pending"}


def test_every_entry_documents_the_spec_fields():
    """Spec section 9: id, name, description, params, preview, use cases, inappropriate uses, default animation,
    compatible sfx, masking requirements, performance."""
    for e in REG["effects"]:
        missing = [k for k in REQUIRED if k not in e]
        assert not missing, (e["id"], missing)


def test_registry_file_is_in_sync_with_code():
    """`p1m effects --write` must have been run after changing effects (new effects become available at once)."""
    built = build_registry()
    assert [e["id"] for e in built["effects"]] == [e["id"] for e in REG["effects"]]


def test_tested_status_requires_a_verified_preview():
    for e in REG["effects"]:
        if e["id"].startswith("graphics.") and e["status"] == "tested":
            assert e["verified"] and e["preview"], e["id"]
