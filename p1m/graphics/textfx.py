"""Text animation library (owner, 2026-12-22): 64 text animations rebuilt frame by frame from five reference reels
(set A = A01-A20, set B = B01-B20, set C = C01-C24 from three more reels, repeats left out; the owner's review board
lives in Z:/Phase1Media-Editor/text-anim-library).

Any text element can use them through `props.textfx` (drawn by remotion/src/elements/TextFx.tsx):

    props["textfx"] = {"in": "bounce_drop", "hold": "letter_wave", "out": "dust_away",
                       "speed": 1.0, "accent": "#C1AFFB", "ink": "#111111", "tag": None, "swap": None, "seed": None}

- `in` plays from the element's start, `hold` starts when the in-animation has settled, `out` ends exactly at the
  element's end. Ids or codes ("A05") both work. Leave the element's own `enter`/`exit` as "none" (`kit.NONE`).
- `speed` divides every timing (the reference pace is 1.0; running captions usually want 1.5-2.5). `in_speed`,
  `hold_speed` and `out_speed` set one slot's own speed.
- The word keeps its own paint (colour or gradient, glow, soft shadow). `accent` is the second colour some animations
  use (crests, carets, highlight boxes, scramble strips); `ink` is the dark colour (text on a highlight box).
- `tag` = the small word split_reveal shows between the halves (also the ticker_tape text and the parallax_layers
  subtitle); `swap` = the word strike_swap rolls in, or for word_cycle the words that replace the last word
  (a list, or one string split on "|").

`TEXT_FX` is the catalogue (keep the ids, jobs and frame counts in step with TextFx.tsx; tests/test_textfx.py checks).
`tier` says where an animation reads best: "running" (fast, 1-3 word captions), "hero" (one big word), or "both".
"""
from __future__ import annotations

from typing import Any, Optional

