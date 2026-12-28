"""Custom captions (2026-12-12): the client builds the caption look in the app's Captions step instead of picking a
fixed preset - look (font pairing), colour + finish for the big words, how the white words look and how many sit on
screen, and where it all goes relative to the speaker. Mirrors the owner's two reference boards:
Caption Style Library (claude.ai/artifact/BG5CmjnCD9BrMDT1poNBsd) and Caption Placement Library
(claude.ai/artifact/QN1jp3CqifpszmdrE8UMVz).

`catalog_section()` is exported into catalog/options.json (`caption_system`), so the app's live previews and the
engine read the same fonts, colours and placements. `custom(ctx, beats, intensity)` is the caption preset; it reads
`ctx.caption_options` (the job's selection.caption_options).

v2 (2026-12-13, HQ Captions step: placement -> fonts -> colours -> finish): mix-your-own fonts (`pay_font`,
`small_font`, `small_weight`), five more looks (Caption Style Library + Purple Pack), a Flat finish for the running
captions, the client's own big-word colour (`custom_color`), a running-caption colour (`small_color`) and the client's
drag / resize of each word group (`offsets`). The catalog only advertises a v2 choice once it is in RENDER_CHECKED
(a real test render on the studio PC has been looked at); the engine accepts them all either way."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import caption_fx, kit
from .beats import INTENSITY, Beats, clean, line_end
from .context import Ctx

# ---------- looks: font pairings (fonts are all in library/fonts) ----------
# role: f = family, w = weight, case = upper | lower | title | none, tr = tracking (em), i = italic
LOOKS = {
    "gold_page": {"label": "Gold Page", "blurb": "Heavy caps hero words with clean bold white captions.",
                  "pay": {"f": "League Spartan", "w": 900, "case": "upper", "tr": -0.02},
                  "small": {"f": "Poppins", "w": 700, "case": "none", "tr": -0.02},
                  "color": "honey", "finish": "glow", "placement": "behind_chest"},
    "bold": {"label": "Bold", "blurb": "One heavy rounded sans, lowercase, as spoken.",
             "pay": {"f": "Montserrat", "w": 900, "case": "lower", "tr": -0.03},
             "small": {"f": "Montserrat", "w": 800, "case": "lower", "tr": -0.02},
             "color": "boldorange", "finish": "glow", "placement": "overlap"},
    "dusk": {"label": "Gold Dusk", "blurb": "Tall condensed headline words with bold white setups.",
             "pay": {"f": "Anton", "w": 400, "case": "upper", "tr": 0.0},
             "small": {"f": "Poppins", "w": 700, "case": "none", "tr": -0.02},
             "color": "dusk", "finish": "glow", "placement": "stacked"},
    "property": {"label": "Property Hero", "blurb": "Wide extra-bold caps with thin running captions.",
                 "pay": {"f": "Montserrat", "w": 900, "case": "upper", "tr": -0.02},
                 "small": {"f": "Inter", "w": 400, "case": "none", "tr": -0.01},
                 "color": "plum", "finish": "standard", "placement": "behind_chest"},
    "editorial": {"label": "Editorial Serif", "blurb": "A luxury serif for the big words, light captions.",
                  "pay": {"f": "Bodoni Moda", "w": 700, "case": "title", "tr": 0.0},
                  "small": {"f": "Inter", "w": 300, "case": "none", "tr": -0.01},
                  "color": "lavender", "finish": "standard", "placement": "behind_chest"},
    "p1m1": {"label": "Editorial Mix", "blurb": "Italic serif big words with light sans captions.",
             "pay": {"f": "Instrument Serif", "w": 400, "case": "none", "tr": 0.0, "i": True},
             "small": {"f": "Inter", "w": 300, "case": "none", "tr": -0.01},
             "color": "lavender", "finish": "standard", "placement": "behind_chest"},
    "expressive": {"label": "Expressive", "blurb": "Loud heavy caps for skits and big personalities.",
                   "pay": {"f": "Archivo Black", "w": 400, "case": "upper", "tr": -0.02},
                   "small": {"f": "Poppins", "w": 700, "case": "none", "tr": -0.02},
                   "color": "sunsetdeep", "finish": "glow", "placement": "above_head"},
    # v2: Caption Style Library ("library") and Purple Pack ("pack") pairings
    "swiss": {"label": "Swiss Typed", "blurb": "Clean typed sans for both, no shouting.", "source": "library",
              "pay": {"f": "Inter", "w": 700, "case": "none", "tr": -0.02},
              "small": {"f": "Inter", "w": 400, "case": "none", "tr": -0.01},
              "color": "swissorange", "finish": "flat", "placement": "lower_third"},
    "pp_default": {"label": "Default", "blurb": "Heavy caps big words with crisp semibold captions.", "source": "pack",
                   "pay": {"f": "Montserrat", "w": 900, "case": "upper", "tr": -0.02},
                   "small": {"f": "Inter", "w": 600, "case": "none", "tr": -0.01},
                   "color": "honey", "finish": "glow", "placement": "behind_chest"},
    "pp_data": {"label": "Data driven", "blurb": "Tall condensed numbers and facts with a technical sans.",
                "source": "pack",
                "pay": {"f": "Bebas Neue", "w": 400, "case": "upper", "tr": 0.01},
                "small": {"f": "Space Grotesk", "w": 500, "case": "none", "tr": -0.01},
                "color": "electric", "finish": "standard", "placement": "centered"},
    "pp_premium": {"label": "Premium", "blurb": "A display serif for the big words, quiet captions.", "source": "pack",
                   "pay": {"f": "DM Serif Display", "w": 400, "case": "none", "tr": 0.0},
                   "small": {"f": "Inter", "w": 400, "case": "none", "tr": -0.01},
                   "color": "champagne", "finish": "standard", "placement": "behind_chest"},
    "pp_hype": {"label": "Hype mode", "blurb": "Loud condensed caps with marker captions.", "source": "pack",
                "pay": {"f": "Anton", "w": 400, "case": "upper", "tr": 0.0},
                "small": {"f": "Permanent Marker", "w": 400, "case": "none", "tr": 0.0},
                "color": "fire", "finish": "glow", "placement": "above_head"},
}

# ---------- v2 fonts the client can mix (HQ Captions step 2) ----------
# big words: id -> (family, weight, italic). The look's case and tracking are kept.
PAY_FONTS = {
    "montserrat": ("Montserrat", 900, False), "league_spartan": ("League Spartan", 900, False),
    "anton": ("Anton", 400, False), "bebas": ("Bebas Neue", 400, False), "archivo_black": ("Archivo Black", 400, False),
    "poppins": ("Poppins", 700, False), "manrope": ("Manrope", 800, False),
    "space_grotesk": ("Space Grotesk", 700, False), "inter": ("Inter", 800, False),
    "dm_serif": ("DM Serif Display", 400, False), "dm_serif_italic": ("DM Serif Display", 400, True),
    "bodoni": ("Bodoni Moda", 700, False), "cormorant": ("Cormorant Garamond", 700, False),
    "instrument_serif": ("Instrument Serif", 400, True), "playfair_italic": ("Playfair Display", 700, True),
    "permanent_marker": ("Permanent Marker", 400, False), "caveat": ("Caveat", 700, False),
    "jetbrains_mono": ("JetBrains Mono", 700, False),
}
# running captions: id -> (family, weights)
SMALL_FONTS = {
    "poppins": ("Poppins", [500, 700]), "montserrat": ("Montserrat", list(range(300, 1000, 100))),
    "inter": ("Inter", list(range(300, 900, 100))), "league_spartan": ("League Spartan", list(range(400, 1000, 100))),
    "manrope": ("Manrope", list(range(400, 900, 100))), "space_grotesk": ("Space Grotesk", list(range(400, 800, 100))),
    "archivo_black": ("Archivo Black", [400]), "jetbrains_mono": ("JetBrains Mono", [500, 600, 700]),
    "caveat": ("Caveat", [700]),
}

# v2 features the catalog advertises. Add a name only after a real test render on the studio PC was checked
# (ground rule of the HQ caption to-do): "looks_v2", "fonts", "white_flat", "custom_colors", "small_colors", "offsets".
RENDER_CHECKED: set[str] = {"looks_v2", "fonts", "white_flat", "custom_colors", "small_colors", "offsets",  # 2026-12-13 PC
                             # v2 placements checked on capsys-test (check/v2/grab_pl_*)
                             *(f"placement:{p}" for p in ("headroom", "sandwich", "walk_in", "upper_third",
                                                          "under_speaker", "kinetic", "letterbox",
                                                          "split_card")),
                             "placement:every_word",     # 2026-12-27, ew-r1-options-test + ew-capsys-test
                             "animations"}               # 2026-12-28, all 61 on capsys-test (v46-v54)

# ---------- colours: the 25 engine colours of the Caption Style Library ----------
COLORS = [
    ("honey", "gold", "Honey Gold", ["#FFE07A", "#F5A524"], 90, None, "#F5A524"),
    ("dusk", "gold", "Dusk Gold", None, None, "#F5CC11", "#DEB20D"),
    ("deepgold", "gold", "Deep Gold", ["#E0A21C", "#B97409"], 90, None, "#E0A21C"),
    ("champagne", "gold", "Champagne Gold", ["#FFF0A6", "#F5E14B", "#C9A23A"], 180, None, "#F5E14B"),
    ("olive", "gold", "Olive Gold", ["#D8CA86", "#9C8F55", "#6B5F3D"], 180, None, "#B0A365"),
    ("sunset", "warm", "Sunset", ["#FF7835", "#FFA500"], 90, None, "#FF7835"),
    ("sunsetdeep", "warm", "Sunset Deep", ["#FFC61A", "#FF7A3D"], 90, None, "#FF7A3D"),
    ("boldorange", "warm", "Bold Orange", None, None, "#F15A07", "#F15A07"),
    ("fire", "warm", "Fire", ["#FF3838", "#FFAD00"], 90, None, "#FF6A1C"),
    ("swissorange", "warm", "Swiss Orange", None, None, "#E6905C", "#E6905C"),
    ("electric", "cool", "Electric", ["#00A8FF", "#00E5FF"], 90, None, "#00A8FF"),
    ("electricdeep", "cool", "Electric Deep", ["#00BFFF", "#4A86FF"], 90, None, "#4A86FF"),
    ("aqua", "cool", "Aqua Green", ["#4DFFE4", "#1FE58E"], 90, None, "#2AF5C0"),
    ("teal", "cool", "Teal", ["#D9F7FF", "#5BB6D6", "#2F7FA3"], 180, None, "#5BB6D6"),
    ("ice", "cool", "Ice", ["#FFFFFF", "#70D6FF"], 90, None, "#70D6FF"),
    ("neon", "cool", "Neon", ["#00E5FF", "#C5FF36"], 90, None, "#5CF29A"),
    ("neonpink", "cool", "Neon Pink", ["#FF5FCF", "#FFB3EC", "#A8FEFC"], 90, None, "#FF5FCF"),
    ("volt", "cool", "Volt", None, None, "#D4FF3A", "#D4FF3A"),
    ("lavender", "purple", "Lavender", ["#EADFFF", "#A98BE0", "#6E4AA8"], 180, None, "#A98BE0"),
    ("purple", "purple", "Purple", ["#9A6CC0", "#74468E", "#5A2F73"], 180, None, "#9A6CC0"),
    ("violet", "purple", "Violet", ["#6366F1", "#D946EF"], 90, None, "#9D56F0"),
    ("plum", "purple", "Luxe Plum", ["#C59ACE", "#381849"], 180, None, "#C59ACE"),
    ("rose", "light", "Rose", ["#FFF1EC", "#F2BDB5", "#D9959A"], 180, None, "#F2BDB5"),
    ("silk", "light", "White Silk", ["#FFFFFF", "#F2EEF8", "#D9D2E6"], 180, None, "#FFFFFF"),
    ("white", "light", "White", None, None, "#FFFFFF", "#FFFFFF"),
]
FAMILIES = {"gold": "Gold", "warm": "Orange & red", "cool": "Blue, aqua & neon", "purple": "Purple",
            "light": "Soft & white"}


def flat_hex(stops: list[str] | None, color: str | None) -> str:
    """One solid colour: the colour itself, the middle stop of three, the even mix of two."""
    if not stops:
        return color or "#FFFFFF"
    if len(stops) == 3:
        return stops[1]
    a, b = stops
    # half rounds up (like the boards' and the app's Math.round), not Python's round-half-to-even
    return "#" + "".join(f"{int((int(a[1 + 2 * i:3 + 2 * i], 16) + int(b[1 + 2 * i:3 + 2 * i], 16)) / 2 + 0.5):02X}"
                         for i in range(3))


def color(cid: str) -> dict:
    for c in COLORS:
        if c[0] == cid:
            cid_, fam, name, stops, angle, solid, glow = c
            return {"id": cid_, "family": fam, "name": name, "gradient": stops, "angle": angle, "color": solid,
                    "glow": glow, "flat": flat_hex(stops, solid)}
    raise KeyError(f"unknown caption colour '{cid}'")


HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _hex(v, what: str) -> str:
    if not isinstance(v, str) or not HEX.match(v):
        raise ValueError(f"{what}: '{v}' is not a #RRGGBB colour")
    return v.upper()


def check_custom_color(v) -> dict | None:
    """{"solid": "#RRGGBB"} or {"gradient": [2-3 x "#RRGGBB"], "angle": 0-360}; None stays None."""
    if v is None:
        return None
    if not isinstance(v, dict):
        raise ValueError("custom_color must be an object")
    if set(v) == {"solid"}:
        return {"solid": _hex(v["solid"], "custom_color.solid")}
    if set(v) <= {"gradient", "angle"} and "gradient" in v:
        stops = v["gradient"]
        if not isinstance(stops, list) or not 2 <= len(stops) <= 3:
            raise ValueError("custom_color.gradient needs 2 or 3 colours")
        angle = v.get("angle", 90)
        if not isinstance(angle, (int, float)) or not 0 <= angle <= 360:
            raise ValueError("custom_color.angle must be 0-360")
        return {"gradient": [_hex(c, "custom_color.gradient") for c in stops], "angle": angle}
    raise ValueError("custom_color must be {solid} or {gradient, angle}")


def luminance(hex_color: str) -> float:
    """WCAG relative luminance (0 = black, 1 = white)."""
    def ch(x: int) -> float:
        c = x / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def paint(cid: str, finish: str, custom: dict | None = None) -> dict:
    """Span paint for a big word: {grad|color, glow, shadow} as kit.word takes it. `custom` (the client's own
    colour) replaces the catalog colour; the finish still applies (glow in the solid / the gradient's even mix)."""
    c = color(cid)
    if custom:
        if "solid" in custom:
            c = {**c, "gradient": None, "angle": None, "color": custom["solid"], "glow": custom["solid"],
                 "flat": custom["solid"]}
        else:
            mid = flat_hex(custom["gradient"], None)
            c = {**c, "gradient": custom["gradient"], "angle": custom.get("angle", 90), "color": None, "glow": mid,
                 "flat": mid}
    alpha = "59" if (not custom and cid in ("white", "silk")) else "66"
    if finish == "flat":
        return {"grad": None, "color": c["flat"], "glow": None, "shadow": False}
    grad = {"colors": c["gradient"], "angle": c["angle"]} if c["gradient"] else None
    glow = {"color": c["glow"] + alpha, "blur": 14} if finish == "glow" else None
    return {"grad": grad, "color": None if grad else c["color"], "glow": glow, "shadow": finish == "standard"}


BRIGHT = 0.6                  # picture brightness (0..1) from which pale letters need help
BRIGHT_SHADOW = {"x": 0, "y": 3, "blur": 18, "color": "rgba(0,0,0,0.8)"}


SMALL_EDGE = {"x": 0, "y": 2, "blur": 10, "color": "rgba(0,0,0,0.9)"}
SMALL_HALO = {"color": "rgba(0,0,0,0.5)", "blur": 9}


def _on_bright(ctx: Ctx, t: float, x: float, y: float, w: float, h: float) -> bool:
    """Is any third of the word over something bright (a white shirt between two dark jacket sides)?"""
    ls = [ctx.luma(t, x + k * w / 3, y, w=w / 3, h=h) for k in (-1, 0, 1)]
    return any(v is not None and v >= BRIGHT for v in ls)


def _edge_small(ctx: Ctx, els: list[dict]) -> None:
    """Pale running words wash out on a white shirt or wall. If one does, every running word of the video gets a tight
    dark edge (one look; it can't be seen on a dark background). The chosen colour stays."""
    small = []
    for e in els:
        sp = (e.get("props") or {}).get("spans") or []
        if e.get("layer") != "behind_subject" and sp and not sp[0].get("gradient") \
                and luminance(str(sp[0].get("color") or kit.WHITE)[:7]) > 0.5:
            small.append((e, sp[0]))

    def bright(e, s):
        cap, shift = kit.cap_metrics(s.get("font", "Poppins"), int(s.get("weight") or 700))
        k = ctx.width / ctx.height
        return _on_bright(ctx, (e["start"] + e["end"]) / 2, e["x"], e["y"] + shift * s["size"] * k,
                          kit.text_w(s["text"], s["size"], s.get("font", "Poppins"), int(s.get("weight") or 700)),
                          cap * s["size"] * k)
    if any(bright(e, s) for e, s in small):
        for _, s in small:
            s["shadow"] = SMALL_EDGE
            s.setdefault("glow", SMALL_HALO)


FINISHES = {"standard": ("Soft shadow", "The colour as the style draws it, with a soft shadow."),
            "glow": ("Soft glow", "A soft glow in the word's own colour."),
            "flat": ("Flat", "One solid colour. No gradient, shadow or glow.")}
WHITE_FINISHES = {"shadow": ("Soft shadow", "Reads on any background."),
                  "glow": ("Soft glow", "A gentle halo in the caption colour. Best on darker footage."),
                  "flat": ("Flat", "No shadow or glow.")}
WORDS = {1: ("One word at a time", "Hard swap on every word."),
         3: ("Up to 3 words", "Words build in as they are said, then the line clears."),
         5: ("Up to 5 words", "Longer phrases for calm reels.")}

# ---------- placements (Caption Placement Library); `preview` drives the app's live frame ----------
# preview items: k = pay | small, layer = behind | front, x/y = centre (fractions), fit = max width share,
# max = size cap (fraction of width), text = sample, left = left-aligned at x
PLACEMENTS = {
    "behind_chest": {"label": "Behind the head + chest captions", "mask": True,
                     "blurb": "Big words behind your head, white words in front of your chest.",
                     "preview": [{"k": "pay", "t": "sold", "layer": "behind", "x": .5, "y": .305, "fit": .8, "max": .30},
                                 {"k": "small", "t": "in nine days", "layer": "front", "x": .5, "y": .725, "fit": .84, "max": .08}]},
    "stacked": {"label": "Stacked lockup", "mask": True,
                "blurb": "A short white setup over the head, the big word behind it.",
                "preview": [{"k": "small", "t": "Wake up to", "layer": "front", "x": .5, "y": .2, "fit": .6, "max": .088},
                            {"k": "pay", "t": "views", "layer": "behind", "x": .5, "y": .32, "fit": .79, "max": .34}]},
    "overlap": {"label": "Overlapping setup word", "mask": True,
                "blurb": "A small word sits on the big word's shoulders, both behind your head.",
                "preview": [{"k": "pay", "t": "listed", "layer": "behind", "x": .5, "y": .305, "fit": .88, "max": .34},
                            {"k": "setup", "t": "just", "layer": "behind", "x": .5, "y": .222, "fit": .44, "max": .15}]},
    "above_head": {"label": "Above the head", "mask": False,
                   "blurb": "Big words in the space above your head. No masking, the fastest option.",
                   "preview": [{"k": "pay", "t": "sold", "layer": "front", "x": .5, "y": .19, "fit": .72, "max": .22},
                               {"k": "small", "t": "in nine days", "layer": "front", "x": .5, "y": .725, "fit": .84, "max": .08}]},
    "all_behind": {"label": "Every word behind the head", "mask": True,
                   "blurb": "Every word big and behind your head, one at a time. The slowest to render.",
                   "preview": [{"k": "pay", "t": "listed", "layer": "behind", "x": .5, "y": .3, "fit": .86, "max": .32}]},
    "centered": {"label": "Centered", "mask": False,
                 "blurb": "White words centred just under your chin; key words in colour.",
                 "preview": [{"k": "small", "t": "this home just", "layer": "front", "x": .5, "y": .585, "fit": .84, "max": .095},
                             {"k": "pay", "t": "sold", "layer": "front", "x": .5, "y": .65, "fit": .4, "max": .11}]},
    "lower_third": {"label": "Lower third", "mask": False,
                    "blurb": "One calm line near the bottom; key words in colour.",
                    "preview": [{"k": "small", "t": "a home that feels like you", "layer": "front", "x": .5, "y": .742, "fit": .84, "max": .058}]},
    "hook_title": {"label": "Hook title at the top", "mask": False,
                   "blurb": "A title stays at the top for the whole reel, white captions at the chest.",
                   "preview": [{"k": "small", "t": "3 things buyers", "layer": "front", "x": .5, "y": .155, "fit": .66, "max": .084},
                               {"k": "pay", "t": "miss", "layer": "front", "x": .5, "y": .212, "fit": .4, "max": .15},
                               {"k": "small", "t": "first, the roof", "layer": "front", "x": .5, "y": .725, "fit": .84, "max": .08}]},
}


# ---------- v2 placements (HQ engine to-do step 5): the Purple Pack / placement-board extras ----------
# Each entry mirrors HQ's EXTRA_PLACEMENTS word boxes (purple-pack.ts) so the tile preview matches the render.
def _pv(k, t, layer, top, lft, w, h, **kw):
    """Preview item from an HQ word box (top, left, width, height in % of the 9:16 frame)."""
    hpx = 16 / 9
    size = round(min(h / 100 * hpx / 0.7, 0.36), 3)
    return {"k": k, "t": t, "layer": layer, "x": round((lft + w / 2) / 100, 3), "y": round((top + h / 2) / 100, 3),
            "fit": round(w / 100, 3), "max": size, **kw}


PLACEMENTS_V2 = {
    "headroom": {"label": "Headroom", "mask": True, "group": "behind",
                 "blurb": "Big words in the space above your head.",
                 "preview": [_pv("pay", "sold", "behind", 22, 14, 72, 11),
                             _pv("small", "in nine days", "front", 70, 8, 84, 5)]},
    "sandwich": {"label": "Sandwich", "mask": True, "group": "behind",
                 "blurb": "Words behind your head and again in front of your chest.",
                 "preview": [_pv("small", "this home", "front", 14, 30, 40, 4),
                             _pv("pay", "sold", "behind", 20, 12, 76, 13),
                             _pv("small", "in just", "front", 62, 22, 56, 4),
                             _pv("pay", "nine days", "front", 67, 26, 48, 7)]},
    "walk_in": {"label": "Walk-in backdrop", "mask": True, "group": "behind",
                "blurb": "A full-width word you stand in front of.",
                "preview": [_pv("pay", "home", "behind", 24, 2, 96, 20),
                            _pv("small", "in nine days", "front", 70, 8, 84, 5)]},
    "every_word": {"label": "Every Word", "mask": True, "group": "behind",
                   "blurb": "Every word you say, sliding in and out with its own sounds. Big words in your brand colours, "
                            "small words in white. Uses its own font.",
                   "preview": [_pv("small", "but we got", "behind", 33, 26, 48, 4),
                               _pv("pay", "more", "behind", 37, 6, 84, 11),
                               _pv("small", "good", "front", 50, 14, 26, 4),
                               _pv("pay", "news", "front", 53.5, 6, 84, 11),
                               _pv("small", "for you", "front", 64, 50, 32, 4)]},
    "upper_third": {"label": "Upper third", "mask": False, "group": "front",
                    "blurb": "Captions in the top third, clear of your face.",
                    "preview": [_pv("small", "this home just", "front", 14, 14, 72, 6),
                                _pv("pay", "sold", "front", 21, 26, 48, 7)]},
    "under_speaker": {"label": "Under the speaker", "mask": False, "group": "front",
                      "blurb": "One clean line under your chin.",
                      "preview": [_pv("small", "this home just sold", "front", 56, 12, 76, 5)]},
    "kinetic": {"label": "Full-screen kinetic", "mask": False, "group": "front", "dim": 0.55,
                "blurb": "Words fill the dimmed frame, line by line.",
                "preview": [_pv("pay", "sold", "front", 13, 8, 84, 13),
                            _pv("small", "this home just", "front", 66, 10, 80, 7)]},
    "letterbox": {"label": "Letterbox band", "mask": False, "group": "layout", "frame": "letterbox",
                  "blurb": "Captions in the black band under the picture.",
                  "preview": [_pv("small", "this home just sold", "front", 72, 20, 60, 4)]},
    "split_card": {"label": "Split card", "mask": False, "group": "layout", "frame": "split_card",
                   "blurb": "Captions on a card under your shot.",
                   "preview": [_pv("small", "this home just sold", "front", 72, 16, 68, 5)]},
}
# layouts that need a second picture (b-roll / screen recording): accepted, drawn as "centered" with a note
PLACEMENTS_NEED_SECOND = {"bubble": "Screen + face bubble"}
# placements the owner dropped (2026-12-13): old picks fall back to the nearest layout that is still offered
PLACEMENT_ALIASES = {"shoulder": "behind_chest", "shoulders_low": "behind_chest", "free_side": "centered",
                     "follows_head": "centered", "framing": "above_head", "seam": "centered", "green": "centered",
                     "split_seam": "centered", "green_screen": "centered", "letterbox_band": "letterbox",
                     "face_bubble": "bubble"}
ALL_PLACEMENTS = {**PLACEMENTS, **PLACEMENTS_V2, **{k: {} for k in PLACEMENTS_NEED_SECOND}}


@dataclass
class Options:
    look: str = "gold_page"
    color: str | None = None             # None = the look's default
    finish: str | None = None
    words: int = 3
    white_finish: str = "shadow"
    placement: str | None = None
    hook_title: str | None = None
    style: str | None = None             # v1 HQ caption style: accepted for old drafts, ignored (styles are on hold)
    pay_font: str | None = None          # PAY_FONTS id: replaces the look's big-word family + weight
    small_font: str | None = None        # SMALL_FONTS id: replaces the look's running-caption family
    small_weight: int | None = None      # one of that font's weights
    custom_color: dict | None = None     # the client's own big-word colour (check_custom_color)
    small_color: dict | None = None      # {"solid": "#RRGGBB"} running-caption colour; None = white
    brand_colors: list | None = None     # 1-3 "#RRGGBB": the Every Word placement gives its big words these in turn
    offsets: dict = field(default_factory=dict)   # {"pay"|"small": {dx, dy, s}} the client's drag / resize
    animations: list = field(default_factory=list)   # up to 10 text animation ids, this video's turn first (caption_fx)

    def paint_now(self) -> dict:
        return paint(self.color, self.finish, self.custom_color)

    def pay_role(self) -> dict:
        """The look's big-word role with the client's font on top (case and tracking stay the look's)."""
        r = dict(LOOKS[self.look]["pay"])
        if self.pay_font:
            fam, w, it = PAY_FONTS[self.pay_font]
            r.update(f=fam, w=w)
            r.pop("i", None)
            if it:
                r["i"] = True
        return r

    def small_role(self) -> dict:
        r = dict(LOOKS[self.look]["small"])
        if self.small_font:
            fam, ws = SMALL_FONTS[self.small_font]
            w = self.small_weight if self.small_weight in ws else (700 if 700 in ws else ws[-1])
            r.update(f=fam, w=w)
        elif self.small_weight:
            r["w"] = self.small_weight
        return r

    def small_hex(self) -> str:
        return (self.small_color or {}).get("solid", "#FFFFFF")

    @classmethod
    def from_dict(cls, d: dict | None) -> "Options":
        d = dict(d or {})
        o = cls(**{k: d[k] for k in cls.__dataclass_fields__ if k in d and d[k] is not None})
        if o.look not in LOOKS:
            raise KeyError(f"unknown caption look '{o.look}' (have: {', '.join(LOOKS)})")
        lk = LOOKS[o.look]
        o.color = o.color or lk["color"]
        o.finish = o.finish or lk["finish"]
        o.placement = o.placement or lk["placement"]
        color(o.color)                                            # validates
        if o.finish not in FINISHES:
            raise KeyError(f"unknown finish '{o.finish}'")
        if o.white_finish not in WHITE_FINISHES:
            raise KeyError(f"unknown white finish '{o.white_finish}'")
        o.placement = PLACEMENT_ALIASES.get(o.placement, o.placement)
        if o.placement not in ALL_PLACEMENTS:
            raise KeyError(f"unknown placement '{o.placement}' (have: {', '.join(ALL_PLACEMENTS)})")
        o.words = 1 if int(o.words) <= 1 else 3 if int(o.words) <= 3 else 5
        if o.hook_title:
            o.hook_title = " ".join(str(o.hook_title).split())[:60]
        if o.pay_font is not None and o.pay_font not in PAY_FONTS:
            raise KeyError(f"unknown big-word font '{o.pay_font}' (have: {', '.join(PAY_FONTS)})")
        if o.small_font is not None and o.small_font not in SMALL_FONTS:
            raise KeyError(f"unknown running-caption font '{o.small_font}' (have: {', '.join(SMALL_FONTS)})")
        if o.small_weight is not None:
            o.small_weight = int(o.small_weight)
            fam = SMALL_FONTS[o.small_font] if o.small_font else None
            ok = fam[1] if fam else sorted({LOOKS[o.look]["small"]["w"]} | {
                w for f, ws in SMALL_FONTS.values() if f == LOOKS[o.look]["small"]["f"] for w in ws})
            if o.small_weight not in ok:
                raise KeyError(f"running-caption weight {o.small_weight} not available (have: {ok})")
        o.custom_color = check_custom_color(o.custom_color)
        if o.brand_colors is not None:
            if not isinstance(o.brand_colors, list) or len(o.brand_colors) > 3:
                raise ValueError("brand_colors must be a list of up to 3 #RRGGBB colours")
            o.brand_colors = [_hex(c, "brand_colors") for c in o.brand_colors] or None
        if o.small_color is not None:
            if not isinstance(o.small_color, dict) or set(o.small_color) != {"solid"}:
                raise ValueError("small_color must be {\"solid\": \"#RRGGBB\"}")
            o.small_color = {"solid": _hex(o.small_color["solid"], "small_color.solid")}
            if o.small_color["solid"] == "#FFFFFF":
                o.small_color = None
        o.offsets = check_offsets(o.offsets)
        o.animations = caption_fx.check_animations(o.animations)
        return o


def check_offsets(v) -> dict:
    """{"pay"|"small": {"dx", "dy", "s"?}}: dx/dy fractions of the frame (-0.5..0.5), s a size multiplier
    (0.5..1.6, default 1). Groups that did not move are dropped."""
    if not v:
        return {}
    if not isinstance(v, dict) or not set(v) <= {"pay", "small"}:
        raise ValueError("offsets must be {pay?, small?}")
    out = {}
    for k, g in v.items():
        if g is None:
            continue
        if not isinstance(g, dict) or not set(g) <= {"dx", "dy", "s"}:
            raise ValueError(f"offsets.{k} must be {{dx, dy, s?}}")
        dx, dy, sc = float(g.get("dx", 0)), float(g.get("dy", 0)), float(g.get("s", 1))
        if not (-0.5 <= dx <= 0.5 and -0.5 <= dy <= 0.5):
            raise ValueError(f"offsets.{k}: dx/dy must be within -0.5..0.5")
        if not 0.5 <= sc <= 1.6:
            raise ValueError(f"offsets.{k}.s must be within 0.5..1.6")
        if dx or dy or sc != 1:
            out[k] = {"dx": dx, "dy": dy, "s": sc}
    return out


def catalog_section() -> dict:
    """The `caption_system` block of catalog/options.json. v2 choices appear only once listed in RENDER_CHECKED."""
    from ..captions.ass import SAFE_ZONES
    ok = RENDER_CHECKED
    top, bottom, left, right = SAFE_ZONES["reels"]
    sec = {
        "version": 2,
        "looks": [{"id": k, "label": v["label"], "blurb": v["blurb"], "pay": v["pay"], "small": v["small"],
                   "default_color": v["color"], "default_finish": v["finish"], "default_placement": v["placement"],
                   **({"source": v["source"]} if "source" in v else {})}   # no source = studio (HQ reads it so)
                  for k, v in LOOKS.items() if "source" not in v or "looks_v2" in ok],
        "default_look": "gold_page",
        "colors": [color(c[0]) for c in COLORS],
        "color_families": [{"id": k, "label": v} for k, v in FAMILIES.items()],
        "finishes": [{"id": k, "label": v[0], "blurb": v[1]} for k, v in FINISHES.items()],
        "white_finishes": [{"id": k, "label": v[0], "blurb": v[1]} for k, v in WHITE_FINISHES.items()
                           if k != "flat" or "white_flat" in ok],
        "words": [{"id": k, "label": v[0], "blurb": v[1]} for k, v in WORDS.items()],
        "words_default": 3,
        "placements": [{"id": k, "label": v["label"], "blurb": v["blurb"], "mask": v["mask"],
                        "preview": v["preview"], "shift": v.get("shift", 0.0)} for k, v in PLACEMENTS.items()] + [
            {"id": k, "label": v["label"], "blurb": v["blurb"], "mask": v["mask"], "preview": v["preview"],
             "shift": v.get("shift", 0.0), "group": v["group"], **({"frame": v["frame"]} if "frame" in v else {}),
             **({"dim": v["dim"]} if "dim" in v else {})}
            for k, v in PLACEMENTS_V2.items() if f"placement:{k}" in ok],
        "safe_zone": {"top": round(top, 4), "bottom": round(bottom, 4), "left": round(left, 4),
                      "right": round(right, 4)},
        "glow_blur": 14, "shadow": kit.SHADOW,
    }
    if "fonts" in ok:
        sec["fonts"] = {
            "pay": [{"id": k, "family": f, "weight": w, **({"italic": True} if it else {})}
                    for k, (f, w, it) in PAY_FONTS.items()],
            "small": [{"id": k, "family": f, "weights": ws} for k, (f, ws) in SMALL_FONTS.items()]}
    for flag in ("custom_colors", "small_colors", "offsets"):
        if flag in ok:
            sec[flag] = True
    if "placement:every_word" in ok:
        sec["brand_colors"] = True                       # caption_options.brand_colors: 1-3 colours used in turn
    if "animations" in ok:                               # caption_options.animations: ids, a few per video in turn
        sec["animations"] = {"max": caption_fx.MAX_PICKS, "per_video": caption_fx.PER_VIDEO,
                             "ids": list(caption_fx.OFFERED)}
    return sec


# ---------- drawing ----------
def _case(text: str, case: str) -> str:
    return text.upper() if case == "upper" else text.lower() if case == "lower" else \
        text[:1].upper() + text[1:].lower() if case == "title" else text


def _white(opts: Options) -> dict:
    """The running captions' paint: the client's caption colour (white by default) + the running-caption finish."""
    c = opts.small_hex()
    if opts.white_finish == "glow":
        return {"color": c, "glow": {"color": c + "59", "blur": 12}, "shadow": False}
    if opts.white_finish == "flat":
        return {"color": c, "glow": None, "shadow": False}
    return {"color": c, "glow": None, "shadow": True}


def _paint(opts: Options) -> dict:
    return paint(opts.color, opts.finish, opts.custom_color)


def _tag(e: dict, role: str) -> dict:
    """Mark an element as part of the big words ("pay") or the running captions ("small") for the offsets pass."""
    e["_cap"] = role
    return e


def split_lines(lines: list[list[int]], n: int) -> list[list[int]]:
    """Cap every line at n words (the client's 'words on screen' choice)."""
    out = []
    for ln in lines:
        for k in range(0, len(ln), n):
            out.append(ln[k:k + n])
    return out


def _line(ctx: Ctx, idx: list[int], end: float, opts: Options, *, y: float, size: float, x: float = 0.5,
          align: str = "center", accents: set[int] | None = None, tap_db=None, why="caption",
          role: str = "small", latest: float | None = None) -> list[dict]:
    """White words of one line, each appearing on its own onset; `accents` = word indices drawn in the big-word
    colour (centred / lower-third placements keep the key words coloured inside the line). No word appears after
    `latest` (timeline time)."""
    sm = opts.small_role()
    texts = [_case(ctx.words[i]["text"], sm["case"]) for i in idx]
    sp = kit.text_w(" ", size, sm["f"], sm["w"])
    ws = [kit.text_w(t, size, sm["f"], sm["w"]) for t in texts]
    total = sum(ws) + sp * (len(ws) - 1)
    lim = 0.84 if align == "center" else 0.40
    scale = min(1.0, lim / total) if total > 0 else 1.0
    size, ws, sp = size * scale, [w * scale for w in ws], sp * scale
    total = sum(ws) + sp * (len(ws) - 1)
    cx = x - total / 2 if align == "center" else x if align == "left" else x - total
    wf = _white(opts)
    out = []

    def on(i):
        t0 = ctx.T(i) - 0.02
        return max(0.0, t0 if latest is None else min(t0, latest))

    for i, t, wd in zip(idx, texts, ws):
        if accents and i in accents:
            pt = _paint(opts)
            e = kit.word(ctx, t, on(i), end, cx + wd / 2, y, size, font=sm["f"], weight=sm["w"],
                         grad=pt["grad"], color=pt["color"] or kit.WHITE, glow=pt["glow"], shadow=pt["shadow"],
                         tracking=sm["tr"], exit=kit.mv("blur", 0.1, "in_cubic", blur=12),
                         why=f"{why}: key word '{t}' in the caption colour")
            e["_fx"] = "key"
        else:
            e = kit.word(ctx, t, on(i), end, cx + wd / 2, y, size, font=sm["f"], weight=sm["w"],
                         color=wf["color"], glow=wf["glow"], shadow=wf["shadow"], tracking=sm["tr"],
                         exit=kit.mv("blur", 0.1, "in_cubic", blur=12), why=f"{why}: '{t}' on its onset")
        out.append(_tag(e, role))
        cx += wd + sp
    if tap_db is not None:
        ctx.taps.extend((ctx.T(i), tap_db) for i in idx)
    return out


def _pay(ctx: Ctx, text: str, i: int, end: float, opts: Options, *, behind: bool, x: float, y: float, size: float,
         accent: bool = True, hold=False, impact_db=None, why="", bright: bool = False) -> dict:
    pl = opts.pay_role()
    text = _case(text, pl["case"])
    if accent:
        pt = _paint(opts)
    else:                                     # non-payoff heroes: white with a faint white glow (Gold Page rule)
        pt = {"grad": None, "color": kit.WHITE, "glow": {"color": "#FFFFFF33", "blur": 14}, "shadow": False}
    wd = kit.text_w(text, size, pl["f"], pl["w"])
    ent, ext = kit.inside_moves(kit.next_move(ctx), x, wd, ctx.height / ctx.width)
    start = ctx.T(i) - 0.06
    e = kit.word(ctx, text, start, end, x, y, size, font=pl["f"], weight=pl["w"], grad=pt["grad"],
                 color=pt["color"] or kit.WHITE, glow=pt["glow"], shadow=pt["shadow"], tracking=pl["tr"],
                 layer="behind_subject" if behind else "foreground", z=4 if behind else 5, enter=ent,
                 exit=kit.NONE if hold else ext,
                 why=why or f"big word: {text} {'behind the head (SAM 2 matte)' if behind else 'in front'}")
    if pl.get("i"):
        e["props"]["spans"][0]["italic"] = True
    if bright:                                # the chosen colour stays; the dark edge keeps it readable
        e["props"]["spans"][0]["shadow"] = BRIGHT_SHADOW
    if accent and impact_db is not None:
        e["sfx"] = [kit.hero_cue(ctx, impact_db)]
    e["_fx"] = "big"
    return _tag(e, "pay")


def _fit(text: str, width: float, opts: Options, role="pay") -> float:
    r = opts.pay_role() if role == "pay" else opts.small_role()
    return kit.fit(_case(text, r["case"]), width, r["f"], r["w"])


def _head_band(ctx: Ctx, start: float, end: float, text: str, width: float, opts: Options) -> tuple[float, float, float]:
    """(x, y, size) of a big word behind the head: centred on the head, its middle on the head top (owner-approved
    Gold Page geometry; only the bottom ~25 % hides behind the head)."""
    hs = [ctx.head(start + (min(end, ctx.end) - start) * k / 5) for k in range(6)]
    h = ctx.head_mean(start, min(end, ctx.end))
    hpx = ctx.height / ctx.width
    width = min(round(width * 1.15, 3), 0.92)
    size = _fit(text, width, opts)
    cap = size * 0.7 / hpx
    # owner rule (Gold Page Simple, 2026-12-07): only the bottom ~25 % of the letters goes behind the head, measured
    # from the highest the head gets while the word is up
    top = min(x.top for x in hs)
    y = max(top - cap * 0.25, max(0.10, kit.SAFE_TOP * 0.9) + cap / 2)
    x = min(max(h.x, 0.04 + width / 2), 0.96 - width / 2)
    return x, y, size


OVER_GAP = 0.014                    # clear space between a big word and the setup words over it (fraction of the height)


def _with_setup(ctx: Ctx, y: float, size: float, opts: Options, ssize: float, sy: float) -> tuple[float, float, float] | None:
    """(y, size, setup y) of a big word behind the head with its setup words over it, measured with the drawn letters.
    A tall word (a short number) gets smaller from the top until the setup words fit between it and the safe top; its
    foot stays where it is. None when it would lose more than 30 %: the setup words then run as a normal line before
    it. (2026-12-20: "I sold" was drawn across the top of a big "10".)"""
    k = ctx.width / ctx.height
    pr, sm = opts.pay_role(), opts.small_role()
    (pc, ps), (sc, ss) = kit.cap_metrics(pr["f"], pr["w"]), kit.cap_metrics(sm["f"], sm["w"])
    half, shift = ssize * sc * k / 2, ss * ssize * k
    cap = size * pc * k
    foot = y + ps * size * k + cap / 2
    room = foot - (kit.SAFE_TOP + 0.005 + 2 * half + OVER_GAP)
    if cap > room:
        if room < 0.7 * cap:
            return None
        size, cap = size * room / cap, room
        y = foot - cap / 2 - ps * size * k
    return y, size, max(min(sy, foot - cap - OVER_GAP - half - shift), kit.SAFE_TOP + 0.005 + half - shift)


def _chest_y(ctx: Ctx, idx: list[int]) -> float:
    from .captions import chest_y
    return chest_y(ctx, idx)


def _hide_burn_in(ctx: Ctx) -> None:
    if ctx.tl.captions.items:
        ctx.S("hide_captions", "captions are drawn as graphics by the custom caption preset (kept in SRT/VTT)",
              start=0.0, end=ctx.end)


def custom(ctx: Ctx, beats: Beats, intensity: str) -> None:
    opts = Options.from_dict(getattr(ctx, "caption_options", None))
    if opts.placement == "every_word":                # its own font, motion, layers and sounds
        from .everyword import layout
        _hide_burn_in(ctx)
        layout(ctx, beats, opts)
        return
    n0 = len(ctx.steps)
    _layout(ctx, beats, intensity, opts)
    caption_fx.apply(ctx, [st["args"]["element"] for st in ctx.steps[n0:] if st["op"] == "add_graphic"], opts, luminance)
    running = [e for e in (st["args"].get("element") or {} for st in ctx.steps[n0:] if st["op"] == "add_graphic")
               if e.get("_cap") == "small" or (e.get("_cap") == "pay" and           # + the small words above a big one
                                               (e["props"].get("spans") or [{}])[0].get("size", 1) <= 0.1)]
    apply_offsets(ctx, ctx.steps[n0:], opts.offsets)
    _edge_small(ctx, running)                                        # where the words end up after the client's drag
    if opts.small_color and luminance(opts.small_hex()) < 0.2:
        ctx.notes.append(f"Running captions in {opts.small_hex()} may be hard to read on dark footage.")


def _layout(ctx: Ctx, beats: Beats, intensity: str, opts: Options) -> None:
    cfg = INTENSITY[intensity]
    _hide_burn_in(ctx)
    tap = cfg["tap_db"]
    pl = opts.placement
    heroes = {h.word: h for h in beats.heroes}
    from .beats import auto_lines
    lines = auto_lines(ctx, set(heroes), opts.words)     # the client's words-on-screen choice wins
    small_size = {1: 0.10, 3: 0.08, 5: 0.066}[opts.words]
    if pl in PLACEMENTS_V2 or pl in PLACEMENTS_NEED_SECOND:
        _layout_v2(ctx, beats, opts, pl, lines, small_size, tap, cfg)
        return

    if pl in ("centered", "lower_third", "hook_title"):
        # no big words: hero words go back into the line flow (kept in colour unless it's the hook title layout)
        merged = sorted({i for ln in lines for i in ln} | set(heroes))
        flow = split_lines(_regroup(ctx, merged, opts.words), opts.words)
        if pl == "hook_title":
            _hook_title(ctx, beats, opts)
        for ln in flow:
            if pl == "lower_third":
                y, size = round(kit.SAFE_BOTTOM - 0.06, 4), min(small_size, 0.062)
            elif pl == "centered":
                h = ctx.head_mean(ctx.T(ln[0]), ctx.E(ln[-1]), n=3)
                y, size = round(min(max(h.face_y + h.face_r * ctx.width / ctx.height + 0.08, 0.52), 0.66), 4), small_size
            else:
                y, size = _chest_y(ctx, ln), small_size
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=y, size=size,
                  accents=None if pl == "hook_title" else set(heroes), tap_db=tap)
        return

    if pl == "all_behind":
        _all_behind(ctx, beats, opts, cfg)
        return

    used: set[int] = set()
    for h in beats.heroes:
        start = ctx.T(h.word) - 0.06
        if pl == "above_head":
            pt_w = min(h.width, 0.84)
            text = _case(h.text, opts.pay_role()["case"])
            e = kit.hero_front(ctx, text, h.word, h.until, width=pt_w, accent=None)
            _restyle(e, opts, h.accent, text)
            e["_fx"] = "big"
            _tag(e, "pay")
            continue
        x, y, size = _head_band(ctx, start, h.until, h.text, h.width, opts)
        hpx = ctx.height / ctx.width
        setup = _setup_words(ctx, beats, h, 1 if pl == "overlap" else 3) if pl in ("stacked", "overlap") else []
        if setup and pl == "stacked":
            sm = opts.small_role()
            ssize = min(0.088, 0.84 / max(kit.text_w(" ".join(ctx.words[i]["text"] for i in setup), 1.0, sm["f"],
                                                     sm["w"]), 1e-6))
            fit = _with_setup(ctx, y, size, opts, ssize, y - size * 0.7 / hpx / 2 - 0.02 - ssize * 0.7 / hpx / 2)
            if fit:
                y, size, sy = fit
            else:
                setup = []
        _pay(ctx, h.text, h.word, h.until, opts, behind=True, x=x, y=y, size=size, accent=h.accent, hold=h.hold,
             impact_db=cfg["impact_db"])
        cap = size * 0.7 / hpx
        if pl in ("stacked", "overlap"):
            if setup:
                used.update(setup)
                stext = " ".join(ctx.words[i]["text"] for i in setup)
                st0 = ctx.T(setup[0]) - 0.02
                if pl == "overlap":
                    ssize = min(size * 0.5, _fit(stext, 0.9, opts, "pay"))
                    sy = y - cap / 2 - ssize * 0.7 / hpx * 0.5 + ssize * 0.7 / hpx * 0.35
                    pr = opts.pay_role()
                    e = kit.word(ctx, _case(stext, pr["case"]), st0, h.until, x, sy, ssize,
                                 font=pr["f"], weight=pr["w"],
                                 layer="behind_subject", z=5, tracking=pr["tr"],
                                 why=f"setup word over '{h.text}' (overlapping its top, behind the head)")
                    _tag(e, "pay")
                else:
                    _line(ctx, setup, h.until, opts, y=sy, size=ssize, x=x, tap_db=None,
                          why=f"setup over '{h.text}'", role="pay")
    for ln in lines:
        ln = [i for i in ln if i not in used]
        if ln:
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=_chest_y(ctx, ln), size=small_size, tap_db=tap)


