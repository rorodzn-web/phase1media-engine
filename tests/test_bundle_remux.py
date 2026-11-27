"""P0/P3 cloud plumbing: portable project bundles, audio-only remux, SFX softening (offline)."""
import json

import numpy as np
import pytest

from p1m.bundle import TOKEN, export_bundle, import_bundle
from p1m.media.ingest import ingest
from p1m.project import ENGINE_ROOT, Project
from p1m.render.remux import picture_diff, remux_audio
from p1m.sfx_source import soften
from p1m.timeline.schema import Timeline
from p1m.util import P1MError

LIB_SFX = str(ENGINE_ROOT / "library" / "sfx" / "pop_soft_01.wav").replace("/", "\\")


def _tl(path: str, sfx_path: str | None = None) -> dict:
    d = {"project": "t", "version": 1, "sources": {"talk": {"path": path, "proxy": "proxies\\talk_720p.mp4"}},
         "clips": [{"id": "c", "source": "talk", "src_in": 0, "src_out": 3}]}
    if sfx_path:
        d["audio"] = {"sfx": [{"id": "s1", "path": sfx_path, "at": 1.0, "gain_db": -12}]}
    return d


def test_bundle_round_trip_makes_paths_portable(media, tmp_path):
    proj = Project.create("bund", root=tmp_path / "pc")
    ingest(proj, [media["talk"]])
    sid = next(iter(proj.meta["sources"]))
    orig = proj.meta["sources"][sid]["original"]
    (proj.root / "timelines" / "v0001.json").write_text(json.dumps(_tl(orig.replace("/", "\\"), LIB_SFX)))
    (proj.root / "make_plan.py").write_text("print('portable')\n")
    b = export_bundle(proj, tmp_path / "bundles", footage_mode="copy", log=lambda *a: None)
    tl = json.loads((b / "timelines" / "v0001.json").read_text())
    assert tl["sources"]["talk"]["path"] == "footage/talk.mp4"
    assert tl["sources"]["talk"]["proxy"] == "proxies/talk_720p.mp4"
    assert tl["audio"]["sfx"][0]["path"] == TOKEN + "/library/sfx/pop_soft_01.wav"
    assert (b / "footage" / "talk.mp4").exists() and (b / "make_plan.py").exists()
    assert not json.loads((b / "bundle.json").read_text())["warnings"]

    p2 = import_bundle(b, projects_root=tmp_path / "cloud", log=lambda *a: None)
    tl2 = json.loads((p2.root / "timelines" / "v0001.json").read_text())
    assert tl2["audio"]["sfx"][0]["path"] == str(ENGINE_ROOT / "library/sfx/pop_soft_01.wav").replace("\\", "/")
    assert p2.meta["sources"][sid]["original"].startswith(str(p2.root))
    with pytest.raises(P1MError):
        import_bundle(b, projects_root=tmp_path / "cloud", log=lambda *a: None)   # no silent overwrite


def test_bundle_import_detects_corrupt_footage(media, tmp_path):
    proj = Project.create("bund2", root=tmp_path / "pc")
    ingest(proj, [media["talk"]])
    b = export_bundle(proj, tmp_path / "bundles", footage_mode="copy", log=lambda *a: None)
    with open(b / "footage" / "talk.mp4", "ab") as f:
        f.write(b"x")
    with pytest.raises(P1MError, match="checksum"):
        import_bundle(b, projects_root=tmp_path / "cloud", log=lambda *a: None)


def test_picture_diff_ignores_sound_only_changes(media):
    a = Timeline.model_validate(_tl(str(media["talk"]), str(media["whoosh"])))
    b = a.model_copy(deep=True)
    b.audio.sfx[0].gain_db = -20
    b.audio.sfx[0].path = str(media["impact"])
    b.version = 2
    assert picture_diff(a, b) == []
    c = b.model_copy(deep=True)
    c.clips[0].src_out = 2.5
    assert picture_diff(a, c) == ["clips"]


def test_remux_refuses_picture_changes(media, tmp_path):
    a = Timeline.model_validate(_tl(str(media["talk"])))
    c = a.model_copy(deep=True)
    c.clips[0].src_out = 2.0
    with pytest.raises(P1MError, match="full render"):
        remux_audio(c, a, tmp_path / "missing.mp4", tmp_path / "o.mp4", tmp_path)


def test_soften_eases_into_hit_and_adds_tail():
    sr = 48000
    t = np.arange(int(2.0 * sr)) / sr
    riser = (np.random.default_rng(1).standard_normal(len(t)) * (t / 2.0) ** 2).astype(np.float32)  # noise build
    y = soften(np.stack([riser, riser], 1), sr, fade_start=1.3, fade_end=1.95, reverb_s=1.0)
    assert len(y) == len(riser) + sr and abs(np.abs(y).max() - 10 ** (-3 / 20)) < 1e-3

    def rms(x, a, b):
        return float(np.sqrt((x[int(a * sr):int(b * sr), 0] ** 2).mean()))
    assert rms(y, 1.9, 2.0) < 0.25 * rms(y, 1.1, 1.3)          # no slam into the hit
    assert rms(y, 2.1, 2.4) > 0.02 * rms(y, 1.1, 1.3)          # reverb tail rings past it
    assert rms(y, 2.95, 3.0) < rms(y, 2.1, 2.4)                 # and decays