# id: (code, name, job, frames at 30 fps for the reference pace, tier, needs, what it does)
_RAW = [
    ("typewriter", "A01", "Typewriter", "in", 24, "both", None, "Letters type on one by one with a blinking caret in the accent colour."),
    ("mask_rise", "A02", "Mask Rise", "in", 21, "both", None, "Each letter rises up out of a hidden line, one after another."),
    ("scale_punch", "A03", "Scale Punch", "in", 18, "hero", None, "Starts huge, grey and faint, slams down past full size tinted with the accent, then settles."),
    ("tracking_close", "A04", "Tracking Close", "in", 34, "hero", None, "Wide, blurred and grey letters pull together into the word."),
    ("bounce_drop", "A05", "Bounce Drop", "in", 42, "both", None, "Letters drop in from above one after another with a big damped bounce."),
    ("blur_focus", "A06", "Blur Focus", "in", 21, "both", None, "Fades in while a heavy blur clears to sharp."),
    ("slot_roll", "A07", "Slot Roll", "in", 36, "hero", None, "Slot-machine columns of accent letters roll and lock left to right."),
    ("highlight_swipe", "A08", "Highlight Swipe", "hold", 32, "both", None, "A slanted accent box wipes behind the word; letters inside turn ink."),
    ("liquid_fill", "A09", "Liquid Fill", "hold", 47, "hero", None, "Outline only, then the word's colour rises from the bottom with a moving wave."),
    ("outline_echo", "A10", "Outline Echo", "hold", 46, "hero", None, "Outline copies in the accent spread above and below the word and keep drifting."),
    ("weight_shift", "A11", "Weight Shift", "hold", 43, "hero", "variable_font", "Each letter swells from hairline accent to full weight, left to right."),
    ("light_sweep", "A12", "Light Sweep", "hold", 40, "both", None, "The word dims while a soft white band sweeps across it."),
    ("letter_wave", "A13", "Letter Wave", "hold", 0, "hero", None, "Letters ride a travelling sine wave and tilt; crests turn the accent."),
    ("hand_jitter", "A14", "Hand Jitter", "hold", 0, "hero", None, "Each letter boils 15 times a second over a hard accent shadow."),
    ("diagonal_slice", "A15", "Diagonal Slice", "out", 61, "hero", None, "An accent line cuts the word on a slant; the halves slide apart."),
    ("shutter_close", "A16", "Shutter Close", "out", 63, "hero", None, "Vertical slats pinch shut left to right until the word is gone."),
    ("pixel_break", "A17", "Pixel Break", "out", 66, "hero", None, "The word turns to growing pixel blocks that blink out at random."),
    ("gravity_fall", "A18", "Gravity Fall", "out", 64, "hero", None, "Letters tip and fall one by one, turning the accent as they drop."),
    ("dust_away", "A19", "Dust Away", "out", 96, "hero", None, "The word breaks into particles left to right that drift up and away."),
    ("zoom_into", "A20", "Zoom Through", "out", 71, "hero", None, "Zooms into the counter of an O (or the middle letter) until the word fills the frame."),
    ("typewriter_fast", "B01", "Typewriter (fast)", "in", 20, "running", None, "Types out quickly with a caret in the accent colour."),
    ("fade_up", "B02", "Fade Up", "in", 15, "running", None, "Rises and fades in from grey to the word's colour."),
    ("blur_in", "B03", "Blur In", "in", 24, "both", None, "Blur, wide spacing and fade all resolve together."),
    ("tracking_expand", "B04", "Tracking Expand", "in", 26, "hero", None, "Fades in, then the letter spacing opens out (stays wide)."),
    ("marker_highlight", "B05", "Marker Highlight", "in", 18, "both", None, "A slanted accent box with an ink edge and hard shadow wipes behind the word."),
    ("word_stagger", "B06", "Word Stagger", "in", 27, "running", None, "Words rise in one at a time; the last word gets an ink pill and turns the accent."),
    ("count_up", "B07", "Number Count-up", "in", 31, "hero", "number", "Counts up to the number in the text; what follows the number fades in in the accent."),
    ("scramble", "B08", "Scramble Decode", "in", 24, "both", None, "Random characters lock into the word left to right."),
    ("rgb_glitch", "B09", "RGB Glitch", "in", 32, "hero", None, "One-frame glitch bursts: shifted slices and an accent offset copy."),
    ("letter_flip", "B10", "Letter Flip", "in", 16, "running", None, "Letters flip up from flat on the baseline, one after another."),
    ("sine_wave", "B11", "Sine Wave", "hold", 0, "both", None, "Letters ride a sine wave; the crest glows the accent."),
    ("split_reveal", "B12", "Split Reveal", "in", 23, "hero", "tag", "The word splits open and an accent tag stretches in (without a tag the halves close together)."),
    ("extrude_3d", "B13", "3D Extrude", "in", 11, "hero", None, "Fades in, then a deep extrusion in a darker shade grows out."),
    ("liquid_fill_fast", "B14", "Liquid Fill (fast)", "in", 26, "hero", None, "Outline on a faint tint, then the colour fills it from the bottom."),
    ("decode_marker", "B15", "Decode Marker", "in", 31, "hero", None, "Scramble locks into the word, then a slanted ink marker wipes behind it (text turns accent)."),
    ("blur_bounce", "B16", "Blur Bounce", "in", 27, "both", None, "Letters fall in blurred and bounce, accent and word colour mixed."),
    ("zoom_shake", "B17", "Zoom Shake", "in", 10, "hero", None, "Slams down from huge and blurred, then shakes."),
    ("strike_swap", "B18", "Strike Rotate", "hold", 27, "hero", "swap", "An accent strike crosses the word out; with `swap` it rolls away and the new word rolls in."),
    ("rise", "B19", "Rise", "in", 17, "running", None, "Letters rise one by one out of a hidden line (fast)."),
    ("outline_extrude", "B20", "Outline Extrude", "in", 17, "hero", None, "Outline fades in and fills, then stacked outline copies extrude it."),
    # set C (2026-12-22): new ones from three more owner reels; repeats of A/B were left out
    ("pop_in", "C01", "Pop In", "in", 18, "both", None, "Letters pop up from nothing with an overshoot and a small tilt; every other letter in the accent."),
    ("mask_slide", "C02", "Mask Slide", "in", 30, "both", None, "A caret bar appears and the word slides out from behind it to the left; the bar fades."),
    ("spin_in", "C03", "Spin In", "in", 24, "hero", None, "Letters spin in small from upside down one by one, then the word turns its own colour left to right."),
    ("color_sweep", "C04", "Color Sweep", "hold", 24, "both", None, "Each letter hops up and turns the accent, left to right."),
    ("box_reveal", "C05", "Box Reveal", "in", 26, "hero", None, "A solid block grows out of a thin bar, then shrinks to the right to uncover the word."),
    ("neon_flicker", "C06", "Neon Flicker", "in", 24, "hero", None, "A dim word flickers on and off like a neon tube, then stays lit with a glow."),
    ("stretch", "C07", "Stretch", "in", 24, "both", None, "Letters spring up from the baseline, squashed flat then stretched tall, and settle."),
    ("circle_text", "C08", "Circle Text", "in", 22, "hero", "short_phrase", "The letters bend into a ring that keeps turning, an accent dot in the middle (best with a phrase ending in ' • ')."),
    ("stroke_draw", "C09", "Stroke Draw", "in", 30, "hero", None, "The letters' outlines draw themselves, then the fill fades in."),
    ("skew_slide", "C10", "Skew Slide", "in", 20, "both", None, "The word shoots in from the right leaning forward, overshoots and straightens."),
    ("kinetic_stack", "C11", "Kinetic Stack", "in", 16, "hero", "short_word", "Five rows of the word scroll in opposite directions; the middle row solid, the rest outlines."),
    ("letter_shuffle", "C12", "Letter Shuffle", "in", 30, "hero", None, "The letters start in the wrong order and hop over each other into place."),
    ("pixel_reveal", "C13", "Pixel Reveal", "in", 22, "hero", None, "The word builds out of blocks that flash the accent (Pixel Break in reverse)."),
    ("jelly", "C14", "Jelly", "in", 22, "both", None, "The word grows in with an elastic wobble, wide then tall, and settles."),
    ("echo_trail", "C15", "Echo Trail", "in", 22, "hero", None, "The word slides in from the left trailing accent outline copies that catch up and merge."),
    ("word_cycle", "C16", "Word Cycle", "hold", 21, "hero", "swap_words", "The last word rolls up through a list of words (swap), the rest of the line stays."),
    ("explode_in", "C17", "Explode In", "in", 18, "hero", None, "Letters fly in from scattered spots, spinning and blurred, and assemble."),
    ("gradient_flow", "C18", "Gradient Flow", "hold", 0, "hero", None, "A rainbow gradient (or the word's own gradient) flows through the letters, looping."),
    ("count_in", "C19", "Count In", "in", 22, "hero", None, "3, 2, 1 in the accent, then the word slams in."),
    ("split_line_open", "C20", "Split Line Open", "in", 22, "hero", None, "A line draws across, splits into two that part, and the word unfolds between them."),
    ("ticker_tape", "C21", "Ticker Tape", "in", 18, "hero", None, "A tilted accent tape of the word (or tag) shoots in and keeps scrolling; the word scales in above."),
    ("brush_stroke", "C22", "Brush Stroke", "in", 20, "hero", None, "A painted accent brush stroke sweeps behind the word, then the word rises in, in ink."),
    ("frame_draw", "C23", "Frame Draw", "in", 28, "hero", None, "An accent frame draws around the word while the spread, dim letters pull in and brighten; corner dots."),
    ("parallax_layers", "C24", "Parallax Layers", "in", 24, "hero", None, "A giant faint outline of the word drifts behind while the word fades in; tag = an accent subtitle."),
]

