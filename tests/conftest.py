from pathlib import Path

import pytest

from p1m import testmedia as tm
from p1m.util import ffmpeg_base, run


@pytest.fixture(scope="session")
def media(tmp_path_factory) -> dict:
    d = tmp_path_factory.mktemp("media")
    out = {
        "talk": tm.talking_head(d / "talk.mp4", duration=12.0, size=(1280, 720)),
        "music": tm.music_bed(d / "music.wav", duration=20),
        "whoosh": tm.sfx_whoosh(d / "whoosh.wav"),
        "impact": tm.sfx_impact(d / "impact.wav"),
    }
    cuts = d / "cuts.mp4"
    run(ffmpeg_base() + ["-f", "lavfi", "-i", "color=red:s=320x240:d=2", "-f", "lavfi", "-i", "color=blue:s=320x240:d=2",
                         "-f", "lavfi", "-i", "testsrc2=s=320x240:d=2", "-filter_complex", "[0][1][2]concat=n=3:v=1[v]",
                         "-map", "[v]", "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cuts)])
    out["cuts"] = cuts
    out["dir"] = d
    return out


@pytest.fixture(scope="session")
def transcript() -> dict:
    return tm.script_transcript()


@pytest.fixture
def project(tmp_path):
    from p1m.project import Project
    return Project.create("Test Project", root=tmp_path)


@pytest.fixture(autouse=True)
def _no_owner_sounds(tmp_path_factory, monkeypatch):
    """Tests run as on a machine without the owner's own sounds (library/sfx/owner is gitignored), so approved
    plans reproduce the same everywhere; tests/test_sound_rules.py switches them on with its own fixture."""
    from p1m import sound_rules
    monkeypatch.setattr(sound_rules, "OWNER_ROOT", tmp_path_factory.getbasetemp() / "no_owner_sfx")
    sound_rules.owner_index.cache_clear()
    yield
    sound_rules.owner_index.cache_clear()