def _el_box(e: dict, aspect: float) -> tuple[float, float]:
    """(half width, half height) of a text element as fractions of the frame (aspect = width / height)."""
    sp = e["props"]["spans"][0]
    w = kit.text_w(sp["text"], sp["size"], sp.get("font", kit.MICRO_F), sp.get("weight", 700))
    return w / 2, sp["size"] * 0.7 * aspect / 2


def apply_offsets(ctx: Ctx, steps: list[dict], offsets: dict) -> None:
    """The client's drag / resize from HQ, applied after layout. Elements tagged "pay" (big words, their setup words
    and the hook title) or "small" (running captions) move together; elements on screen together (same role, same
    end) form one group that is scaled by `s` around its own centre, then shifted by dx/dy (fractions of the frame).
    Words stay inside the frame; a word in the Reels safe-zone margins is kept and noted. The tags are always
    removed, so no offsets = the layout exactly as before."""
    from ..captions.ass import SAFE_ZONES
    els = [st["args"]["element"] for st in steps if st["op"] == "add_graphic" and "_cap" in st["args"]["element"]]
    groups: dict[tuple, list[dict]] = {}
    for e in els:
        groups.setdefault((e.pop("_cap"), e["end"]), []).append(e)
    if not offsets:
        return
    aspect = ctx.width / ctx.height
    top, bottom, left, right = SAFE_ZONES["reels"]
    noted = set()
    for (role, _), g in groups.items():
        o = offsets.get(role)
        if not o:
            continue
        sc, dx, dy = o.get("s", 1.0), o.get("dx", 0.0), o.get("dy", 0.0)
        boxes = [_el_box(e, aspect) for e in g]
        x0, x1 = min(e["x"] - b[0] for e, b in zip(g, boxes)), max(e["x"] + b[0] for e, b in zip(g, boxes))
        y0, y1 = min(e["y"] - b[1] for e, b in zip(g, boxes)), max(e["y"] + b[1] for e, b in zip(g, boxes))
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        # never clip a word (owner rule): a group grows at most to 96 % of the frame width / height
        fit = min(0.94 / max(x1 - x0, 1e-6), 0.96 / max(y1 - y0, 1e-6))
        if sc > fit:
            sc = max(min(sc, fit), min(1.0, fit))
            if (role, "fit") not in noted:
                noted.add((role, "fit"))
                ctx.notes.append(f"{'Big words' if role == 'pay' else 'Running captions'}: a long word was kept at "
                                 f"the frame width instead of the full {o.get('s', 1.0):.0%} size.")
        # move the group as a whole back inside the frame (2 % side margin) so its words keep their spacing
        nx0, nx1 = cx + (x0 - cx) * sc + dx, cx + (x1 - cx) * sc + dx
        ny0, ny1 = cy + (y0 - cy) * sc + dy, cy + (y1 - cy) * sc + dy
        dx += max(0.0, 0.03 - nx0) - max(0.0, nx1 - 0.97)
        dy += max(0.0, 0.01 - ny0) - max(0.0, ny1 - 0.99)
        for e, (hw, hh) in zip(g, boxes):
            sp = e["props"]["spans"][0]
            if sc != 1:
                sp["size"] = round(sp["size"] * sc, 4)
                hw, hh = hw * sc, hh * sc
            x = cx + (e["x"] - cx) * sc + dx
            y = cy + (e["y"] - cy) * sc + dy
            x = min(max(x, min(hw, 0.5)), max(1 - hw, 0.5))
            y = min(max(y, min(hh, 0.5)), max(1 - hh, 0.5))
            e["x"], e["y"] = round(x, 4), round(y, 4)
            if (x - hw < left - 1e-3 or x + hw > 1 - right + 1e-3 or y - hh < top - 1e-3
                    or y + hh > 1 - bottom + 1e-3) and role not in noted:
                noted.add(role)
                ctx.notes.append(f"{'Big words' if role == 'pay' else 'Running captions'} sit under the Reels "
                                 "top bar or buttons (moved by the client).")


