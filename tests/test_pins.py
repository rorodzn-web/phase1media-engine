"""The cloud installs the studio PC's exact library versions (scripts/constraints.txt)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pin_versions", ROOT / "scripts" / "pin_versions.py")
pins = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pins)


def test_the_libraries_that_shape_an_edit_are_pinned():
    assert {"av", "faster-whisper", "ctranslate2", "numpy", "onnxruntime", "opencv-python-headless", "pillow",
            "scipy"} <= {n.lower() for n in pins.pinned()}


def test_the_cloud_installs_and_checks_them():
    setup = (ROOT / "scripts" / "setup_cloud.sh").read_text(encoding="utf-8")
    assert f"linux64-gpl-{pins.FFMPEG}.tar.xz" in setup and "sha256sum -c" in setup
    assert setup.count('-c "$PINS"') == 3 and "pin_versions.py --check" in setup
    assert "/scripts/constraints.txt" in (ROOT / "cloud" / "modal" / "app.py").read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="the studio PC is what the list describes")
def test_the_list_still_matches_this_pc():
    assert pins.differences() == [], "run: python scripts/pin_versions.py"