TEXT_FX: dict[str, dict[str, Any]] = {
    i: {"id": i, "code": c, "name": n, "job": j, "frames": f, "tier": tier, "needs": needs, "description": d}
    for i, c, n, j, f, tier, needs, d in _RAW
}
BY_CODE = {v["code"]: k for k, v in TEXT_FX.items()}
SLOTS = ("in", "hold", "out")
KEYS = {"in", "hold", "out", "speed", "in_speed", "hold_speed", "out_speed", "accent", "ink", "tag", "swap", "seed"}


def resolve(x: Optional[str]) -> Optional[str]:
    """Id for an id or a code ('A05'); None for None; ValueError for anything unknown."""
    if x is None:
        return None
    if x in TEXT_FX:
        return x
    if str(x).upper() in BY_CODE:
        return BY_CODE[str(x).upper()]
    raise ValueError(f"unknown text animation '{x}' (see p1m.graphics.textfx.TEXT_FX)")


def validate(cfg: dict) -> dict:
    """Check a props.textfx dict: known keys, known ids, each id in the slot its job allows."""
    if not isinstance(cfg, dict):
        raise ValueError("props.textfx must be an object")
    bad = set(cfg) - KEYS
    if bad:
        raise ValueError(f"props.textfx: unknown key(s) {sorted(bad)} (allowed: {sorted(KEYS)})")
    for slot in SLOTS:
        i = resolve(cfg.get(slot))
        if i and TEXT_FX[i]["job"] != slot:
            raise ValueError(f"props.textfx.{slot}: '{i}' is a {TEXT_FX[i]['job']} animation")
    for k in ("speed", "in_speed", "hold_speed", "out_speed"):
        sp = cfg.get(k, 1.0)
        if not isinstance(sp, (int, float)) or not 0.1 <= sp <= 6:
            raise ValueError(f"props.textfx.{k} must be a number between 0.1 and 6")
    return cfg