def _restyle(e: dict, opts: Options, accent: bool, text: str) -> None:
    """Apply the look's font + colour to an element kit.hero_front drew (it keeps kit's safe placement); the size
    is rescaled so the word keeps the width kit gave it."""
    pl = opts.pay_role()
    sp = e["props"]["spans"][0]
    old_w = kit.text_w(text, sp["size"], kit.HERO_F, 900)
    new_w = kit.text_w(text, sp["size"], pl["f"], pl["w"])
    if new_w > 0:
        sp["size"] = round(sp["size"] * min(old_w / new_w, 1.25), 4)
    sp.update(font=pl["f"], weight=pl["w"], tracking=pl["tr"])
    if pl.get("i"):
        sp["italic"] = True
    for k in ("gradient", "color", "glow", "shadow"):
        sp.pop(k, None)
    pt = _paint(opts) if accent else {"grad": None, "color": kit.WHITE,
                                                        "glow": {"color": "#FFFFFF33", "blur": 12}, "shadow": False}
    if pt["grad"]:
        sp["gradient"] = pt["grad"]
    else:
        sp["color"] = pt["color"]
    if pt["glow"]:
        sp["glow"] = pt["glow"]
    if pt["shadow"]:
        sp["shadow"] = kit.SHADOW


def _regroup(ctx: Ctx, idx: list[int], n: int) -> list[list[int]]:
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    out, cur = [], []
    for i in idx:
        if cur and i != cur[-1] + 1:
            out.append(cur)
            cur = []
        cur.append(i)
        if i in ends or len(cur) >= n:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def _setup_words(ctx: Ctx, beats: Beats, h, n: int) -> list[int]:
    """Up to n spoken words right before a hero, in the same phrase, not already a hero."""
    from .beats import phrase_ends
    ends = phrase_ends(ctx)
    heroes = {x.word for x in beats.heroes}
    out = []
    j = h.word - 1
    while j >= 0 and len(out) < n and j not in heroes and j not in ends and ctx.T(h.word) - ctx.T(j) < 1.6:
        if clean(ctx.words[j]["text"]):
            out.insert(0, j)
        j -= 1
    return out


