"""Render caption items to an ASS script (libass): active-word highlight, karaoke fill, word-by-word reveal,
pop / fade / blur-to-focus animation, typography roles (mixed fonts, weights, italics, colours and vertical
gradients inside one phrase), stacked lines, outlines/shadows/boxes and platform safe zones.

Layout is computed here (not by libass) so every line is its own event at an exact position: this gives control of
line spacing for stacked editorial layouts, and the same numbers are exported to the Remotion preview.
Gradients: libass only fills with solid colours, so gradient words are redrawn on a higher layer in thin horizontal
bands (`\\clip` rectangles), each band a solid colour sampled from the gradient; the band layers use identical text
and tags (so glyphs align exactly) with every other word fully transparent."""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..timeline.schema import CaptionItem, CaptionStyle, CaptionWord, Output, Timeline, WordRole
from . import fonts

# Approximate UI-free regions as fractions of a 1080x1920 frame: (top, bottom, left, right).
# Platforms change their overlays; treat these as conservative defaults, not guarantees.
SAFE_ZONES = {
    "reels":   (220 / 1920, 420 / 1920, 60 / 1080, 140 / 1080),
    "tiktok":  (160 / 1920, 480 / 1920, 60 / 1080, 150 / 1080),
    "shorts":  (200 / 1920, 400 / 1920, 60 / 1080, 140 / 1080),
    "generic": (0.05, 0.05, 0.05, 0.05),
}
_NUMERIC = re.compile(r"[$€£]|\d")
GRADIENT_BANDS = 12
BLUR_IN_MS, BLUR_IN_STRENGTH = 240, 9


def safe_rect(out: Output, platform: str) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) in output pixels. Vertical platforms' zones only apply to portrait outputs."""
    top, bottom, left, right = SAFE_ZONES["generic"] if out.height <= out.width else SAFE_ZONES[platform]
    return left * out.width, top * out.height, out.width * (1 - right), out.height * (1 - bottom)


def ass_color(hex_color: str, alpha: float = 1.0) -> str:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = h[0:2], h[2:4], h[4:6]
    a = int(round((1 - alpha) * 255))
    return f"&H{a:02X}{b}{g}{r}".upper()


def _hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def gradient_at(stops: list[str], u: float) -> str:
    """Colour at position u in [0, 1] of evenly spaced stops (top -> bottom)."""
    u = min(max(u, 0.0), 1.0) * (len(stops) - 1)
    i = min(int(u), len(stops) - 2)
    a, b, f = _hex_rgb(stops[i]), _hex_rgb(stops[i + 1]), u - i
    return "#" + "".join(f"{round(x + (y - x) * f):02X}" for x, y in zip(a, b))


def _esc(t: str) -> str:
    return t.replace("\\", "/").replace("{", "(").replace("}", ")")


