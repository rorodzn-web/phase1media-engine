"""Render caption items to an ASS script (libass) with active-word highlight, karaoke fill, pop/fade
animation, emphasis words, outlines/shadows/boxes and platform safe zones."""
from __future__ import annotations

from ..timeline.schema import CaptionItem, CaptionStyle, Output, Timeline
from . import fonts

# Approximate UI-free regions as fractions of a 1080x1920 frame: (top, bottom, left, right).
# Platforms change their overlays; treat these as conservative defaults, not guarantees.
SAFE_ZONES = {
    "reels":   (220 / 1920, 420 / 1920, 60 / 1080, 140 / 1080),
    "tiktok":  (160 / 1920, 480 / 1920, 60 / 1080, 150 / 1080),
    "shorts":  (200 / 1920, 400 / 1920, 60 / 1080, 140 / 1080),
    "generic": (0.05, 0.05, 0.05, 0.05),
}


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


class _Layout:
    def __init__(self, out: Output, st: CaptionStyle, item: CaptionItem):
        self.st = st
        self.font_px = st.font_size * out.width
        f = fonts.resolve(st.font_family, st.font_weight)
        self.base_font = f["family"] if f else st.font_family  # same name build_ass puts in the Style line
        x0, y0, x1, y1 = safe_rect(out, st.platform)
        texts = [self.word_text(w.text) for w in item.words]
        emph_font = st.emphasis_font_family or st.font_family  # emphasis words render in their own font (\fn)
        width = sum(fonts.text_width(t, emph_font if w.emphasis else st.font_family, st.font_weight,
                                     self.font_px * (st.emphasis_scale if w.emphasis else 1.0) * (w.scale or 1.0))
                    for t, w in zip(texts, item.words))
        width += fonts.text_width(" ", st.font_family, st.font_weight, self.font_px) * max(len(texts) - 1, 0)
        avail = (x1 - x0) * 0.98
        # shrink-to-fit (never grow) so long phrases stay inside the safe zone; 1.12 headroom for pop
        self.fit = min(1.0, avail / (width * 1.12)) if width > 0 else 1.0
        if item.position:
            cx, cy = item.position[0] * out.width, item.position[1] * out.height
        else:
            cx, cy = (x0 + x1) / 2, st.position_y * out.height
        half_h = self.font_px * max(st.emphasis_scale, 1.0) * 0.75
        self.x = min(max(cx, x0 + width * self.fit / 2), x1 - width * self.fit / 2) if width * self.fit < x1 - x0 else cx
        self.y = min(max(cy, y0 + half_h), y1 - half_h)

    def word_text(self, t: str) -> str:
        return _esc(t.upper() if self.st.uppercase else t)


def _span(text: str, scale: float, color: str | None, pop: bool, font: str | None = None) -> str:
    s = scale * 100
    tags = []
    if font:
        tags.append(f"\\fn{font}")
    if color:
        tags.append(f"\\1c{ass_color(color)}")
    if pop:
        tags.append(f"\\fscx{s * 0.78:.0f}\\fscy{s * 0.78:.0f}\\t(0,90,\\fscx{s * 1.07:.0f}\\fscy{s * 1.07:.0f})"
                    f"\\t(90,170,\\fscx{s:.0f}\\fscy{s:.0f})")
    else:
        tags.append(f"\\fscx{s:.0f}\\fscy{s:.0f}")
    return "{" + "".join(tags) + "}" + text


def _line(lay: _Layout, item: CaptionItem, active: int | None, pop: bool) -> str:
    st = lay.st
    parts = []
    for i, w in enumerate(item.words):
        scale = lay.fit * (w.scale or (st.emphasis_scale if w.emphasis else 1.0))
        color = None
        if w.emphasis:
            color = w.color or st.emphasis_color
        elif w.color:
            color = w.color
        if active is not None and i == active:
            color = st.highlight_color if not w.emphasis else (w.color or st.emphasis_color)
            scale *= 1.06
        if color is None:
            color = st.primary_color
        font = None
        if st.emphasis_font_family:
            # libass override tags persist to the end of the line: after an emphasis word every following
            # word would stay in the emphasis font, so always state the font explicitly
            font = st.emphasis_font_family if w.emphasis else lay.base_font
        parts.append(_span(lay.word_text(w.text), scale, color, pop, font))
    return " ".join(parts)