def _all_behind(ctx: Ctx, beats: Beats, opts: Options, cfg: dict) -> None:
    heroes = {h.word: h for h in beats.heroes}
    W = ctx.words
    for i in range(len(W)):
        text = clean(W[i]["text"])
        if not text:
            continue
        end = round(min(ctx.T(i + 1) - 0.02 if i + 1 < len(W) else ctx.end, ctx.T(i) + 1.4), 3)
        h = heroes.get(i)
        width = min(0.9, 0.3 + 0.07 * len(text))
        x, y, size = _head_band(ctx, ctx.T(i) - 0.06, end, text, width, opts)
        _pay(ctx, text, i, end, opts, behind=True, x=x, y=y, size=size, accent=bool(h and h.accent),
             impact_db=cfg["impact_db"] if h else None, why=f"every word behind the head: '{text}'")


def _hook_title(ctx: Ctx, beats: Beats, opts: Options) -> None:
    title = opts.hook_title
    if not title:                                   # default: the opening phrase, up to 5 words
        from .beats import phrase_ends
        ends = phrase_ends(ctx)
        ws = []
        for i, w in enumerate(ctx.words[:8]):
            ws.append(clean(w["text"]))
            if i in ends or len(ws) >= 5:
                break
        title = " ".join(t for t in ws if t)
        ctx.notes.append(f"Hook title: none given, used the opening words '{title}'.")
    parts = title.split()
    head, last = " ".join(parts[:-1]), parts[-1] if parts else ""
    sm, pl = opts.small_role(), opts.pay_role()
    y0 = kit.SAFE_TOP + 0.04
    if head:
        s1 = min(0.084, 0.8 / max(kit.text_w(head, 1.0, sm["f"], sm["w"]), 1e-6))
        wf = _white(opts)
        _tag(kit.word(ctx, head, 0.0, ctx.end, 0.5, y0, s1, font=sm["f"], weight=sm["w"], color=wf["color"],
                      glow=wf["glow"], shadow=wf["shadow"], tracking=sm["tr"], why="hook title held for the whole reel"),
             "pay")
        y0 += s1 * 0.7 * ctx.width / ctx.height + 0.03
    s2 = min(0.15, _fit(last, 0.5, opts))
    pt = _paint(opts)
    e = kit.word(ctx, _case(last, pl["case"]), 0.0, ctx.end, 0.5, y0 + s2 * 0.35 * ctx.width / ctx.height, s2,
                 font=pl["f"], weight=pl["w"], grad=pt["grad"], color=pt["color"] or kit.WHITE, glow=pt["glow"],
                 shadow=pt["shadow"], tracking=pl["tr"], why="hook title payoff word")
    if pl.get("i"):
        e["props"]["spans"][0]["italic"] = True
    _tag(e, "pay")


