"""Every Word: the caption style measured frame by frame from the owner's reel DhVen0MRmFy (2026-12-27).

Every spoken word is on screen. Connecting words are small and white, tucked against one big coloured word; a block
has up to two groups, the first behind the head and the second in front on the chest. All words of a block slide in
from the same side, never stop drifting, and leave together. Coloured letters recolour the picture behind them.

`tones(colour)` turns ONE brand colour into the (light, deep) pair; `word(...)` builds one element; the block layout
lives in p1m/recipes/everyword.py. Drawn by remotion/src/elements/EveryWord.tsx."""
from __future__ import annotations

import colorsys
from functools import lru_cache
from typing import Any, Optional

FONT = "P1M Everyword"
TRACKING = -0.07
FROM = ("bottom", "left", "right", "top")
OUT = ("whip_left", "whip_right", "genie", "flicker", "none", "whip_up", "blink", "shrink", "fade", "pass")   # from whip_up on: Glass
KEYS = {"text", "size", "weight", "font", "tracking", "color", "light", "deep", "from", "out", "target", "rock", "sweep",
        "glow", "shadow", "curve", "fit", "dist", "cam", "cam_at", "quick", "texture", "rays"}
RAYS = {"from", "to", "start", "seconds", "strength", "length", "decay", "ramp", "color"}   # moving light, WordRays.tsx
# the reel's own pairs (light over a dark picture, deep over a bright one)
REEL = {"pink": ("#F69FAA", "#EA1F40"), "green": ("#18FF09", "#12F07A"), "blue": ("#16FFFD", "#0D9DF5")}
MIN_LUMA = 0.50      # the light tone is at least this bright, so any brand colour reads on a dark picture


# EveryWord.tsx slideAt: how far a word still has to travel k frames (30 a second) after it appears, in frame widths
SLIDE = (0.28, 0.2, 0.154, 0.124, 0.102, 0.085, 0.072, 0.061, 0.052, 0.043, 0.037, 0.031, 0.026, 0.0215, 0.0175, 0.0145,
         0.0115, 0.009, 0.0065, 0.0042, 0.002, 0.0)


def slide_at(t: float, life: float, dist: float = SLIDE[0]) -> float:
    """Travel left (frame widths, on the side the word comes from) `t` seconds after it appeared."""
    k0, g = t * 30, dist / SLIDE[0]
    k = k0 if k0 <= 6 else 6 + (k0 - 6) * 15 / (max(17.0, life * 24) - 6)
    n = len(SLIDE) - 1
    if k <= 0:
        return dist
    if k >= n:
        return -min(14.0, k - n) * 0.0018
    i = int(k)
    return g * (SLIDE[i] + (SLIDE[i + 1] - SLIDE[i]) * (k - i))


def _rgb(h: str) -> tuple[float, float, float]:
    h = h.strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"not a hex colour: {h}")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))  # type: ignore[return-value]


def _hex(c) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, v)) * 255):02X}" for v in c)


def luma(h: str) -> float:
    r, g, b = _rgb(h)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _orange(color: str) -> bool:
    h, s, v = colorsys.rgb_to_hsv(*_rgb(color))
    return 14 <= h * 360 <= 42 and s >= 0.6 and v >= 0.9


def tones(color: str) -> tuple[str, str]:
    """(light, deep) for one brand colour. The brand colour itself is the deep tone (over bright pictures); over dark
    pictures it is lifted to MIN_LUMA: blues slide toward cyan like the reel, everything else is tinted with white.
    A colour that is already bright is the light tone itself, and gets a richer, darker deep tone so it still reads on a bright wall."""
    for pair in REEL.values():                     # the reel's own colours keep their measured pair
        if color.upper() in pair:
            return pair
    r, g, b = _rgb(color)
    if _orange(color):                             # golden over dark, strong orange over bright: blends like the blue
        hh, ss, v = colorsys.rgb_to_hsv(r, g, b)
        return (_hex(colorsys.hsv_to_rgb(min(47.0, hh * 360 + 13.5) / 360, max(0.88, ss * 0.9), 1.0)),
                _hex(colorsys.hsv_to_rgb(max(14.0, hh * 360 - 6.3) / 360, 1.0, max(v, 0.96))))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.08:                                   # white / grey / black brand colours: readable white to grey
        return "#FFFFFF", _hex((max(r, 0.72),) * 3)
    if luma(color) >= MIN_LUMA:
        hh, ss, v = colorsys.rgb_to_hsv(r, g, b)
        if 40 < hh * 360 < 70:                     # gold and yellow darken toward bronze, not olive
            hh = max(38.0, hh * 360 - 8) / 360
        return _hex((r, g, b)), _hex(colorsys.hsv_to_rgb(hh, min(1.0, ss * 1.25 + 0.05), v * 0.78))
    light = (r, g, b)
    if 185 <= h * 360 <= 250:                      # blue: brightest at cyan, keep it vivid
        for i in range(41):
            k = i / 40
            light = colorsys.hsv_to_rgb(h + (180 / 360 - h) * k, max(0.72, 0.95 - 0.1 * k), 1.0)
            if luma(_hex(light)) >= MIN_LUMA + 0.12:
                break
    else:
        for i in range(41):
            k = i / 40
            light = tuple(v + (1 - v) * k for v in colorsys.hsv_to_rgb(h, min(1.0, colorsys.rgb_to_hsv(r, g, b)[1]), 1.0))
            if luma(_hex(light)) >= MIN_LUMA + 0.12:
                break
    return _hex(light), _hex((r, g, b))


