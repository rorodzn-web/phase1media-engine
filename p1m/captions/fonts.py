"""Font library: index (static + variable faces), lookup, libass static instances, measurement, import.

Layout: library/fonts/<family-slug>/<files> + the family's licence. `p1m fonts` lists the index,
`p1m fonts import <file...>` adds custom fonts under library/fonts/custom/<family>/.

Two renderers use the library:
- Remotion (browser): loads every face directly; variable fonts get their full weight range.
- libass (burned-in captions): needs static faces selected by family + weight + italic. For variable fonts the engine
  cuts the needed static instance once (fontTools) into library/fonts/.libass/, a flat folder that also mirrors the
  static faces (libass gets ONE fonts dir)."""
from __future__ import annotations

import os
import re
import shutil
import struct
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from ..project import LIBRARY_ROOT
from ..util import P1MError

FONT_EXT = (".ttf", ".otf")


def fonts_dir() -> Path:
    return LIBRARY_ROOT / "fonts"


def libass_dir() -> Path:
    d = fonts_dir() / ".libass"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _names(tt) -> tuple[str, str]:
    name = tt["name"]

    def get(i: int) -> str | None:
        r = name.getName(i, 3, 1, 0x409) or name.getName(i, 1, 0, 0)
        return str(r) if r else None
    return (get(16) or get(1) or "?"), (get(17) or get(2) or "Regular")


def _read_face(path: Path) -> dict | None:
    from fontTools.ttLib import TTFont
    try:
        tt = TTFont(str(path), lazy=True)
    except Exception:
        return None
    fam, style = _names(tt)
    os2 = tt["OS/2"]
    italic = bool(os2.fsSelection & 1) or "italic" in style.lower() or "oblique" in style.lower()
    entry = {"family": fam, "style": style, "weight": int(os2.usWeightClass), "italic": italic,
             "path": str(path), "variable": "fvar" in tt}
    if entry["variable"]:
        axes = {a.axisTag: (a.minValue, a.defaultValue, a.maxValue) for a in tt["fvar"].axes}
        entry["axes"] = axes
        if "wght" in axes:
            entry["weight_range"] = [int(axes["wght"][0]), int(axes["wght"][2])]
            entry["weight"] = int(axes["wght"][1])
    tt.close()
    return entry


@lru_cache(maxsize=1)
def index() -> list[dict]:
    out = []
    for f in sorted(fonts_dir().rglob("*")):
        if f.suffix.lower() not in FONT_EXT or ".libass" in f.parts:
            continue
        e = _read_face(f)
        if e:
            out.append(e)
    return out


def families() -> dict[str, list[dict]]:
    fams: dict[str, list[dict]] = {}
    for e in index():
        fams.setdefault(e["family"], []).append(e)
    return fams


def _covers(e: dict, weight: int) -> bool:
    lo, hi = e.get("weight_range", [e["weight"], e["weight"]])
    return lo <= weight <= hi


def resolve(family: str, weight: int = 400, italic: bool = False) -> dict | None:
    """Closest face of `family`: matching italic preferred (libass synthesises an oblique otherwise); then a static
    face of exactly that weight, else a variable face covering it, else the nearest weight."""
    fam = [f for f in index() if f["family"].lower() == family.lower()]
    if not fam:
        return None
    cands = [f for f in fam if f["italic"] == italic] or fam

    def score(f: dict) -> tuple:
        exact_static = not f["variable"] and f["weight"] == weight
        return (not exact_static, not _covers(f, weight), abs(f["weight"] - weight) if not _covers(f, weight) else 0)
    return min(cands, key=score)


# ------------------------------------------------------------------ libass static faces
def _slug(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "", s)


def libass_face(family: str, weight: int, italic: bool) -> str:
    """Make sure libass can find `family` at `weight`/`italic` in libass_dir(); returns the family name to use in
    \\fn. Static faces are linked; variable faces are instanced once at the requested weight."""
    e = resolve(family, weight, italic)
    if not e:
        return family
    d = libass_dir()
    if not e["variable"]:
        dst = d / Path(e["path"]).name
        if not dst.exists():
            try:
                os.link(e["path"], dst)
            except OSError:
                shutil.copy2(e["path"], dst)
        return e["family"]
    w = min(max(weight, e["weight_range"][0]), e["weight_range"][1])
    dst = d / f"{_slug(e['family'])}-w{w}{'-italic' if e['italic'] else ''}.ttf"
    if not dst.exists():
        _instance(Path(e["path"]), dst, e["family"], w, e["italic"], e.get("axes", {}))
    return e["family"]


