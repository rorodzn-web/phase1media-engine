"""The client's text animations on the custom captions (HQ Brand kit "Text animations", 2026-12-28).

HQ sends up to 10 ids (`caption_options.animations`, this video's turn first). One video uses the first PER_VIDEO of
them that suit its words; they take turns over the big words, and on the placements without big words over the key
words in the running line. Everything else (font, colour, place, layer, sound) stays the caption system's.

What decides whether an animation suits a word:
- the face stays clear: animations that spread far above or below the word (measured on a test card, REACH) are only
  used behind the head;
- the word stays inside the frame: animations that make it wider (WIDER) shrink it, or are skipped;
- it fits the time the word is on screen: each slot gets its own speed (fit_in / fit_hold / fit_out);
- it never shows something that wasn't said: strike_swap and word_cycle need extra words, circle_text a phrase, so
  they aren't offered; count_up only plays on numbers, count_in never on them."""
from __future__ import annotations

import re

from ..graphics.textfx import TEXT_FX, textfx
from . import kit

NOT_OFFERED = {"strike_swap", "word_cycle", "circle_text"}
OFFERED = [i for i in TEXT_FX if i not in NOT_OFFERED]
MAX_PICKS = 10
PER_VIDEO = 3

# Reach above / below the middle of the word in font sizes (capitals are +-0.36), measured 2026-12-28 on TextFxLab;
# only what goes past 0.55 up or 0.66 down. The last six fill much of the frame.
REACH = {"bounce_drop": (2.2, 0.8), "blur_bounce": (1.9, 0.6), "outline_echo": (1.2, 1.2), "explode_in": (1.6, 1.6),
         "gravity_fall": (0.4, 2.0), "split_reveal": (0.75, 0.8), "letter_shuffle": (0.8, 0.8), "stretch": (0.65, 0.45),
         "frame_draw": (0.7, 0.7), "scale_punch": (1.0, 1.0), "zoom_shake": (1.2, 1.2), "zoom_into": (9.0, 9.0),
         "ticker_tape": (0.5, 1.6), "parallax_layers": (1.0, 1.0), "kinetic_stack": (2.5, 2.5)}
BEHIND_ONLY = set(REACH)
FRONT_ONLY = {"count_in"}        # its 3-2-1 sits in the middle of the word: behind the head nobody would see it
# would run through the small setup words that sit on a big word
NO_SETUP = {"outline_echo", "frame_draw", "kinetic_stack", "split_line_open"}
# key words inside a running line: nothing that reaches the words next to them
INLINE = {"typewriter", "typewriter_fast", "mask_rise", "blur_focus", "highlight_swipe", "light_sweep", "fade_up",
          "marker_highlight", "scramble", "letter_flip", "sine_wave", "rise", "pop_in", "mask_slide", "color_sweep",
          "jelly", "word_stagger"}
# these replace the plain word, so no other entrance may show it first
FROM_START = {"liquid_fill", "weight_shift", "gradient_flow"}
VARIABLE = {"Montserrat", "League Spartan", "Inter", "Manrope", "Space Grotesk", "Bodoni Moda", "Cormorant Garamond",
            "Playfair Display", "JetBrains Mono", "Caveat"}
MIN_SHRINK = {"behind": 0.68, "front": 0.78}
# Reach above / below the middle while the word is up, with a hair of air: lines of small words often sit right there
TALL = {"letter_wave": 0.53, "sine_wave": 0.54, "highlight_swipe": 0.54, "marker_highlight": 0.57, "decode_marker": 0.62,
        "brush_stroke": 0.68, "split_line_open": 0.53, "hand_jitter": 0.48, "outline_extrude": 0.48, "count_in": 0.6}
# these climb in from below: no line of small words may already be there
CLIMB = {"mask_rise": 0.63, "rise": 0.63}


def _wider(i: str, n: int) -> float:
    """Extra width (font sizes, both sides together) while the word is being read."""
    return {"tracking_expand": 0.45 * max(n - 1, 0), "frame_draw": 0.92, "brush_stroke": 1.3, "split_line_open": 0.5,
            "marker_highlight": 0.32, "decode_marker": 0.3, "highlight_swipe": 0.2, "hand_jitter": 0.1,
            "letter_wave": 0.1, "sine_wave": 0.1, "outline_extrude": 0.08, "extrude_3d": 0.08}.get(i, 0.0)


