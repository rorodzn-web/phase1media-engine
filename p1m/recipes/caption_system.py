"""Custom captions (2026-12-12): the client builds the caption look in the app's Captions step instead of picking a
fixed preset - look (font pairing), colour + finish for the big words, how the white words look and how many sit on
screen, and where it all goes relative to the speaker. Mirrors the owner's two reference boards:
Caption Style Library (claude.ai/artifact/BG5CmjnCD9BrMDT1poNBsd) and Caption Placement Library
(claude.ai/artifact/QN1jp3CqifpszmdrE8UMVz).

`catalog_section()` is exported into catalog/options.json (`caption_system`), so the app's live previews and the
engine read the same fonts, colours and placements. `custom(ctx, beats, intensity)` is the caption preset; it reads
`ctx.caption_options` (the job's selection.caption_options)."""
from __future__ import annotations

from dataclasses import dataclass

from . import kit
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
}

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


def paint(cid: str, finish: str) -> dict:
    """Span paint for a big word: {grad|color, glow, shadow} as kit.word takes it."""
    c = color(cid)
    alpha = "59" if cid in ("white", "silk") else "66"
    if finish == "flat":
        return {"grad": None, "color": c["flat"], "glow": None, "shadow": False}
    grad = {"colors": c["gradient"], "angle": c["angle"]} if c["gradient"] else None
    glow = {"color": c["glow"] + alpha, "blur": 14} if finish == "glow" else None
    return {"grad": grad, "color": None if grad else c["color"], "glow": glow, "shadow": finish == "standard"}


FINISHES = {"standard": ("Standard", "The colour as the style draws it, with a soft shadow."),
            "glow": ("Soft glow", "A soft glow in the word's own colour."),
            "flat": ("Flat", "One solid colour. No gradient, shadow or glow.")}
WHITE_FINISHES = {"shadow": ("Soft shadow", "Reads on any background."),
                  "glow": ("Soft white glow", "A gentle halo. Best on darker footage.")}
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
    "free_side": {"label": "Free side", "mask": False,
                  "blurb": "For speakers framed to one side: the words fill the empty side.",
                  "preview": [{"k": "small", "t": "just", "layer": "front", "x": .55, "y": .35, "fit": .2, "max": .08, "left": True},
                              {"k": "pay", "t": "sold", "layer": "front", "x": .55, "y": .41, "fit": .33, "max": .14, "left": True},
                              {"k": "small", "t": "in nine days", "layer": "front", "x": .55, "y": .475, "fit": .3, "max": .054, "left": True}],
                  "shift": -0.19},
}


@dataclass
class Options:
    look: str = "gold_page"
    color: str | None = None             # None = the look's default
    finish: str | None = None
    words: int = 3
    white_finish: str = "shadow"
    placement: str | None = None
    hook_title: str | None = None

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
        if o.placement not in PLACEMENTS:
            raise KeyError(f"unknown placement '{o.placement}' (have: {', '.join(PLACEMENTS)})")
        o.words = 1 if int(o.words) <= 1 else 3 if int(o.words) <= 3 else 5
        if o.hook_title:
            o.hook_title = " ".join(str(o.hook_title).split())[:60]
        return o


def catalog_section() -> dict:
    return {
        "version": 1,
        "looks": [{"id": k, "label": v["label"], "blurb": v["blurb"], "pay": v["pay"], "small": v["small"],
                   "default_color": v["color"], "default_finish": v["finish"], "default_placement": v["placement"]}
                  for k, v in LOOKS.items()],
        "default_look": "gold_page",
        "colors": [color(c[0]) for c in COLORS],
        "color_families": [{"id": k, "label": v} for k, v in FAMILIES.items()],
        "finishes": [{"id": k, "label": v[0], "blurb": v[1]} for k, v in FINISHES.items()],
        "white_finishes": [{"id": k, "label": v[0], "blurb": v[1]} for k, v in WHITE_FINISHES.items()],
        "words": [{"id": k, "label": v[0], "blurb": v[1]} for k, v in WORDS.items()],
        "words_default": 3,
        "placements": [{"id": k, "label": v["label"], "blurb": v["blurb"], "mask": v["mask"],
                        "preview": v["preview"], "shift": v.get("shift", 0.0)} for k, v in PLACEMENTS.items()],
        "glow_blur": 14, "shadow": kit.SHADOW,
    }


# ---------- drawing ----------
def _case(text: str, case: str) -> str:
    return text.upper() if case == "upper" else text.lower() if case == "lower" else \
        text[:1].upper() + text[1:].lower() if case == "title" else text


def _white(opts: Options) -> dict:
    if opts.white_finish == "glow":
        return {"glow": {"color": "#FFFFFF59", "blur": 12}, "shadow": False}
    return {"glow": None, "shadow": True}


def split_lines(lines: list[list[int]], n: int) -> list[list[int]]:
    """Cap every line at n words (the client's 'words on screen' choice)."""
    out = []
    for ln in lines:
        for k in range(0, len(ln), n):
            out.append(ln[k:k + n])
    return out