def _box(ctx: Ctx, x, y, w, h, start, end, why, *, fill, radius=0, z=1, opacity=1.0, enter=None) -> dict:
    return kit.element(ctx, "shape", start, end, why, layer="foreground", z=z, x=round(x, 4), y=round(y, 4),
                       width=round(w, 4), height=round(h, 4), props={"kind": "rounded" if radius else "rect",
                                                                    "radius": radius},
                       style={"fill": fill}, opacity=opacity, enter=enter or kit.NONE, exit=kit.NONE)


def _cap_h(ctx: Ctx, size: float) -> float:
    """Cap height of a word of `size` (fraction of the frame width) as a fraction of the frame height."""
    return size * 0.7 * ctx.width / ctx.height


def _chest_lines(ctx, beats, lines, opts, small_size, tap, used=(), y_min=0.0) -> None:
    for ln in lines:
        ln = [i for i in ln if i not in used]
        if ln:
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=max(_chest_y(ctx, ln), y_min), size=small_size,
                  tap_db=tap)


# A chest word counts as big when its capitals are this tall or the word is this wide (fractions of the frame width).
# Below that it reads as a caption, not as the big word the client asked for (owner, 2026-12-19).
CHEST_BIG_CAP, CHEST_BIG_WIDTH = 0.115, 0.62
CHEST_SETUP, CHEST_LINE, CHEST_GAP = 0.055, 0.062, 0.014
HEAD_SETUP = 0.06


