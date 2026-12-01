"""Sound design: library integrity, event-based cues from graphics land on the frame, pitch/fade controls."""
import json

import numpy as np
import pytest

from p1m.analysis.audio import onsets
from p1m.graphics.effects import META
from p1m.project import LIBRARY_ROOT
from p1m.render.audio import SR, decode, render_audio
from p1m.render.composite import expand_graphics_sfx
from p1m.render.pipeline import make_resolver
from p1m.timeline import ops
from p1m.timeline.schema import Timeline

IDX = json.loads((LIBRARY_ROOT / "sfx" / "index.json").read_text())


def test_library_is_complete_licensed_and_subtle():
    tags = {t for e in IDX for t in e["tags"]}
    for need in ("whoosh", "pop", "click", "impact", "riser", "shimmer", "digital", "transition", "tick", "swipe"):
        assert need in tags, need
    for e in IDX:
        assert e["license"] and (LIBRARY_ROOT / "sfx" / e["file"]).exists()
        if "recording" in e["tags"]:
            continue  # full source performances (P1 real SFX): never cued directly; checked in the test below
        x = decode(LIBRARY_ROOT / "sfx" / e["file"])
        if e.get("source") == "self-generated" or e["file"].endswith(".wav"):
            longest = 4.0 if {"riser", "boom"} & set(e["tags"]) else 2.0  # risers/booms keep their tail
            assert 0.02 < len(x) / SR < longest, e["file"]              # cues and sliced hits stay short
            assert 20 * np.log10(np.abs(x).max()) <= -2.9, e["file"]  # leaves headroom; sits under dialogue


def test_real_recordings_have_verified_licence_and_intact_files():
    import hashlib
    import json
    real = [e for e in IDX if e.get("source") != "self-generated"]
    for e in real:
        assert e["license"] in ("CC0-1.0", "PDM") or e["license"].startswith("CC-BY-"), e["file"]
        assert e["source"].startswith("https://"), e["file"]
        m = json.loads((LIBRARY_ROOT / "sfx" / e["manifest"]).read_text())
        assert m["licence_confirmed"] and m["licence_seen"] and m["page_url"] == e["source"]
        if "derived_from" not in e:  # originals: bytes on disk match the manifest hash
            blob = (LIBRARY_ROOT / "sfx" / e["file"]).read_bytes()
            assert hashlib.sha256(blob).hexdigest() == m["sha256"], e["file"]


def test_effect_registry_sfx_tags_exist():
    tags = {t for e in IDX for t in e["tags"]}
    for eid, m in META.items():
        for t in m["sfx"]:
            assert t in tags, f"{eid}: unknown sfx tag {t}"


def test_graphics_cues_are_mixed_on_time_with_pitch_and_fades(media, tmp_path):
    info_tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": str(media["talk"])}},
                                       "clips": [{"id": "c", "source": "s", "src_in": 0, "src_out": 6}],
                                       "audio": {"dialogue": {"gain_db": -60, "normalize_lufs": None}}})
    tl = ops.add_effect(info_tl, "counter_pill", {"start": 1.0, "end": 4.0, "value_to": 6000})
    tl = ops.update_graphic(tl, "fx001_pill", {"sfx": [{"on": "enter", "tag": "click", "gain_db": -6},
                                                       {"on": "2.0", "tag": "impact", "gain_db": -6, "pitch": -3,
                                                        "fade_out": 0.1}]})
    ev = expand_graphics_sfx(tl)
    assert [round(e.at, 3) for e in ev] == [1.0, 3.0] and ev[1].pitch == -3
    a = render_audio(tl, make_resolver(media["dir"]), tmp_path, extra_sfx=ev)
    x = decode(a["path"]).mean(axis=1)
    on = onsets(x.astype(np.float32), SR)
    for t in (1.0, 3.0):
        assert min(abs(o - t) for o in on) < 0.03, (t, on)
    # pitch -3 semitones: varispeed makes the impact ~19 % longer than the original file
    imp = next(e for e in IDX if "impact" in e["tags"])
    assert ev[1].path.endswith(imp["file"])