def check_animations(v) -> list[str]:
    """The client's picks: known ids, each once, at most MAX_PICKS."""
    if v is None:
        return []
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ValueError("animations must be a list of ids")
    bad = [x for x in v if x not in OFFERED]
    if bad:
        raise KeyError(f"unknown text animation '{bad[0]}'")
    v = list(dict.fromkeys(v))
    if len(v) > MAX_PICKS:
        raise ValueError(f"animations: at most {MAX_PICKS}")
    return v


def job(i: str) -> str:
    return TEXT_FX[i]["job"]


def _native(i: str, n: int = 5) -> float:
    """Seconds at the reference pace; typing takes longer for longer words."""
    f = {"typewriter": 6 * n, "typewriter_fast": 1.55 * n + 2}.get(i, 0)
    return max(TEXT_FX[i]["frames"], f) / 30.0


def _speed(i: str, target: float, most: float, n: int = 5) -> float | None:
    s = max(1.0, _native(i, n) / max(target, 1e-6))
    return round(s, 3) if s <= most else None


def fit_in(i: str, dur: float, share: float = 0.42, n: int = 5) -> float | None:
    """Speed at which the word has come in early enough to be read; None = the word is too short for it."""
    return _speed(i, min(0.75, share * dur), 3.0, n)


def fit_hold(i: str, room: float) -> float | None:
    if not TEXT_FX[i]["frames"]:                      # a loop
        return 1.0 if room >= 0.45 else None
    return _speed(i, 0.65 * room, 3.0)


def fit_out(i: str, dur: float) -> float | None:
    return _speed(i, min(1.0, 0.48 * dur), 4.5)


class Word:
    """What a big word (or a key word in a line) allows."""

    def __init__(self, e: dict, kind: str, setup: bool, room: float = 9.0, under: float = 9.0):
        self.e, self.kind, self.setup = e, kind, setup
        self.room = room                    # free height above / below the middle of the word, in its font sizes
        self.under = under                  # free height below it while it comes in
        self.span = e["props"]["spans"][0]
        self.text = self.span["text"].strip()
        self.dur = e["end"] - e["start"]
        self.front = e.get("layer") != "behind_subject"
        self.n = len(re.sub(r"\s", "", self.text))

    def shrink(self, i: str) -> float:
        """How much smaller the word has to be so that it stays inside the frame with animation `i`."""
        extra, tall = _wider(i, self.n), 1.0
        if self.kind == "big" and i in TALL:
            tall = min(1.0, self.room / TALL[i])
        if not extra:
            return tall
        s = self.span
        wide = kit.text_w(s["text"], s["size"], s.get("font", kit.MICRO_F), int(s.get("weight") or 700)) + extra * s["size"]
        room = 2 * (min(self.e["x"], 1 - self.e["x"]) - 0.025)
        return min(tall, room / wide)

    def suits(self, i: str) -> bool:
        if self.kind == "key":
            if i not in INLINE:
                return False
        else:
            if self.front and i in BEHIND_ONLY or not self.front and i in FRONT_ONLY:
                return False
            if self.setup and i in NO_SETUP:
                return False
            if self.shrink(i) < MIN_SHRINK["front" if self.front else "behind"]:
                return False
            if self.under < CLIMB.get(i, 0):
                return False
        digits = any(c.isdigit() for c in self.text)
        if i == "count_up" and not digits or i == "count_in" and digits:
            return False
        if i == "kinetic_stack" and self.n > 8 or i == "letter_shuffle" and self.n < 3:
            return False
        if i == "weight_shift" and self.span.get("font") not in VARIABLE:
            return False
        return self.plan(i, None) is not None

    def plan(self, i: str, entrance: str | None) -> dict | None:
        """Slots and speeds for this word led by `i`, with `entrance` before a hold or an exit when there is time."""
        j, d = job(i), self.dur
        if j == "in":
            s = fit_in(i, d, n=self.n)
            return s and {"in": i, "in_speed": s}
        if j == "hold":
            if i in FROM_START:
                s = fit_hold(i, 0.9 * d)
                return s and {"hold": i, "hold_speed": s}
            if entrance:
                s = fit_in(entrance, d, 0.3, self.n)
                h = s and fit_hold(i, d - _native(entrance, self.n) / s - 0.1)
                if h:
                    return {"in": entrance, "in_speed": s, "hold": i, "hold_speed": h}
            h = fit_hold(i, d - 0.2)
            return h and {"hold": i, "hold_speed": h}
        if (self.e.get("exit") or {}).get("preset", "none") == "none":      # stays up until the cut: it doesn't leave
            return None
        o = fit_out(i, d)
        if o is None:
            return None
        if entrance:
            s = fit_in(entrance, d, 0.3, self.n)
            if s and _native(entrance, self.n) / s + _native(i) / o <= 0.85 * d:
                return {"in": entrance, "in_speed": s, "out": i, "out_speed": o}
        return {"out": i, "out_speed": o}