def _chest_fit(ctx: Ctx, h, opts: Options, top: float, *, setup: bool, below: bool) -> dict | None:
    """Where a big chest word goes between `top` (under the chin or beard) and the Reels buttons, with room for its
    setup words above and the running line below. None when it would not be big. Measured with the real letter
    heights of the chosen fonts."""
    k = ctx.width / ctx.height
    pr, sm = opts.pay_role(), opts.small_role()
    (pc, ps), (sc, ss) = kit.cap_metrics(pr["f"], pr["w"]), kit.cap_metrics(sm["f"], sm["w"])
    up = (CHEST_SETUP * sc * k + CHEST_GAP) if setup else 0.0
    down = (CHEST_LINE * sc * k + CHEST_GAP) if below else 0.0
    tail = 0.16 if below and re.search("[,;]", h.text) else 0.0      # the comma of "1,250" hangs under the letters
    room = kit.SAFE_BOTTOM - 0.01 - top - up - down
    if room <= 0:
        return None
    size = min(_fit(h.text, min(max(h.width, 0.6) * 1.15, 0.82), opts), 0.21 / pc, room / ((pc + tail) * k))
    if size * pc < CHEST_BIG_CAP and kit.text_w(_case(h.text, pr["case"]), size, pr["f"], pr["w"]) < CHEST_BIG_WIDTH:
        return None
    cap = size * pc * k
    hang = size * tail * k
    y = top + up + (room - cap - hang) / 2                                                  # top edge of the letters
    return {"size": size, "cap": cap, "mid": y + cap / 2, "y": y + cap / 2 - ps * size * k,
            "setup_y": y - CHEST_GAP - CHEST_SETUP * sc * k / 2 - ss * CHEST_SETUP * k,
            "line_y": y + cap + hang + CHEST_GAP + CHEST_LINE * sc * k / 2 - ss * CHEST_LINE * k}