def textfx(in_: Optional[str] = None, hold: Optional[str] = None, out: Optional[str] = None, *, speed: float = 1.0,
           accent: Optional[str] = None, ink: Optional[str] = None, tag: Optional[str] = None,
           swap: Optional[str | list[str]] = None, seed: Optional[int] = None) -> dict:
    """Build a props.textfx dict (ids or codes)."""
    cfg = {"in": resolve(in_), "hold": resolve(hold), "out": resolve(out), "speed": speed, "accent": accent,
           "ink": ink, "tag": tag, "swap": swap, "seed": seed}
    return validate({k: v for k, v in cfg.items() if v is not None})


def length(cfg: dict, slot: str) -> float:
    """Seconds the slot's animation takes at the config's speed (0 for looping holds or an empty slot)."""
    i = resolve(cfg.get(slot))
    return TEXT_FX[i]["frames"] / 30.0 / float(cfg.get(f"{slot}_speed", cfg.get("speed", 1.0))) if i else 0.0


def check_element(e: dict) -> None:
    """Validate props.textfx on a text element and its children (called by the timeline schema)."""
    if e.get("type") == "text" and e.get("props", {}).get("textfx") is not None:
        validate(e["props"]["textfx"])
    for ch in e.get("children") or []:
        check_element(ch if isinstance(ch, dict) else ch.model_dump())


def catalog() -> list[dict]:
    """The catalogue as a list (registry, HQ, docs)."""
    return [dict(v) for v in TEXT_FX.values()]


# ------------------------------------------------------------------ test card / preview loops
SAMPLE_WORDS = {
    "typewriter": "TYPE", "mask_rise": "RISE", "scale_punch": "PUNCH", "tracking_close": "CLOSE", "bounce_drop": "DROP",
    "blur_focus": "FOCUS", "slot_roll": "ROLL", "highlight_swipe": "MARK", "liquid_fill": "FILL", "outline_echo": "ECHO",
    "weight_shift": "HEAVY", "light_sweep": "SHINE", "letter_wave": "WAVE", "hand_jitter": "JITTER",
    "diagonal_slice": "SLICE", "shutter_close": "BLINDS", "pixel_break": "PIXEL", "gravity_fall": "FALL",
    "dust_away": "DUST", "zoom_into": "ZOOM", "typewriter_fast": "Hello, world", "fade_up": "Simple",
    "blur_in": "Focus", "tracking_expand": "SPACE", "marker_highlight": "Highlight", "word_stagger": "Make it pop.",
    "count_up": "10,000+", "scramble": "DECODE", "rgb_glitch": "GLITCH", "letter_flip": "FLIP", "sine_wave": "Wavy text",
    "split_reveal": "SPLIT", "extrude_3d": "DEPTH", "liquid_fill_fast": "FILL", "decode_marker": "CODE",
    "blur_bounce": "Bounce", "zoom_shake": "BOOM", "strike_swap": "Cheap", "rise": "Create", "outline_extrude": "LEVEL UP",
    "pop_in": "Pop!", "mask_slide": "Slide", "spin_in": "Spin", "color_sweep": "Sweep", "box_reveal": "Reveal",
    "neon_flicker": "NEON", "stretch": "Stretch", "circle_text": "TEXT • ANIMATION • ", "stroke_draw": "Draw",
    "skew_slide": "FAST", "kinetic_stack": "MOVE", "letter_shuffle": "Shuffle", "pixel_reveal": "PIXEL",
    "jelly": "Jelly", "echo_trail": "Echo", "word_cycle": "Just Design", "explode_in": "Boom", "gradient_flow": "Gradient",
    "count_in": "GO", "split_line_open": "OPEN", "ticker_tape": "LIVE", "brush_stroke": "Brush", "frame_draw": "FRAME",
    "parallax_layers": "DEPTH",
}