def _line(ctx: Ctx, idx: list[int], end: float, opts: Options, *, y: float, size: float, x: float = 0.5,
          align: str = "center", accents: set[int] | None = None, tap_db=None, why="caption") -> list[dict]:
    """White words of one line, each appearing on its own onset; `accents` = word indices drawn in the big-word
    colour (centred / lower-third placements keep the key words coloured inside the line)."""
    sm = LOOKS[opts.look]["small"]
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
    for i, t, wd in zip(idx, texts, ws):
        if accents and i in accents:
            pt = paint(opts.color, opts.finish)
            e = kit.word(ctx, t, max(0.0, ctx.T(i) - 0.02), end, cx + wd / 2, y, size, font=sm["f"], weight=sm["w"],
                         grad=pt["grad"], color=pt["color"] or kit.WHITE, glow=pt["glow"], shadow=pt["shadow"],
                         tracking=sm["tr"], exit=kit.mv("blur", 0.1, "in_cubic", blur=12),
                         why=f"{why}: key word '{t}' in the caption colour")
        else:
            e = kit.word(ctx, t, max(0.0, ctx.T(i) - 0.02), end, cx + wd / 2, y, size, font=sm["f"], weight=sm["w"],
                         glow=wf["glow"], shadow=wf["shadow"], tracking=sm["tr"],
                         exit=kit.mv("blur", 0.1, "in_cubic", blur=12), why=f"{why}: '{t}' on its onset")
        out.append(e)
        cx += wd + sp
    if tap_db is not None:
        ctx.taps.extend((ctx.T(i), tap_db) for i in idx)
    return out


def _pay(ctx: Ctx, text: str, i: int, end: float, opts: Options, *, behind: bool, x: float, y: float, size: float,
         accent: bool = True, hold=False, impact_db=None, why="") -> dict:
    pl = LOOKS[opts.look]["pay"]
    text = _case(text, pl["case"])
    if accent:
        pt = paint(opts.color, opts.finish)
    else:                                     # non-payoff heroes: white with a faint white glow (Gold Page rule)
        pt = {"grad": None, "color": kit.WHITE, "glow": {"color": "#FFFFFF33", "blur": 14}, "shadow": False}
    ent, ext = kit.next_move(ctx)
    e = kit.word(ctx, text, ctx.T(i) - 0.06, end, x, y, size, font=pl["f"], weight=pl["w"], grad=pt["grad"],
                 color=pt["color"] or kit.WHITE, glow=pt["glow"], shadow=pt["shadow"], tracking=pl["tr"],
                 layer="behind_subject" if behind else "foreground", z=4 if behind else 5, enter=ent,
                 exit=kit.NONE if hold else ext,
                 why=why or f"big word: {text} {'behind the head (SAM 2 matte)' if behind else 'in front'}")
    if pl.get("i"):
        e["props"]["spans"][0]["italic"] = True
    if accent and impact_db is not None:
        e["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": impact_db}]
    return e


def _fit(text: str, width: float, opts: Options, role="pay") -> float:
    r = LOOKS[opts.look][role]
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


def _chest_y(ctx: Ctx, idx: list[int]) -> float:
    from .captions import chest_y
    return chest_y(ctx, idx)


def _hide_burn_in(ctx: Ctx) -> None:
    if ctx.tl.captions.items:
        ctx.S("hide_captions", "captions are drawn as graphics by the custom caption preset (kept in SRT/VTT)",
              start=0.0, end=ctx.end)