def _sandwich(ctx: Ctx, beats: Beats, opts: Options, lines, small_size: float, tap, cfg) -> None:
    """Even heroes behind the head with their setup words above, odd heroes in front of the chest. A chest word is
    always big: when the room is tight its setup words run as a normal line before it, and with no room at all the
    word goes behind the head instead. `beats.extra["chest_top"]` = where the beard or collar ends (fraction of the
    height) when the tracked chin is too high."""
    used: set[int] = set()
    flow = sorted(i for ln in lines for i in ln)
    plan = []
    for k, h in enumerate(beats.heroes):
        start = ctx.T(h.word) - 0.06
        setup = _setup_words(ctx, beats, h, 2)
        until, fit = min(h.until, ctx.end), None
        if k % 2:
            nxt = next((ctx.T(i) for i in flow if i > h.word), None)
            leave = round(nxt - 0.02, 3) if nxt is not None and nxt < until else None    # the speech goes on
            hs = [ctx.head(start + (until - start) * j / 5) for j in range(6)]
            top = beats.extra.get("chest_top")
            chin = max(x.face_y + x.face_r * ctx.width / ctx.height for x in hs)
            tops = [float(top)] if top else [chin + 0.055, chin + 0.035]
            # the running line either waits for the word to leave (0.75 s is enough to read it, 0.45 s when there is
            # no room for both) or runs below it
            hold = leave - start if leave else 9.0
            ways = [True, False] if leave and hold < 0.75 else [False]
            ways = [w for w in ways if w or hold >= 0.45]
            for s, b, tp in ((s, b, tp) for tp in tops for b in ways for s in ((True, False) if setup else (False,))):
                fit = _chest_fit(ctx, h, opts, tp, setup=s, below=b)
                if fit:
                    setup = setup if s else []
                    until = leave if leave and not b else until
                    break
            if fit is None:
                ctx.notes.append(f"'{h.text}' went behind the head: there is no room for a big word on the chest.")
        if fit is None and setup:                          # behind the head: do the setup words fit over it?
            _, y, size = _head_band(ctx, start, until, h.text, h.width, opts)
            if _with_setup(ctx, y, size, opts, HEAD_SETUP, y) is None:
                setup = []
        plan.append({"h": h, "start": start, "until": until, "fit": fit, "setup": setup})
        used.update(setup)
    for a, p in enumerate(plan):                            # two words on the same side never overlap in time
        for q in plan[a + 1:]:
            if bool(q["fit"]) == bool(p["fit"]):
                first = min([q["start"]] + [ctx.T(i) - 0.02 for i in q["setup"]])
                p["until"] = max(min(p["until"], first - 0.02), p["start"] + 0.2)
                break
    pr = opts.pay_role()                                    # one look for all chest words: if one needs the dark edge,
    bright = any(_on_bright(ctx, (p["start"] + p["until"]) / 2, 0.5, p["fit"]["mid"],       # they all get it
                            kit.text_w(_case(p["h"].text, pr["case"]), p["fit"]["size"], pr["f"], pr["w"]),
                            p["fit"]["cap"]) for p in plan if p["fit"])
    chest = []
    for p in plan:
        h, fit, setup, until = p["h"], p["fit"], p["setup"], p["until"]
        if fit is None:
            x, y, size = _head_band(ctx, p["start"], until, h.text, h.width, opts)
            sy, ssize, sx = 0.0, HEAD_SETUP, x
            if setup:
                over = _with_setup(ctx, y, size, opts, ssize, y - _cap_h(ctx, size) / 2 - 0.035)
                if over:                                   # planned with the same numbers, so this holds
                    y, size, sy = over
                else:
                    setup = []
            _pay(ctx, h.text, h.word, until, opts, behind=True, x=x, y=y, size=size, accent=h.accent,
                 hold=h.hold, impact_db=cfg["impact_db"], why=f"sandwich: {h.text} behind the head")
        else:
            _pay(ctx, h.text, h.word, until, opts, behind=False, x=0.5, y=fit["y"], size=fit["size"],
                 accent=h.accent, hold=h.hold, impact_db=cfg["impact_db"], bright=bright,
                 why=f"sandwich: {h.text} in front of the chest")
            sy, ssize, sx = fit["setup_y"], CHEST_SETUP, 0.5
            chest.append((p["start"], until, fit["line_y"]))
        if setup:
            _line(ctx, setup, until, opts, y=sy, size=ssize, x=sx, tap_db=None, why=f"setup over '{h.text}'",
                  role="pay")
    flow_lines = []
    for ln in lines:
        ln = [i for i in ln if i not in used]
        if not ln:
            continue
        a, b = ctx.T(ln[0]) - 0.02, line_end(ctx, ln, beats)
        nxt = next((s for s, _, _ in chest if s > a), None)
        latest = None
        if nxt is not None and nxt < b + 0.14:              # a running line leaves when the next chest word comes; a
            b, latest = nxt, nxt - 0.14                     # word said right before it shows up a touch early instead
            a = min(a, latest)                              # of staying on top of it
        if flow_lines and flow_lines[-1][2] > a:
            flow_lines[-1][2] = a
        flow_lines.append([ln, a, b, latest])
    for ln, a, b, latest in flow_lines:
        busy = next((ly for s, e, ly in chest if a < e - 0.05 and b > s + 0.05), None)
        if busy is None:
            _line(ctx, ln, b, opts, y=_chest_y(ctx, ln), size=small_size, tap_db=tap, latest=latest)
        else:
            _line(ctx, ln, b, opts, y=busy, size=min(small_size, CHEST_LINE), tap_db=tap, latest=latest)