def slot_config(fx_id: str, **kw) -> dict:
    """A props.textfx that plays one animation in its own slot (sample tag/swap filled in)."""
    i = resolve(fx_id)
    job = TEXT_FX[i]["job"]
    cfg = {job: i, **kw}
    if i == "split_reveal":
        cfg.setdefault("tag", "REVEAL")
    if i == "strike_swap":
        cfg.setdefault("swap", "Premium")
    if i == "word_cycle":
        cfg.setdefault("swap", ["Build", "Ship."])
    if i == "parallax_layers":
        cfg.setdefault("tag", "Layers")
    return validate(cfg)


def lab(pub_dir, cells: list[dict], *, width=1080, height=1920, fps=30, seconds=3.6, background="#0F0E14") -> dict:
    """Write public/textfx-lab.json for the TextFxLab composition. cells = [{id, text, x, y, size, span: {...},
    textfx: {...}, start, end}] (fractions of the frame; size = fraction of the width)."""
    import json
    from pathlib import Path
    from ..render.composite import export_fonts
    from ..timeline.schema import Element
    pub = Path(pub_dir)
    els = []
    for k, c in enumerate(cells):
        sp = {"text": c["text"], "size": c.get("size", 0.06), "font": "Inter", "weight": 900, "color": "#F2F0EA",
              "tracking": -0.03, **c.get("span", {})}
        e = {"id": f"fx{k:02d}_{c.get('id', 'x')}", "type": "text", "start": c.get("start", 0.0),
             "end": c.get("end", seconds), "x": c["x"], "y": c["y"], "reason": "text animation test card",
             "props": {"spans": [sp], "align": "center", "line_height": c.get("line_height", 1.15),
                       "textfx": validate(c["textfx"])},
             "enter": {"preset": "none", "duration": 0}, "exit": None}
        els.append(Element.model_validate(e).model_dump(mode="json"))
    data = {"fonts": export_fonts(pub), "width": width, "height": height, "fps": fps,
            "frames": int(round(seconds * fps)), "background": background, "graphics": els}
    (pub / "textfx-lab.json").write_text(json.dumps(data), encoding="utf-8")
    return data


def grid_cells(ids: list[str] | None = None, cols: int = 4, size: float = 0.05, top: float = 0.04,
               bottom: float = 0.97, seconds: float = 3.6, **paint) -> list[dict]:
    """Every animation (or `ids`) in a grid, each with its sample word."""
    ids = [resolve(i) for i in (ids or list(TEXT_FX))]
    rows = (len(ids) + cols - 1) // cols
    out = []
    for k, i in enumerate(ids):
        r, c = divmod(k, cols)
        out.append({"id": i, "text": SAMPLE_WORDS[i], "x": (c + 0.5) / cols, "y": top + (r + 0.5) * (bottom - top) / rows,
                    "size": size * (0.8 if len(SAMPLE_WORDS[i]) > 7 else 1.0), "textfx": slot_config(i),
                    "end": seconds, "span": dict(paint)})
    return out
