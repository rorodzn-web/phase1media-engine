import json
import os

import pytest

from p1m.env.doctor import inspect
from p1m.media.frames import contact_sheet
from p1m.media.ingest import ingest
from p1m.media.probe import detect_color_profile, probe
from p1m.util import fingerprint


def test_doctor_reports_core_fields():
    r = inspect()
    for k in ("os", "cpu_count", "ram_gb", "disk_free_gb", "gpus", "tools", "recommendations"):
        assert k in r
    assert r["tools"]["ffmpeg"]
    assert r["recommendations"]["whisper"]["model"]


def test_probe_10bit(media):
    info = probe(media["talk"])
    v = info["video"]
    assert (v["width"], v["height"], v["fps"], v["bit_depth"]) == (1280, 720, 30.0, 10)
    assert v["color_transfer"] == "bt709"
    assert info["audio"] and info["audio"][0]["channels"] == 1
    assert abs(info["duration"] - 12.0) < 0.1


def test_color_profile_rec709(media):
    c = detect_color_profile(media["talk"])
    assert c["profile"] == "rec709"


def test_sony_slog3_sidecar(media, tmp_path):
    clip = tmp_path / "C0001.MP4"
    clip.write_bytes(media["talk"].read_bytes())
    (tmp_path / "C0001M01.XML").write_text(
        '<NonRealTimeMeta><AcquisitionRecord><Group name="CameraUnitMetadataSet">'
        '<Item name="CaptureGammaEquation" value="s-log3-cine"/>'
        '<Item name="CaptureColorPrimaries" value="S-Gamut3.Cine"/></Group></AcquisitionRecord></NonRealTimeMeta>')
    c = detect_color_profile(clip)
    assert c["profile"] == "s-log3-cine" and c["source"] == "sidecar-xml" and c["gamut"] == "S-Gamut3.Cine"


def test_ingest_never_modifies_original_and_builds_proxy(media, project):
    fp_before = fingerprint(media["talk"])
    mtime = os.path.getmtime(media["talk"])
    res = ingest(project, [media["talk"]], proxy_height=360)
    e = res[0]
    assert fingerprint(media["talk"]) == fp_before and os.path.getmtime(media["talk"]) == mtime
    proxy = project.resolve(e["proxy"])
    pi = probe(proxy)
    assert pi["video"]["height"] == 360 and pi["video"]["bit_depth"] == 8
    assert abs(pi["duration"] - e["duration"]) < 0.1  # proxy timing == original timing
    # cached: second ingest is a no-op
    again = ingest(project, [media["talk"]], proxy_height=360)
    assert again[0]["proxy"] == e["proxy"]
    assert json.loads(project.meta_path.read_text())["sources"]["talk"]["original"] == str(media["talk"].resolve())


def test_ingest_folder_registers_every_file(media, project, tmp_path):
    """Regression: ingesting a folder recursed and the outer call saved a stale (empty) registry."""
    import shutil
    folder = tmp_path / "clips"
    folder.mkdir()
    for name in ("a.wav", "b.wav"):
        shutil.copy(media["whoosh"], folder / name)
    (folder / "notes.txt").write_text("not media")
    res = ingest(project, [folder], make_proxies=False)
    assert len(res) == 2
    assert set(json.loads(project.meta_path.read_text())["sources"]) == {"a", "b"}


def test_contact_sheet(media, tmp_path):
    idx = contact_sheet(media["talk"], 12.0, tmp_path / "cs", count=6, cols=3)
    assert len(idx["frames"]) == 6
    from PIL import Image
    im = Image.open(idx["sheet"])
    assert im.width == 3 * 400
