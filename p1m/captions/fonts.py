"""Font library index: family/weight -> file, plus text measurement for layout decisions."""
from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from ..project import LIBRARY_ROOT

STYLE_WEIGHTS = {"thin": 100, "extralight": 200, "light": 300, "regular": 400, "book": 400, "medium": 500,
                 "semibold": 600, "bold": 700, "extrabold": 800, "black": 900, "heavy": 900}


def fonts_dir() -> Path:
    return LIBRARY_ROOT / "fonts"


@lru_cache(maxsize=1)
def index() -> list[dict]:
    out = []
    for f in sorted(fonts_dir().glob("*")):
        if f.suffix.lower() not in (".ttf", ".otf"):
            continue
        try:
            fam, style = ImageFont.truetype(str(f), 20).getname()
        except OSError:
            continue
        key = style.lower().replace(" ", "").replace("italic", "") or "regular"
        out.append({"family": fam, "style": style, "weight": STYLE_WEIGHTS.get(key, 400),
                    "italic": "italic" in style.lower(), "path": str(f)})
    return out


def resolve(family: str, weight: int = 400, italic: bool = False) -> dict | None:
    """Closest face of `family`: matching italic flag preferred (libass synthesises an oblique otherwise),
    then nearest weight."""
    fam = [f for f in index() if f["family"].lower() == family.lower()]
    if not fam:
        return None
    cands = [f for f in fam if f["italic"] == italic] or fam
    return min(cands, key=lambda f: abs(f["weight"] - weight))


@lru_cache(maxsize=256)
def _pil_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


@lru_cache(maxsize=64)
def ascent_ratio(path: str) -> float:
    """winAscent / (winAscent + winDescent): where the baseline sits inside a libass line box (0 = top)."""
    try:
        data = Path(path).read_bytes()
        n = struct.unpack(">H", data[4:6])[0]
        tables = {data[12 + 16 * i:16 + 16 * i]: struct.unpack(">I", data[20 + 16 * i:24 + 16 * i])[0]
                  for i in range(n)}
        win_asc, win_desc = struct.unpack(">HH", data[tables[b"OS/2"] + 74:tables[b"OS/2"] + 78])
        return win_asc / max(win_asc + win_desc, 1)
    except (OSError, KeyError, struct.error):
        return 0.8


@lru_cache(maxsize=64)
def line_em(path: str) -> float:
    """Font line height in ems as libass sizes it: (OS/2 usWinAscent + usWinDescent) / unitsPerEm.

    libass (VSFilter-compatible) makes `Fontsize` equal this line height, so em_px = Fontsize / line_em.
    Measured against libass renders: Poppins 1.762, Anton 1.733, Archivo Black 1.347 (within 1%); the hhea
    metrics PIL reports (Poppins 1.4) are 20-27% off. Falls back to hhea via PIL if a table is missing."""
    try:
        data = Path(path).read_bytes()
        n = struct.unpack(">H", data[4:6])[0]
        tables = {data[12 + 16 * i:16 + 16 * i]: struct.unpack(">I", data[20 + 16 * i:24 + 16 * i])[0]
                  for i in range(n)}
        upm = struct.unpack(">H", data[tables[b"head"] + 18:tables[b"head"] + 20])[0]
        os2 = tables[b"OS/2"]
        win_asc, win_desc = struct.unpack(">HH", data[os2 + 74:os2 + 78])
        if upm and win_asc + win_desc:
            return (win_asc + win_desc) / upm
    except (OSError, KeyError, struct.error):
        pass
    asc, desc = _pil_font(path, 1000).getmetrics()
    return max(asc + desc, 1) / 1000


def text_width(text: str, family: str, weight: int, size_px: float, italic: bool = False) -> float:
    f = resolve(family, weight, italic)
    if not f:
        return len(text) * size_px * 0.62  # conservative estimate for unknown fonts
    em_px = size_px / line_em(f["path"])  # libass Fontsize = line height, not the em square
    return float(_pil_font(f["path"], 200).getlength(text)) * em_px / 200