def _layout_v2(ctx: Ctx, beats: Beats, opts: Options, pl: str, lines, small_size: float, tap, cfg) -> None:
    """The v2 placements. Every one keeps the owner's rules: big words never on the face, running captions inside
    the Reels safe area, one big idea on screen at a time."""
    heroes = {h.word: h for h in beats.heroes}
    hpx = ctx.height / ctx.width
    top_safe = max(0.10, kit.SAFE_TOP * 0.9)

    if pl in PLACEMENTS_NEED_SECOND:
        ctx.notes.append(f"{PLACEMENTS_NEED_SECOND[pl]} needs a second video (b-roll or a screen recording); "
                         "the captions were centred instead.")
        pl = "centered"
        merged = sorted({i for ln in lines for i in ln} | set(heroes))
        for ln in split_lines(_regroup(ctx, merged, opts.words), opts.words):
            h = ctx.head_mean(ctx.T(ln[0]), ctx.E(ln[-1]), n=3)
            y = round(min(max(h.face_y + h.face_r * ctx.width / ctx.height + 0.08, 0.52), 0.66), 4)
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=y, size=small_size, accents=set(heroes), tap_db=tap)
        return

    if pl in ("headroom", "walk_in"):
        for h in beats.heroes:
            start = ctx.T(h.word) - 0.06
            hs = [ctx.head(start + (min(h.until, ctx.end) - start) * k / 5) for k in range(6)]
            hm = ctx.head_mean(start, min(h.until, ctx.end))
            head_top = min(x.top for x in hs)
            if pl == "headroom":                   # the whole word in the space above the head, its foot just
                size = _fit(h.text, min(h.width, 0.80), opts)        # touching the hair
                room = head_top + 0.02 - top_safe
                size = min(size, room / 1.0 / (0.7 / hpx)) if room > 0 else size
                cap = _cap_h(ctx, size)
                x, y = 0.5, max(head_top + 0.02 - cap / 2, top_safe + cap / 2)
            else:                                  # walk_in:                  # full width, the head stands in its lower part (render check
                size = _fit(h.text, 0.94, opts)    # 2026-12-13: centred on the face it was unreadable)
                cap = _cap_h(ctx, size)
                x, y = 0.5, max(head_top - cap * 0.1, top_safe + cap / 2)     # the head covers the bottom ~40 %
            _pay(ctx, h.text, h.word, h.until, opts, behind=True, x=x, y=y, size=size, accent=h.accent,
                 hold=h.hold, impact_db=cfg["impact_db"], why=f"big word: {h.text} ({PLACEMENTS_V2[pl]['label']})")
        _chest_lines(ctx, beats, lines, opts, small_size, tap)
        return

    if pl == "sandwich":
        _sandwich(ctx, beats, opts, lines, small_size, tap, cfg)
        return

    if pl == "upper_third":
        y_line = round(kit.SAFE_TOP + 0.05, 4)
        for h in beats.heroes:
            size = min(_fit(h.text, min(h.width, 0.56), opts), 0.15)
            y = y_line + 0.035 + _cap_h(ctx, size) / 2
            _pay(ctx, h.text, h.word, h.until, opts, behind=False, x=0.5, y=y, size=size, accent=h.accent,
                 hold=h.hold, impact_db=cfg["impact_db"], why=f"big word: {h.text} in the upper third")
        for ln in lines:
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=y_line, size=min(small_size, 0.07), tap_db=tap)
        return

    if pl == "under_speaker":                      # one clean white line just under the chin, no big words
        merged = sorted({i for ln in lines for i in ln} | set(heroes))
        for ln in split_lines(_regroup(ctx, merged, opts.words), opts.words):
            h = ctx.head_mean(ctx.T(ln[0]), ctx.E(ln[-1]), n=3)
            chin = h.face_y + h.face_r * ctx.width / ctx.height
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=round(min(max(chin + 0.045, 0.48), 0.66), 4),
                  size=min(small_size, 0.058), tap_db=tap)
        return

    if pl == "kinetic":                            # the frame dims, words fill it line by line
        _box(ctx, 0.5, 0.5, 1.0, 1.0, 0.0, ctx.end, "full-screen kinetic: the frame dims under the words",
             fill="#000000", opacity=0.55, z=1)
        # render check 2026-12-13: centred words crossed the face. Owner rule: never text on the face, so the
        # big words fill the space above the head and the lines run big across the chest.
        for h in beats.heroes:
            hm = ctx.head_mean(ctx.T(h.word), min(h.until, ctx.end), n=4)
            size = min(_fit(h.text, 0.88, opts), 0.24)
            cap = _cap_h(ctx, size)
            room = hm.top - 0.015 - top_safe
            if cap > room > 0:
                size *= room / cap
                cap = room
            _pay(ctx, h.text, h.word, h.until, opts, behind=False, x=0.5, y=max(hm.top - 0.015 - cap / 2,
                 top_safe + cap / 2), size=size, accent=h.accent, hold=h.hold, impact_db=cfg["impact_db"],
                 why=f"kinetic big word above the head: {h.text}")
        for ln in lines:
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=_chest_y(ctx, ln), size=min(small_size * 1.3, 0.11),
                  tap_db=tap, why="kinetic line across the chest")
        return

    if pl == "letterbox":                          # black bands; captions live in the lower band
        band_t, band_b = kit.SAFE_TOP * 0.95, 0.70          # the lower band starts above the Reels buttons
        _box(ctx, 0.5, band_t / 2, 1.0, band_t, 0.0, ctx.end, "letterbox: top band", fill="#000000", z=1)
        _box(ctx, 0.5, (1 + band_b) / 2, 1.0, 1 - band_b, 0.0, ctx.end, "letterbox: bottom band", fill="#000000",
             z=1)
        merged = sorted({i for ln in lines for i in ln} | set(heroes))
        for ln in split_lines(_regroup(ctx, merged, opts.words), opts.words):
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=round(band_b + 0.045, 4), size=min(small_size, 0.055),
                  accents=set(heroes), tap_db=tap, why="caption in the letterbox band")
        return

    if pl == "split_card":                         # a dark card under the shot holds the captions
        cy = 0.745
        _box(ctx, 0.5, cy, 0.86, 0.085, 0.0, ctx.end, "split card under the shot", fill="#1C1C21", radius=28, z=1,
             enter=kit.mv("rise", 0.3, dist=0.05))
        merged = sorted({i for ln in lines for i in ln} | set(heroes))
        for ln in split_lines(_regroup(ctx, merged, opts.words), opts.words):
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=cy, size=min(small_size, 0.058), accents=set(heroes),
                  tap_db=tap, why="caption on the split card")
        return

    raise KeyError(pl)
