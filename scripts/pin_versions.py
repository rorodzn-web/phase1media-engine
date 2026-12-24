"""Copy this computer's library versions into scripts/constraints.txt, or compare them with it.

    python scripts/pin_versions.py            # rewrite the list (studio PC only, after the tests pass)
    python scripts/pin_versions.py --check    # exit 1 when a library here differs from the list
"""
from __future__ import annotations

import re
import subprocess
import sys
from importlib import metadata
from pathlib import Path

FILE = Path(__file__).with_name("constraints.txt")
FFMPEG = "9.1"        # the studio PC's; setup_cloud.sh downloads the same one


def pinned() -> dict[str, str]:
    return dict(re.findall(r"^([A-Za-z0-9_.-]+)==(\S+)$", FILE.read_text(encoding="utf-8"), re.M))


def here(name: str) -> str | None:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return None


def ffmpeg_here() -> str | None:
    try:
        first = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True).stdout.split("\n")[0]
    except FileNotFoundError:
        return None
    m = re.search(r"version n?(\d+\.\d+)", first)
    return m[1] if m else first


def differences() -> list[str]:
    """What is here in another version than on the studio PC (a library that isn't installed is fine)."""
    ff = ffmpeg_here()
    return ([] if ff == FFMPEG else [f"ffmpeg: PC {FFMPEG}, here {ff}"]) + [f"{n}: PC {v}, here {here(n)}" for n, v in pinned().items() if here(n) not in (None, v)]


if __name__ == "__main__":
    if "--check" in sys.argv:
        diff = differences()
        print("\n".join(diff) or f"versions ok: {len(pinned())} libraries and ffmpeg match the studio PC")
        sys.exit(bool(diff))
    text = FILE.read_text(encoding="utf-8")
    for n, v in pinned().items():
        text = re.sub(rf"^{re.escape(n)}==\S+$", f"{n}=={here(n) or v}", text, flags=re.M)
    FILE.write_text(text, encoding="utf-8", newline="\n")
    print("updated", FILE)