def curve(light: str, deep: str) -> str:
    """How fast the letters turn deep as the picture behind them gets brighter: blues and bright oranges glide, other warm colours snap, and
    colours that are bright to begin with (green, gold, yellow) keep their tone until the brightest highlights."""
    h, s, _ = colorsys.rgb_to_hsv(*_rgb(deep))
    if _orange(deep):
        return "soft"
    if luma(light) - luma(deep) < 0.14:
        return "late"
    return "soft" if 170 <= h * 360 <= 265 and s > 0.2 else "hard"


@lru_cache(maxsize=512)
def ink(text: str, weight: int = 800, tracking: float = TRACKING, exact: bool = False, font: str = FONT) -> tuple[float, float]:
    """(left overhang, ink width) of a word in ems, with tracking, as the renderer draws it. The width includes the air after the
    last letter, which makes a lone "I" far too tall; `exact` leaves it out (Glass; Every Word keeps the sizes the owner approved)."""
    from ..captions.fonts import _pil_font, resolve
    f = resolve(font, weight)
    if not f:
        return 0.0, len(text) * 0.55
    pen = _pil_font(f["path"], 1000, weight if f["variable"] else None)
    b = pen.getbbox(text)
    if exact and (m := pen.getmask(text).getbbox()):
        return b[0] / 1000, (m[2] - m[0]) / 1000 + tracking * (len(text) - 1)
    return b[0] / 1000, (b[2] - b[0]) / 1000 + tracking * (len(text) - 1)


def validate(cfg: Any) -> dict:
    if not isinstance(cfg, dict):
        raise ValueError("props.everyword must be an object")
    bad = set(cfg) - KEYS
    if bad:
        raise ValueError(f"props.everyword: unknown key(s) {sorted(bad)} (allowed: {sorted(KEYS)})")
    if not str(cfg.get("text") or "").strip():
        raise ValueError("props.everyword.text is empty")
    if not 0.01 <= float(cfg.get("size", 0)) <= 1.0:
        raise ValueError("props.everyword.size must be 0.01-1.0 (em / frame width)")
    if cfg.get("from", "bottom") not in FROM:
        raise ValueError(f"props.everyword.from must be one of {FROM}")
    if cfg.get("out", "none") not in OUT:
        raise ValueError(f"props.everyword.out must be one of {OUT}")
    if bool(cfg.get("light")) != bool(cfg.get("deep")):
        raise ValueError("props.everyword: light and deep go together")
    if cfg.get("rays") is not None:
        r = cfg["rays"]
        if not isinstance(r, dict) or set(r) - RAYS or not all(len(r.get(k) or ()) == 2 for k in ("from", "to")):
            raise ValueError(f"props.everyword.rays needs from and to ([x, y] of the light); allowed: {sorted(RAYS)}")
        if not 0 < float(r.get("strength", 1)) <= 1.5:
            raise ValueError("props.everyword.rays.strength must be above 0 and at most 1.5 (1 = as in the reel)")
    for k in ("color", "light", "deep"):
        if cfg.get(k):
            _rgb(cfg[k])
    return cfg


def word(id: str, text: str, start: float, end: float, *, x: float, y: float, size: float, layer: str,
         color: Optional[str] = None, pair: Optional[tuple[str, str]] = None, from_: str = "bottom", out: str = "none",
         weight: int = 800, tracking: float = TRACKING, z: int = 0, sfx: Optional[list] = None, reason: str = "",
         **extra: Any) -> dict:
    """One caption word (or tight run of words). x, y = the middle of its ink / capitals, in frame fractions."""
    p: dict[str, Any] = {"text": text, "size": round(size, 5), "weight": weight, "tracking": tracking, "font": FONT,
                         "color": color or "#FFFFFF", "from": from_, "out": out}
    if pair:
        p["light"], p["deep"], p["color"] = pair[0], pair[1], pair[0]
        p["curve"] = curve(*pair)
    p.update({k: v for k, v in extra.items() if v is not None})
    return {"id": id, "type": "text", "start": round(start, 4), "end": round(end, 4), "layer": layer, "z": z,
            "x": round(x, 5), "y": round(y, 5), "props": {"everyword": validate(p), "text": text},
            "style": {"font": FONT, "weight": weight, "size": round(size, 5), "color": p["color"]},
            "enter": {"preset": "none", "duration": 0}, "exit": {"preset": "none", "duration": 0},
            "sfx": sfx or [], "reason": reason or f"every-word caption: '{text}'"}