def _t(sec: float) -> str:
    cs = int(round(max(sec, 0) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _merged_style(base: CaptionStyle, item: CaptionItem) -> CaptionStyle:
    return CaptionStyle.model_validate({**base.model_dump(), **item.style}) if item.style else base


# ------------------------------------------------------------------ typography roles
@dataclass
class Typo:
    """Resolved typography of one word."""
    text: str
    family: str          # name libass matches (\fn)
    weight: int
    italic: bool
    color: str
    gradient: list[str] | None
    scale: float         # relative to the style font size (fit not applied)
    outline: bool
    role: str | None
    break_before: bool
    path: str | None     # font file, for metrics


def word_role(st: CaptionStyle, w: CaptionWord) -> tuple[str | None, WordRole | None]:
    if w.role:
        return w.role, st.roles.get(w.role)
    if "number" in st.roles and _NUMERIC.search(w.text):
        return "number", st.roles["number"]
    if w.emphasis:
        return "emphasis", st.roles.get("emphasis")
    return None, None


def resolve_word(st: CaptionStyle, w: CaptionWord) -> Typo:
    name, r = word_role(st, w)
    r = r or WordRole()
    emph = name == "emphasis"
    family = r.font_family or (st.emphasis_font_family if emph and st.emphasis_font_family else st.font_family)
    weight = r.font_weight or st.font_weight
    italic = st.italic if r.italic is None else r.italic
    color = w.color or r.color or (st.emphasis_color if name in ("emphasis", "number") else st.primary_color)
    scale = w.scale or r.scale or (st.emphasis_scale if name in ("emphasis", "number") else 1.0)
    case = r.case or ("upper" if st.uppercase else "lower" if st.lowercase else "as_is")
    text = w.text.upper() if case == "upper" else w.text.lower() if case == "lower" else w.text
    f = fonts.resolve(family, weight, italic)
    return Typo(text=_esc(text), family=f["family"] if f else family, weight=weight, italic=italic, color=color,
                gradient=None if w.color else r.gradient, scale=scale,
                outline=True if r.outline is None else r.outline, role=name,
                break_before=w.break_before or r.break_before, path=f["path"] if f else None)


# ------------------------------------------------------------------ layout
@dataclass
class Line:
    words: list[int]     # indices into item.words
    y: float             # centre (output px)
    height: float        # libass line box height (after fit)
    baseline: float      # baseline y (output px)


class _Layout:
    def __init__(self, out: Output, st: CaptionStyle, item: CaptionItem):
        self.st, self.out = st, out
        self.font_px = st.font_size * out.width
        f = fonts.resolve(st.font_family, st.font_weight, st.italic)
        self.base_font = f["family"] if f else st.font_family  # same name build_ass puts in the Style line
        self.typo = [resolve_word(st, w) for w in item.words]
        x0, y0, x1, y1 = safe_rect(out, st.platform)

        groups: list[list[int]] = []
        for i, ty in enumerate(self.typo):
            if not groups or (ty.break_before and groups[-1]):
                groups.append([])
            groups[-1].append(i)

        def wpx(i: int) -> float:
            ty = self.typo[i]
            return fonts.text_width(ty.text, ty.family, ty.weight, self.font_px * ty.scale, ty.italic)

        def space_px(i: int) -> float:  # the space after word i is drawn in word i's font/size
            ty = self.typo[i]
            return fonts.text_width(" ", ty.family, ty.weight, self.font_px * ty.scale, ty.italic)

        widths = [sum(wpx(i) for i in g) + sum(space_px(i) for i in g[:-1]) for g in groups]
        self.width = max(widths) if widths else 0.0
        avail = (x1 - x0) * 0.98
        # shrink-to-fit (never grow) so long phrases stay inside the safe zone; headroom for pop / active scale
        headroom = 1.12 if st.animation == "pop" or st.mode == "highlight" else 1.03
        self.fit = min(1.0, avail / (self.width * headroom)) if self.width > 0 else 1.0

        # vertical: libass line box = max ascent + max descent of the fonts on the line (win metrics)
        boxes = []
        for g in groups:
            asc = max(self.font_px * self.typo[i].scale * self.fit * self._asc_ratio(i) for i in g)
            desc = max(self.font_px * self.typo[i].scale * self.fit * (1 - self._asc_ratio(i)) for i in g)
            boxes.append((asc, desc))
        heights = [a + d for a, d in boxes]
        centres = [0.0]
        for h0, h1 in zip(heights, heights[1:]):
            centres.append(centres[-1] + st.line_spacing * (h0 + h1) / 2)
        block_top = centres[0] - heights[0] / 2 if heights else 0.0
        block_bot = centres[-1] + heights[-1] / 2 if heights else 0.0
        self.block_h = block_bot - block_top

        if item.position:
            cx, cy = item.position[0] * out.width, item.position[1] * out.height
        else:
            cx, cy = (x0 + x1) / 2, st.position_y * out.height
        half_w, half_h = self.width * self.fit / 2, self.block_h / 2
        self.x = min(max(cx, x0 + half_w), x1 - half_w) if half_w * 2 < x1 - x0 else cx
        self.y = min(max(cy, y0 + half_h), y1 - half_h) if half_h * 2 < y1 - y0 else cy
        off = self.y - (block_top + block_bot) / 2
        self.lines = [Line(g, c + off, h, c + off - h / 2 + a) for g, c, h, (a, _) in zip(groups, centres, heights, boxes)]

    def _asc_ratio(self, i: int) -> float:
        p = self.typo[i].path
        return fonts.ascent_ratio(p) if p else 0.8

    def em_px(self, i: int) -> float:
        p = self.typo[i].path
        return self.font_px * self.typo[i].scale * self.fit / (fonts.line_em(p) if p else 1.4)

    def word_text(self, t: str) -> str:  # karaoke path (single line, style case)
        return _esc(t.upper() if self.st.uppercase else t.lower() if self.st.lowercase else t)

    def export(self) -> dict:
        """Layout for the Remotion preview (normalised): fit, block centre, and each line's centre + words."""
        return {"fit": round(self.fit, 4), "x": round(self.x / self.out.width, 5), "y": round(self.y / self.out.height, 5),
                "lines": [{"y": round(ln.y / self.out.height, 5), "words": ln.words} for ln in self.lines]}


# ------------------------------------------------------------------ spans
def _span(lay: _Layout, i: int, *, visible: bool, appear: bool, active: bool, pop: bool,
          band: str | None = None) -> str:
    """One word as an ASS override block + text. Every block states font, weight, italic, colour and alpha
    explicitly: libass override tags persist to the end of the line."""
    st, ty = lay.st, lay.typo[i]
    s = lay.fit * ty.scale * (1.06 if active else 1.0) * 100
    color = ty.color
    if active and ty.role is None and not ty.gradient:
        color = st.highlight_color
    if band is not None:  # gradient band layer: only gradient words, fill only
        draw = visible and bool(ty.gradient)
        color = band if draw else color
    elif ty.gradient:
        color = gradient_at(ty.gradient, 0.5)  # base layer: mid colour under the bands (+ outline/shadow)
    tags = [f"\\fn{ty.family}", f"\\b{ty.weight}", f"\\i{1 if ty.italic else 0}", f"\\1c{ass_color(color)}"]
    if band is not None:
        hidden = not (visible and ty.gradient)
        tags.append("\\alpha&HFF&" if hidden else "\\1a&H00&\\3a&HFF&\\4a&HFF&")
        if not hidden and appear:
            tags[-1] = "\\1a&HFF&\\3a&HFF&\\4a&HFF&" + _appear(st, "\\1a&H00&")
    elif not visible:
        tags.append("\\alpha&HFF&")
    else:
        tags.append("\\alpha&H00&" + ("" if ty.outline else "\\3a&HFF&"))
        if appear:
            tags[-1] = "\\alpha&HFF&" + _appear(st, "\\alpha&H00&" + ("" if ty.outline else "\\3a&HFF&"))
        elif st.animation == "blur_in":
            tags.append("\\blur0")
    if pop:
        tags.append(f"\\fscx{s * 0.78:.0f}\\fscy{s * 0.78:.0f}\\t(0,90,\\fscx{s * 1.07:.0f}\\fscy{s * 1.07:.0f})"
                    f"\\t(90,170,\\fscx{s:.0f}\\fscy{s:.0f})")
    else:
        tags.append(f"\\fscx{s:.0f}\\fscy{s:.0f}")
    return "{" + "".join(tags) + "}" + ty.text


def _appear(st: CaptionStyle, to_alpha: str) -> str:
    """Per-word entrance used by reveal mode (event starts when the word is spoken)."""
    if st.animation == "blur_in":
        return f"\\blur{BLUR_IN_STRENGTH}\\t(0,{BLUR_IN_MS},{to_alpha}\\blur0)"
    if st.animation in ("fade", "pop"):
        return f"\\t(0,120,{to_alpha})"
    return to_alpha.replace("\\t", "")


def _line_text(lay: _Layout, ln: Line, *, visible: set[int], appear: int | None, active: int | None,
               pop: bool, band: str | None = None) -> str:
    # band layers get the same pop transforms as the base layer so glyph geometry stays identical
    return " ".join(_span(lay, i, visible=i in visible, appear=i == appear, active=i == active, pop=pop, band=band)
                    for i in ln.words)


def _line(lay: _Layout, item: CaptionItem, active: int | None, pop: bool) -> str:
    """All lines' spans joined (kept for callers/tests that inspect the generated tags)."""
    allw = set(range(len(item.words)))
    return " ".join(_line_text(lay, ln, visible=allw, appear=None, active=active, pop=pop) for ln in lay.lines)


def _band_events(lay: _Layout, ln: Line, start: float, end: float, *, visible: set[int], appear: int | None,
                 active: int | None, pop: bool, lead: str) -> list[str]:
    grads = [i for i in ln.words if lay.typo[i].gradient and i in visible]
    if not grads:
        return []
    # gradient spans the ink of the tallest gradient word: from ascender (~0.74 em above baseline) to baseline
    em = max(lay.em_px(i) for i in grads)
    stops = lay.typo[grads[0]].gradient
    y_top, y_bot = ln.baseline - 0.74 * em, ln.baseline + 0.04 * em
    step = (y_bot - y_top) / GRADIENT_BANDS
    W = lay.out.width
    ev = []
    for k in range(GRADIENT_BANDS):
        a = y_top + k * step if k else ln.y - ln.height  # first/last bands extend to cover outliers/descenders
        b = y_top + (k + 1) * step if k < GRADIENT_BANDS - 1 else ln.y + ln.height
        col = gradient_at(stops, (k + 0.5) / GRADIENT_BANDS)
        clip = f"\\clip(0,{int(a)},{W},{int(b) + 1})"
        txt = _line_text(lay, ln, visible=visible, appear=appear, active=active, pop=pop, band=col)
        ev.append(f"Dialogue: 1,{_t(start)},{_t(end)},Caption,,0,0,0,,{{\\an5\\pos({lay.x:.1f},{ln.y:.1f}){clip}}}"
                  f"{lead}{txt}")
    return ev


def item_events(out: Output, base: CaptionStyle, item: CaptionItem) -> list[str]:
    st = _merged_style(base, item)
    lay = _Layout(out, st, item)
    n = len(item.words)
    ev: list[str] = []
    if st.mode == "karaoke":
        # \kf fill sweep: SecondaryColour (unsung) -> PrimaryColour (sung) - see header style "Karaoke"
        pos = f"{{\\an5\\pos({lay.x:.1f},{lay.y:.1f})}}"
        fade = "{\\fad(90,60)}" if st.animation in ("fade", "blur_in") else ""
        lead = max(0.0, item.words[0].start - item.start)
        txt = "{\\k%d}" % round(lead * 100) if lead > 0.01 else ""
        for i, w in enumerate(item.words):
            nxt = item.words[i + 1].start if i + 1 < n else w.end
            dur = max(nxt - w.start, 0.01)
            sc = lay.fit * lay.typo[i].scale * 100
            txt += "{\\kf%d\\fscx%.0f\\fscy%.0f}%s " % (round(dur * 100), sc, sc, lay.word_text(w.text))
        return [f"Dialogue: 0,{_t(item.start)},{_t(item.end)},Karaoke,,0,0,0,,{pos}{fade}{txt.strip()}"]

    if st.mode == "word":  # one word on screen at a time, each one animates in
        for i, w in enumerate(item.words):
            s = item.start if i == 0 else w.start
            e = item.end if i == n - 1 else item.words[i + 1].start
            if e - s >= 0.01:
                single = item.model_copy(update={"words": [w.model_copy(update={"break_before": False})]})
                ev += _emit(_Layout(out, st, single), st, s, e, visible={0}, appear=None, active=0, first=True)
        return ev

    allw = set(range(n))
    if st.mode == "phrase":
        return _emit(lay, st, item.start, item.end, visible=allw, appear=None, active=None, first=True)
    for i, w in enumerate(item.words):  # highlight / reveal: one step per spoken word
        s = item.start if i == 0 else w.start
        e = item.end if i == n - 1 else item.words[i + 1].start
        if e - s < 0.01:
            continue
        if st.mode == "reveal":
            ev += _emit(lay, st, s, e, visible=set(range(i + 1)), appear=i, active=None, first=False)
        else:
            ev += _emit(lay, st, s, e, visible=allw, appear=None, active=i, first=i == 0)
    return ev


def _emit(lay: _Layout, st: CaptionStyle, start: float, end: float, *, visible: set[int], appear: int | None,
          active: int | None, first: bool) -> list[str]:
    """Events for one time step: one base event per (partly) visible line + gradient band events."""
    pop = st.animation == "pop" and first and appear is None
    lead = ""
    if first and appear is None:
        if st.animation == "fade":
            lead = "{\\fad(90,60)}"
        elif st.animation == "blur_in":
            lead = f"{{\\fad({BLUR_IN_MS},0)\\blur{BLUR_IN_STRENGTH}\\t(0,{BLUR_IN_MS},\\blur0)}}"
    ev = []
    for ln in lay.lines:
        if not visible.intersection(ln.words):
            continue
        txt = _line_text(lay, ln, visible=visible, appear=appear, active=active, pop=pop)
        if lead and "\\blur" in lead:  # whole-line blur-in: per-word \blur0 would cancel it
            txt = txt.replace("\\blur0", "")
        ev.append(f"Dialogue: 0,{_t(start)},{_t(end)},Caption,,0,0,0,,{{\\an5\\pos({lay.x:.1f},{ln.y:.1f})}}{lead}{txt}")
        ev += _band_events(lay, ln, start, end, visible=visible, appear=appear, active=active, pop=pop, lead=lead)
    return ev


def build_ass(tl: Timeline) -> str:
    out, st = tl.output, tl.captions.style
    fpx = st.font_size * out.width
    outline = st.outline_width * out.width
    shadow = st.shadow * out.width
    bold = -1 if st.font_weight >= 600 else 0
    font = fonts.resolve(st.font_family, st.font_weight, st.italic)
    fontname = font["family"] if font else st.font_family
    if st.background:
        border_style, outline_col = 3, ass_color(st.background.color, st.background.opacity)
        outline = st.background.padding * out.width / 1080
    else:
        border_style, outline_col = 1, ass_color(st.outline_color)
    back = ass_color("#000000", 0.55)

    def style(name: str, primary: str, secondary: str) -> str:
        return (f"Style: {name},{fontname},{fpx:.0f},{primary},{secondary},{outline_col},{back},{bold},"
                f"{-1 if st.italic else 0},0,0,100,100,{st.letter_spacing:.1f},0,{border_style},{outline:.1f},"
                f"{shadow:.1f},5,0,0,0,1")

    header = "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {out.width}", f"PlayResY: {out.height}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "YCbCr Matrix: TV.709", "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
        "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        style("Caption", ass_color(st.primary_color), ass_color(st.primary_color)),
        style("Karaoke", ass_color(st.highlight_color), ass_color(st.primary_color)),
        "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ])
    events = []
    if tl.captions.enabled:
        for it in tl.captions.items:
            if not it.burn_in:
                continue
            events += item_events(out, st, it)
            ist = _merged_style(st, it)
            for w in it.words:  # every face libass will be asked for must exist in fonts.libass_dir()
                ty = resolve_word(ist, w)
                fonts.libass_face(ty.family, ty.weight, ty.italic)
    fonts.libass_face(fontname, st.font_weight, st.italic)
    return header + "\n" + "\n".join(events) + "\n"