def _instance(src: Path, dst: Path, family: str, weight: int, italic: bool, axes: dict) -> None:
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
    loc = {"wght": weight}
    if "opsz" in axes:
        loc["opsz"] = axes["opsz"][2]  # display optical size: captions are large
    for tag, (_, default, _) in axes.items():
        loc.setdefault(tag, default)
    f = instantiateVariableFont(TTFont(str(src)), loc, updateFontNames=False)
    style = {100: "Thin", 200: "ExtraLight", 300: "Light", 400: "Regular", 500: "Medium", 600: "SemiBold",
             700: "Bold", 800: "ExtraBold", 900: "Black"}.get(round(weight / 100) * 100, f"W{weight}")
    full_style = f"{style} Italic" if italic and style != "Regular" else ("Italic" if italic else style)
    ps = f"{_slug(family)}-{_slug(full_style)}"
    name = f["name"]
    for nid, val in ((1, family), (2, "Italic" if italic else "Regular"), (4, f"{family} {full_style}"), (6, ps),
                     (16, family), (17, full_style), (3, f"{ps}-p1m")):
        name.setName(val, nid, 3, 1, 0x409)
    for nid in (21, 22, 25):
        name.removeNames(nameID=nid)
    f["OS/2"].usWeightClass = weight
    sel = f["OS/2"].fsSelection & ~0b1100001
    f["OS/2"].fsSelection = sel | (1 if italic else 0) | (0b1000000 if not italic and weight == 400 else 0)
    f["head"].macStyle = (0b10 if italic else 0) | (0b1 if weight >= 700 else 0)
    tmp = dst.with_suffix(".tmp")
    f.save(tmp)
    tmp.replace(dst)


# ------------------------------------------------------------------ metrics
@lru_cache(maxsize=256)
def _pil_font(path: str, size: int, weight: int | None = None) -> ImageFont.FreeTypeFont:
    # The same letter spacing everywhere: Linux (Modal) would pick another engine than the studio PC and place words elsewhere
    f = ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.BASIC)
    if weight is not None:
        try:
            axes = f.get_variation_axes()
            vals = []
            for a in axes:
                nm = a.get("name", b"")
                nm = nm.decode() if isinstance(nm, bytes) else str(nm)
                if nm.lower().startswith("weight"):
                    vals.append(min(max(weight, a["minimum"]), a["maximum"]))
                elif nm.lower().startswith("optical"):
                    vals.append(a["maximum"])  # same display optical size the libass instance uses
                else:
                    vals.append(a.get("default", a["minimum"]))
            f.set_variation_by_axes(vals)
        except (OSError, AttributeError):
            pass
    return f


def _tables(path: str) -> tuple[bytes, dict]:
    data = Path(path).read_bytes()
    n = struct.unpack(">H", data[4:6])[0]
    return data, {data[12 + 16 * i:16 + 16 * i]: struct.unpack(">I", data[20 + 16 * i:24 + 16 * i])[0]
                  for i in range(n)}


@lru_cache(maxsize=128)
def ascent_ratio(path: str) -> float:
    """winAscent / (winAscent + winDescent): where the baseline sits inside a libass line box (0 = top)."""
    try:
        data, t = _tables(path)
        win_asc, win_desc = struct.unpack(">HH", data[t[b"OS/2"] + 74:t[b"OS/2"] + 78])
        return win_asc / max(win_asc + win_desc, 1)
    except (OSError, KeyError, struct.error):
        return 0.8


@lru_cache(maxsize=128)
def line_em(path: str) -> float:
    """Font line height in ems as libass sizes it: (OS/2 usWinAscent + usWinDescent) / unitsPerEm.

    libass (VSFilter-compatible) makes `Fontsize` equal this line height, so em_px = Fontsize / line_em.
    Measured against libass renders: Poppins 1.762, Anton 1.733, Archivo Black 1.347 (within 1%); the hhea
    metrics PIL reports (Poppins 1.4) are 20-27% off. Falls back to hhea via PIL if a table is missing."""
    try:
        data, t = _tables(path)
        upm = struct.unpack(">H", data[t[b"head"] + 18:t[b"head"] + 20])[0]
        win_asc, win_desc = struct.unpack(">HH", data[t[b"OS/2"] + 74:t[b"OS/2"] + 78])
        if upm and win_asc + win_desc:
            return (win_asc + win_desc) / upm
    except (OSError, KeyError, struct.error):
        pass
    asc, desc = _pil_font(path, 1000).getmetrics()
    return max(asc + desc, 1) / 1000


def text_width(text: str, family: str, weight: int, size_px: float, italic: bool = False) -> float:
    """Advance width of `text` as libass draws it at Fontsize `size_px` (variable fonts at `weight`)."""
    f = resolve(family, weight, italic)
    if not f:
        return len(text) * size_px * 0.62  # conservative estimate for unknown fonts
    em_px = size_px / line_em(f["path"])  # libass Fontsize = line height, not the em square
    pil = _pil_font(f["path"], 200, weight if f["variable"] else None)
    return float(pil.getlength(text)) * em_px / 200


# ------------------------------------------------------------------ import
def import_fonts(paths: list[str | Path]) -> list[dict]:
    """Copy font files into library/fonts/custom/<family>/ and re-index. The user is responsible for the licence
    covering video/social use (we cannot verify it from the file)."""
    added = []
    for p in paths:
        p = Path(p)
        if p.suffix.lower() not in FONT_EXT:
            raise P1MError(f"{p.name}: only .ttf/.otf fonts can be imported")
        e = _read_face(p)
        if not e:
            raise P1MError(f"{p.name}: not a readable font")
        dst_dir = fonts_dir() / "custom" / _slug(e["family"]).lower()
        dst_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, dst_dir / p.name)
        added.append({**e, "path": str(dst_dir / p.name)})
    index.cache_clear()
    return added