def _flat(span: dict) -> str:
    g = span.get("gradient")
    stops = g.get("colors") if isinstance(g, dict) else g
    return str(stops[(len(stops) - 1) // 2] if stops else span.get("color") or kit.WHITE)[:7]


def second_colour(own: str, others: list[str], lum) -> str:
    """The second colour of an animation: the first of the brand's colours that stands apart from the word's own,
    otherwise white."""
    def apart(c: str) -> bool:
        a, b = sorted((lum(own), lum(c)))
        far = sum(abs(int(own[k:k + 2], 16) - int(c[k:k + 2], 16)) for k in (1, 3, 5))
        return (b + 0.05) / (a + 0.05) >= 1.5 or far >= 210
    return next((c for c in others if apart(c)), kit.WHITE)


def _room(e: dict, els: list[dict], aspect: float, coming_in: bool = False) -> float:
    """Free height from the middle of big word `e` to the nearest line of small words, in font sizes of `e`. Small
    words that sit on the word itself don't count: that is the layout's own look. `coming_in`: only what is below it
    in its first 0.6 s."""
    end = min(e["end"], e["start"] + 0.6) if coming_in else e["end"]
    size, best = e["props"]["spans"][0]["size"] * aspect, 9.0
    for o in els:
        if o is e or o.get("type", "text") != "text" or not (o["start"] < end and o["end"] > e["start"]) \
                or coming_in and o["y"] < e["y"]:
            continue
        gap = (abs(o["y"] - e["y"]) - 0.4 * (o["props"]["spans"][0].get("size") or 0) * aspect) / size
        if 0.38 <= gap < best:
            best = gap
    return best


def apply(ctx, els: list[dict], opts, lum) -> list[str]:
    """Give the words marked `_fx` ("big" | "key") their animations; returns the animations this video uses. The
    marks are always removed."""
    marked = [(e, e.pop("_fx")) for e in els if "_fx" in e]
    if not opts.animations or not marked:
        return []
    marked.sort(key=lambda m: m[0]["start"])
    big = [m for m in marked if m[1] == "big"] or marked
    setups = [e for e in els if e.get("_cap") == "pay" and not any(e is b for b, _ in big)]
    aspect = ctx.width / ctx.height
    words = [Word(e, k, any(s["start"] < e["end"] and s["end"] > e["start"] for s in setups), _room(e, els, aspect),
                  _room(e, els, aspect, True)) for e, k in big]
    picks = [i for i in opts.animations if any(w.suits(i) for w in words)][:PER_VIDEO]
    if not picks:
        ctx.notes.append("None of the chosen text animations suits this video's words; they move the usual way.")
        return []
    base = [c for c in (opts.brand_colors or [])] + [_flat({"gradient": opts.paint_now()["grad"],
                                                            "color": opts.paint_now()["color"]})]
    turn, used = 0, []
    for w in words:
        lead = next((picks[(turn + k) % len(picks)] for k in range(len(picks))
                     if w.suits(picks[(turn + k) % len(picks)])), None)
        if lead is None:
            continue
        turn = picks.index(lead) + 1
        ent = next((i for i in picks if job(i) == "in" and w.suits(i)), None)
        if ent and _wider(ent, w.n) > 0:                       # an entrance that changes the word's width leads alone
            ent = None
        cfg = w.plan(lead, ent)
        own = _flat(w.span)
        accent = second_colour(own, base, lum)
        f = w.shrink(lead)
        if f < 1:
            w.span["size"] = round(w.span["size"] * f, 4)
        if lead == "gradient_flow" and not w.span.get("gradient"):
            w.span["gradient"] = {"colors": [own, accent], "angle": 90}
        speeds = {k: v for k, v in cfg.items() if k.endswith("_speed")}
        w.e["props"]["textfx"] = {**textfx(cfg.get("in"), cfg.get("hold"), cfg.get("out"), accent=accent,
                                           ink="#111111" if lum(accent) > 0.2 else "#FFFFFF"), **speeds}
        if cfg.get("in") or lead in FROM_START:
            w.e["enter"] = dict(kit.NONE)
        if cfg.get("out"):
            w.e["exit"] = dict(kit.NONE)
        used += [x for x in (cfg.get("in"), cfg.get("hold"), cfg.get("out")) if x and x not in used]
    return used