def custom(ctx: Ctx, beats: Beats, intensity: str) -> None:
    opts = Options.from_dict(getattr(ctx, "caption_options", None))
    cfg = INTENSITY[intensity]
    _hide_burn_in(ctx)
    tap = cfg["tap_db"]
    pl = opts.placement
    heroes = {h.word: h for h in beats.heroes}
    from .beats import auto_lines
    lines = auto_lines(ctx, set(heroes), opts.words)     # the client's words-on-screen choice wins
    small_size = {1: 0.10, 3: 0.08, 5: 0.066}[opts.words]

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

    if pl == "free_side":
        side = _free_side(ctx)
        if side is None:
            ctx.notes.append("Free side: the speaker is centred, so the big words went above the head instead.")
            pl = "above_head"
        else:
            _free_side_layout(ctx, beats, lines, opts, side, small_size, tap)
            return

    if pl == "all_behind":
        _all_behind(ctx, beats, opts, cfg)
        return

    used: set[int] = set()
    for h in beats.heroes:
        start = ctx.T(h.word) - 0.06
        if pl == "above_head":
            pt_w = min(h.width, 0.84)
            text = _case(h.text, LOOKS[opts.look]["pay"]["case"])
            e = kit.hero_front(ctx, text, h.word, h.until, width=pt_w, accent=None)
            _restyle(e, opts, h.accent, text)
            continue
        x, y, size = _head_band(ctx, start, h.until, h.text, h.width, opts)
        _pay(ctx, h.text, h.word, h.until, opts, behind=True, x=x, y=y, size=size, accent=h.accent, hold=h.hold,
             impact_db=cfg["impact_db"])
        hpx = ctx.height / ctx.width
        cap = size * 0.7 / hpx
        if pl in ("stacked", "overlap"):
            setup = _setup_words(ctx, beats, h, 1 if pl == "overlap" else 3)
            if setup:
                used.update(setup)
                stext = " ".join(ctx.words[i]["text"] for i in setup)
                st0 = ctx.T(setup[0]) - 0.02
                if pl == "overlap":
                    ssize = min(size * 0.5, _fit(stext, 0.9, opts, "pay"))
                    sy = y - cap / 2 - ssize * 0.7 / hpx * 0.5 + ssize * 0.7 / hpx * 0.35
                    e = kit.word(ctx, _case(stext, LOOKS[opts.look]["pay"]["case"]), st0, h.until, x, sy, ssize,
                                 font=LOOKS[opts.look]["pay"]["f"], weight=LOOKS[opts.look]["pay"]["w"],
                                 layer="behind_subject", z=5, tracking=LOOKS[opts.look]["pay"]["tr"],
                                 why=f"setup word over '{h.text}' (overlapping its top, behind the head)")
                else:
                    sm = LOOKS[opts.look]["small"]
                    ssize = min(0.088, 0.84 / max(kit.text_w(stext, 1.0, sm["f"], sm["w"]), 1e-6))
                    sy = max(kit.SAFE_TOP + ssize * 0.7 / hpx / 2 + 0.005, y - cap / 2 - 0.02 - ssize * 0.7 / hpx / 2)
                    _line(ctx, setup, h.until, opts, y=sy, size=ssize, x=x, tap_db=None,
                          why=f"setup over '{h.text}'")
    for ln in lines:
        ln = [i for i in ln if i not in used]
        if ln:
            _line(ctx, ln, line_end(ctx, ln, beats), opts, y=_chest_y(ctx, ln), size=small_size, tap_db=tap)


def _restyle(e: dict, opts: Options, accent: bool, text: str) -> None:
    """Apply the look's font + colour to an element kit.hero_front drew (it keeps kit's safe placement); the size
    is rescaled so the word keeps the width kit gave it."""
    pl = LOOKS[opts.look]["pay"]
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
    pt = paint(opts.color, opts.finish) if accent else {"grad": None, "color": kit.WHITE,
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
    sm, pl = LOOKS[opts.look]["small"], LOOKS[opts.look]["pay"]
    y0 = kit.SAFE_TOP + 0.04
    if head:
        s1 = min(0.084, 0.8 / max(kit.text_w(head, 1.0, sm["f"], sm["w"]), 1e-6))
        wf = _white(opts)
        kit.word(ctx, head, 0.0, ctx.end, 0.5, y0, s1, font=sm["f"], weight=sm["w"], glow=wf["glow"],
                 shadow=wf["shadow"], tracking=sm["tr"], why="hook title held for the whole reel")
        y0 += s1 * 0.7 * ctx.width / ctx.height + 0.03
    s2 = min(0.15, _fit(last, 0.5, opts))
    pt = paint(opts.color, opts.finish)
    e = kit.word(ctx, _case(last, pl["case"]), 0.0, ctx.end, 0.5, y0 + s2 * 0.35 * ctx.width / ctx.height, s2,
                 font=pl["f"], weight=pl["w"], grad=pt["grad"], color=pt["color"] or kit.WHITE, glow=pt["glow"],
                 shadow=pt["shadow"], tracking=pl["tr"], why="hook title payoff word")
    if pl.get("i"):
        e["props"]["spans"][0]["italic"] = True


def _free_side(ctx: Ctx) -> str | None:
    """'right' when the speaker sits on the left third (words go right), 'left' for the opposite, None if centred."""
    xs = [ctx.head(ctx.end * k / 8).x for k in range(1, 8)]
    mx = sorted(xs)[len(xs) // 2]
    return "right" if mx < 0.42 else "left" if mx > 0.58 else None


def _free_side_layout(ctx, beats, lines, opts, side, small_size, tap) -> None:
    x = 0.55 if side == "right" else 0.45
    right_edge = 1 - 150 / 1080 if side == "right" else 0.45
    width = (right_edge - x) if side == "right" else (x - 75 / 1080)
    align = "left" if side == "right" else "right"
    hpx = ctx.height / ctx.width
    for h in beats.heroes:
        size = min(0.14, _fit(h.text, width, opts))
        cx = x + kit.text_w(_case(h.text, LOOKS[opts.look]["pay"]["case"]), size, LOOKS[opts.look]["pay"]["f"],
                            LOOKS[opts.look]["pay"]["w"]) / 2 * (1 if side == "right" else -1)
        _pay(ctx, h.text, h.word, h.until, opts, behind=False, x=cx, y=0.41, size=size, accent=h.accent,
             why=f"big word on the free {side} side")
    for ln in lines:
        _line(ctx, ln, line_end(ctx, ln, beats), opts, y=0.41 + 0.14 * 0.7 / hpx, size=min(small_size, 0.06), x=x,
              align=align, tap_db=tap, why=f"caption on the free {side} side")