def item_events(out: Output, base: CaptionStyle, item: CaptionItem) -> list[str]:
    st = _merged_style(base, item)
    lay = _Layout(out, st, item)
    pos = f"{{\\an5\\pos({lay.x:.1f},{lay.y:.1f})}}"
    fade = "{\\fad(90,60)}" if st.animation == "fade" else ""
    pop = st.animation == "pop"
    ev = []
    if st.mode == "karaoke":
        # \kf fill sweep: SecondaryColour (unsung) -> PrimaryColour (sung) - see header style "Karaoke"
        lead = max(0.0, item.words[0].start - item.start)
        txt = "{\\k%d}" % round(lead * 100) if lead > 0.01 else ""
        for i, w in enumerate(item.words):
            nxt = item.words[i + 1].start if i + 1 < len(item.words) else w.end
            dur = max(nxt - w.start, 0.01)
            sc = lay.fit * (w.scale or (st.emphasis_scale if w.emphasis else 1.0)) * 100
            txt += "{\\kf%d\\fscx%.0f\\fscy%.0f}%s " % (round(dur * 100), sc, sc, lay.word_text(w.text))
        ev.append(f"Dialogue: 0,{_t(item.start)},{_t(item.end)},Karaoke,,0,0,0,,{pos}{fade}{txt.strip()}")
    elif st.mode in ("highlight", "word"):
        n = len(item.words)
        for i, w in enumerate(item.words):
            s = item.start if i == 0 else w.start
            e = item.end if i == n - 1 else item.words[i + 1].start
            if e - s < 0.01:
                continue
            if st.mode == "word":  # one word on screen at a time, each one pops
                single = item.model_copy(update={"words": [w]})
                text = _line(_Layout(out, st, single), single, 0, pop)
                ev.append(f"Dialogue: 0,{_t(s)},{_t(e)},Caption,,0,0,0,,{pos}{fade}{text}")
            else:
                ev.append(f"Dialogue: 0,{_t(s)},{_t(e)},Caption,,0,0,0,,{pos}{fade if i == 0 else ''}"
                          f"{_line(lay, item, i, pop and i == 0)}")
    else:  # phrase
        ev.append(f"Dialogue: 0,{_t(item.start)},{_t(item.end)},Caption,,0,0,0,,{pos}{fade}{_line(lay, item, None, pop)}")
    return ev


def build_ass(tl: Timeline) -> str:
    out, st = tl.output, tl.captions.style
    fpx = st.font_size * out.width
    outline = st.outline_width * out.width
    shadow = st.shadow * out.width
    bold = -1 if st.font_weight >= 600 else 0
    font = fonts.resolve(st.font_family, st.font_weight)
    fontname = font["family"] if font else st.font_family
    if st.background:
        border_style, outline_col = 3, ass_color(st.background.color, st.background.opacity)
        outline = st.background.padding * out.width / 1080
    else:
        border_style, outline_col = 1, ass_color(st.outline_color)
    back = ass_color("#000000", 0.55)

    def style(name: str, primary: str, secondary: str) -> str:
        return (f"Style: {name},{fontname},{fpx:.0f},{primary},{secondary},{outline_col},{back},{bold},0,0,0,"
                f"100,100,{st.letter_spacing:.1f},0,{border_style},{outline:.1f},{shadow:.1f},5,0,0,0,1")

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
            events += item_events(out, st, it)
    return header + "\n" + "\n".join(events) + "\n"
