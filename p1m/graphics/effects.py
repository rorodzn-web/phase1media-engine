"""Reusable motion-graphics effects = parameterised builders over the primitives (text, shape, line, arc, counter,
bar, chart, media, icon, fx, group). Each returns a list of Element dicts (usually one; some effects place parts
on different layers, e.g. hero text behind the subject + connective words in front).

Times: `start`/`end` are timeline seconds. Coordinates: fractions of the frame. Text sizes: fractions of frame width.
Every effect has registry metadata in META (generated into effects/registry.json) - the AI editor must read it.
Effects never invent content: every text/number/media comes from the caller (i.e. from the dialogue / owner media)."""
from __future__ import annotations

from typing import Any, Callable

from .tokens import COLORS, FONTS, SHADOW_SOFT, grad


def M(preset: str, duration: float = 0.45, delay: float = 0.0, easing: str = "out_cubic", unit: str = "element",
      stagger: float = 0.0, blur: float = 0.0, distance: float = 0.04, motion_blur: bool = False) -> dict:
    return {"preset": preset, "duration": duration, "delay": delay, "easing": easing, "unit": unit,
            "stagger": stagger, "blur": blur, "distance": distance, "motion_blur": motion_blur}


def el(id: str, type: str, start: float, end: float, reason: str, **kw) -> dict:
    d = {"id": id, "type": type, "start": round(start, 3), "end": round(end, 3), "reason": reason}
    d.update({k: v for k, v in kw.items() if v is not None})
    return d


def font(token: str, **over) -> dict:
    f = dict(FONTS[token])
    f.update(over)
    return f


# ================================================================== typography
def editorial_stack(start, end, lines: list[dict], x=0.5, y=0.3, layer="foreground", align="center",
                    stagger=0.07, reason="editorial typography composition", **_):
    """Mixed-font lockup. lines: [{text, style: token (hero_serif, hero_italic, hero_sans, light, bold_italic, ...),
    size, gradient|color, dx, dy, tracking, case}] - one line per entry; use `spans` inside a line for mixed runs."""
    spans = []
    for i, ln in enumerate(lines):
        runs = ln.get("spans") or [ln]
        for j, r in enumerate(runs):
            st = font(r.get("style", "light"))
            sp = {**st, "text": r["text"], "size": r.get("size", 0.07), "break": i > 0 and j == 0,
                  "shadow": r.get("shadow", SHADOW_SOFT)}
            for k in ("color", "dx", "dy", "tracking", "case", "rotate", "texture", "glow", "italic", "weight"):
                if k in r:
                    sp[k] = r[k]
            if "gradient" in r:
                sp["gradient"] = grad(r["gradient"])
            spans.append(sp)
    return [el("stack", "text", start, end, reason, layer=layer, x=x, y=y,
               props={"spans": spans, "align": align, "line_height": 0.92},
               enter=M("rise", 0.5, easing="silk", unit="word", stagger=stagger, blur=14, distance=0.025),
               exit=M("blur", 0.3, easing="in_cubic", unit="element"))]


def text_behind_subject(start, end, text: str, style="hero_serif", size=0.24, gradient=None, color=None, y=0.24,
                        x=0.5, glow=None, front: list[dict] | None = None, front_position="above", fit_width=0.92,
                        case=None, reason="hero keyword behind the presenter for depth", **_):
    """Oversized hero word on the behind_subject layer (needs a subject mask; falls back to foreground automatically
    if the mask is flagged). `front`: optional connective lines drawn IN FRONT (editorial_stack lines), placed
    'above' the hero by default - below it usually lands on the face (the hero sits behind the head)."""
    sp = {**font(style), "text": text, "size": size}
    if gradient:
        sp["gradient"] = grad(gradient)
    if color:
        sp["color"] = color
    if glow:
        sp["glow"] = glow
    if case:
        sp["case"] = case
    out = [el("behind", "text", start, end, reason, layer="behind_subject", x=x, y=y,
              props={"spans": [sp], "fit_width": fit_width},
              enter=M("rise", 0.55, easing="silk", unit="char", stagger=0.025, blur=18, distance=0.02),
              exit=M("blur", 0.3, easing="in_cubic"))]
    if front:
        fy = y - size * 0.5 if front_position == "above" else y + size * 0.42
        out += editorial_stack(start + 0.15, end, front, x=x, y=fy, layer="foreground",
                               reason="connective words in front of the presenter")
    return out


def gradient_text(start, end, text: str, gradient="lavender", style="hero_italic", size=0.16, texture=None, x=0.5,
                  y=0.3, layer="foreground", glow=None, reason="gradient keyword", **_):
    sp = {**font(style), "text": text, "size": size, "gradient": grad(gradient), "shadow": SHADOW_SOFT}
    if texture:
        sp["texture"] = texture
    if glow:
        sp["glow"] = glow
    return [el("grad", "text", start, end, reason, layer=layer, x=x, y=y, props={"spans": [sp]},
               enter=M("wipe_right", 0.6, easing="out_expo", blur=10), exit=M("fade", 0.25))]


def keyword_reveal(start, end, text: str, style="hero_sans", gradient=None, color="#FFFFFF", x=0.5, y=0.3,
                   layer="foreground", fit_width=0.9, reason="oversized keyword reveal", **_):
    sp = {**font(style), "text": text, "size": 0.3, "case": "upper", "tracking": -0.02, "shadow": SHADOW_SOFT}
    if gradient:
        sp["gradient"] = grad(gradient)
    else:
        sp["color"] = color
    return [el("kw", "text", start, end, reason, layer=layer, x=x, y=y, props={"spans": [sp], "fit_width": fit_width},
               enter=M("wipe_up", 0.42, easing="out_expo", blur=6), exit=M("zoom_through", 0.35, easing="in_expo"))]


def kinetic_words(start, end, words: list[str], style="bold_italic", size=0.09, x=0.5, y=0.45, spread=0.12,
                  layer="foreground", color="#FFFFFF", reason="kinetic word layout", **_):
    """Staggered diagonal layout, one word per line, each offset and swung in on its own beat."""
    n = len(words)
    spans = []
    for i, w in enumerate(words):
        f = (i / max(1, n - 1)) - 0.5
        spans.append({**font(style), "text": w, "size": size, "color": color, "break": i > 0,
                      "dx": round(f * spread * 2, 4), "rotate": round(-4 + 8 * (i % 2), 1), "shadow": SHADOW_SOFT})
    return [el("kin", "text", start, end, reason, layer=layer, x=x, y=y, props={"spans": spans, "line_height": 1.0},
               enter=M("swing", 0.45, easing="overshoot", unit="word", stagger=0.12, distance=0.03),
               exit=M("blur", 0.3, unit="word", stagger=0.04))]

def word_morph(start, end, words: list, times: list | None = None, x=0.5, y=0.3, size=0.16, style="kinetic_black",
               color="#FFFFFF", gradient=None, duration=0.55, easing="spring", glow=None, layer="foreground",
               enter=None, exit=None, reason="spring morph between spoken keywords", **_):
    """One word that MORPHS into the next (P4, spring morph): shared letters spring to their new positions,
    the others drop out / pop in. `words` are spoken keywords (from the dialogue); `times` = timeline seconds
    when each word appears (default: evenly spread from start). Use a vertical gradient (angle 180) - each letter
    is painted separately, so a left->right gradient restarts per letter."""
    f = font(style)
    ts = times or [start + i * (end - start) / max(1, len(words)) for i in range(len(words))]
    sp = {**f, "text": words[0], "size": size}
    if gradient:
        sp["gradient"] = grad(gradient)
    else:
        sp["color"] = color
    if glow:
        sp["glow"] = glow
    return [el("morph", "text", start, end, reason, layer=layer, x=x, y=y,
               props={"spans": [sp], "morph_words": [{"t": round(t - start, 3), "text": w} for t, w in zip(ts, words)],
                      "morph_duration": duration, "morph_easing": easing},
               enter=enter or M("pop", 0.3, easing="out_back"), exit=exit or M("blur", 0.2, easing="in_cubic", blur=12))]



def underline(start, end, x0=0.25, x1=0.75, y=0.4, color="#FFFFFF", width=8, glow=None, layer="foreground",
              reason="underline a key word", **_):
    return [el("ul", "line", start, end, reason, layer=layer, x=x0, y=y, anchor=(0, 0),
               props={"points": [[0, 0], [x1 - x0, 0]]}, style={"color": color, "width": width, "glow": glow},
               enter=M("draw", 0.45, easing="out_expo"), exit=M("draw", 0.3, easing="in_cubic"))]


def strike_through(start, end, x0=0.2, x1=0.8, y=0.25, color="#E5322D", width=10, layer="foreground",
                   reason="strike through a phrase the speaker negates", **_):
    return [el("strike", "line", start, end, reason, layer=layer, x=x0, y=y, anchor=(0, 0),
               props={"points": [[0, 0], [x1 - x0, 0]]}, style={"color": color, "width": width, "cap": "butt"},
               enter=M("draw", 0.35, delay=0.25, easing="in_out_cubic"), exit=M("draw", 0.3, easing="in_cubic"))]


def stretch_text(start, end, text: str, style="hero_sans", size=0.14, color="#FFFFFF", x=0.5, y=0.3,
                 layer="foreground", weight_from=300, weight_to=900, reason="text stretch / weight morph", **_):
    f = font(style)
    sp = {**f, "text": text, "size": size, "color": color, "case": "upper", "shadow": SHADOW_SOFT,
          "morph": {"weight": [weight_from, weight_to], "tracking": [0.25, -0.02], "duration": 0.8, "easing": "out_expo"}}
    return [el("stretch", "text", start, end, reason, layer=layer, x=x, y=y, props={"spans": [sp]},
               enter=M("stretch", 0.6, easing="out_expo"), exit=M("blur", 0.25))]


def colorized_difference(start, end, text: str, gradient="sunset_deep", size=0.26, x=0.48, y=0.585,
                         style="kinetic_black", fit_width=0.58, tracking=-0.02, line_height=1.25, enter=None,
                         exit=None, keyframes=None, lift=0.22, glow=0.18, glow_blur=22, layer="foreground", z=3,
                         sfx=None, reason="hero word in front with a colorized-difference texture (recipe C)", **_):
    """Owner-approved 'recipe C' (Premium Reel, 2026-11-26): the same word stacked five times - white `difference`
    -> gradient `color` (hue + saturation) -> gradient `soft-light` -> gradient `screen` at `lift` (keeps letter
    ends coloured over bright walls) -> blurred gradient `screen` glow at `glow`. The plate shows through as
    texture while the gradient's colour holds. Keep fit_width narrow (~0.58) so the word sits on the subject's
    torso: over a near-white wall difference goes dark. Motion blur is forced off on the stack (CameraMotionBlur
    isolates blend modes). Light/glow sources go ABOVE the stack or behind the subject, never under it."""
    g = grad(gradient)
    f = font(style)

    def sp(**kw):
        d = {"text": text, "font": f["font"], "weight": f["weight"], "size": size, "tracking": tracking}
        if f.get("italic"):
            d["italic"] = True
        d.update(kw)
        return d

    def no_mb(m):
        return m if (m is None or m.get("preset") == "none") else {**m, "motion_blur": False}

    common = dict(layer=layer, x=x, y=y, enter=no_mb(enter) or M("blur", 0.22, easing="out_expo", blur=16),
                  exit=no_mb(exit) or M("blur", 0.14, easing="in_cubic", blur=14), keyframes=keyframes)

    def props(spans):
        return {"spans": spans, "align": "center", "line_height": line_height, "fit_width": fit_width}
    return [
        el("diff", "text", start, end, reason + " [C 1/5: white, difference]", z=z, sfx=sfx,
           props=props([sp(color="#FFFFFF")]), style={"blend": "difference"}, **common),
        el("color", "text", start, end, "C 2/5: gradient, color (hue + saturation)", z=z + 1,
           props=props([sp(gradient=g)]), style={"blend": "color"}, **common),
        el("soft", "text", start, end, "C 3/5: gradient, soft-light (brightens, keeps the colour clean)", z=z + 2,
           props=props([sp(gradient=g)]), style={"blend": "soft-light"}, **common),
        el("lift", "text", start, end, "C 4/5: gradient, screen lift (letter ends stay coloured on bright walls)",
           z=z + 2, opacity=lift, props=props([sp(gradient=g)]), style={"blend": "screen"}, **common),
        el("glow", "text", start, end, "C 5/5: blurred gradient copy, screen glow over the stack", z=z + 3,
           opacity=glow, props=props([sp(gradient=g)]), style={"blend": "screen", "blur": glow_blur}, **common),
    ]



# ================================================================== data graphics
def counter_pill(start, end, value_to: float, value_from: float = 0, icon="users", label: str | None = None,
                 x=0.3, y=0.45, prefix="", suffix="", decimals=0, layer="foreground",
                 reason="animated count of a number the speaker says", **_):
    """Dark pill with an icon and a counting number (e.g. follower count). Optional label beside it."""
    kids = [
        el("bg", "shape", 0, end - start, "pill background", x=0.5, y=0.5, width=1, height=1,
           props={"kind": "pill"}, style={"fill": "rgba(24,22,28,0.82)", "shadow": {"y": 16, "blur": 40, "color": "rgba(0,0,0,0.45)"},
                                           "stroke": {"width": 1.5, "color": "rgba(255,255,255,0.12)"}},
           enter=M("grow", 0.45, easing="out_expo")),
        el("icon", "icon", 0.15, end - start, "icon", x=0.2, y=0.5, props={"name": icon},
           style={"color": "#8FB3FF", "fill": "#8FB3FF", "size": 0.055, "stroke_width": 0.5}, enter=M("pop", 0.35, easing="overshoot")),
        el("num", "counter", 0.2, end - start, "count", x=0.6, y=0.5,
           props={"from": value_from, "to": value_to, "decimals": decimals, "prefix": prefix, "suffix": suffix,
                  "duration": 1.6, "easing": "out_expo"},
           style={**font("regular", weight=500), "size": 0.075, "color": "#FFFFFF"}, enter=M("fade", 0.2)),
    ]
    out = [el("pill", "group", start, end, reason, layer=layer, x=x, y=y, width=0.42, height=0.095, children=kids,
              exit=M("blur", 0.3, easing="in_cubic"))]
    if label:
        out.append(el("label", "text", start + 0.5, end, "counter label", layer=layer, x=x + 0.38, y=y,
                       props={"spans": [{**font("bold_italic", weight=500), "text": label, "size": 0.075, "color": "#FFFFFF",
                                         "shadow": SHADOW_SOFT}]},
                       enter=M("blur", 0.35, easing="silk"), exit=M("blur", 0.3)))
    return out


def neon_arc(start, end, progress=0.8, color="#FF4FD8", x=0.5, y=0.3, radius=0.34, thickness=16, start_angle=-100,
             sweep=200, layer="behind_subject", track=None, reason="neon progress arc behind the presenter", **_):
    return [el("arc", "arc", start, end, reason, layer=layer, x=x, y=y, track=track,
               props={"radius": radius, "thickness": thickness, "start": start_angle, "sweep": sweep,
                      "progress": [0, progress], "duration": 1.4, "easing": "out_expo", "knob": True},
               style={"color": color, "glow": {"color": color, "blur": 18}},
               enter=M("fade", 0.3), exit=M("blur", 0.35))]


def stat_bar(start, end, value: float, label_format="{v}%", max_value=100, x=0.5, y=0.6, width=0.62, height=0.032,
             gradient=None, glow=True, layer="foreground", reason="animated statistic bar", **_):
    return [el("bar", "bar", start, end, reason, layer=layer, x=x, y=y, width=width, height=height,
               props={"value": [0, min(1.0, value / max_value)], "label_format": label_format, "max_value": max_value,
                      "duration": 1.2, "easing": "out_expo"},
               style={"gradient": grad(gradient) if gradient else ["#FF5FCF", "#FFA6EC"],
                      "glow": {"color": "#FF4FD8", "blur": 18} if glow else None},
               enter=M("wipe_right", 0.35, easing="out_cubic"), exit=M("fade", 0.3))]


def bar_chart(start, end, values: list[float], labels: list[str] | None = None, x=0.5, y=0.55, width=0.7, height=0.25,
              gradient="lavender", layer="foreground", reason="animated chart of spoken figures", **_):
    return [el("chart", "chart", start, end, reason, layer=layer, x=x, y=y, width=width, height=height,
               props={"kind": "bar", "values": values, "labels": labels, "stagger": 0.1, "duration": 0.7},
               style={"gradient": grad(gradient)}, enter=M("fade", 0.2), exit=M("fade", 0.3))]


def stat_card(start, end, value: float, label: str, prefix="", suffix="", decimals=0, x=0.5, y=0.6,
              layer="foreground", reason="floating statistic card", **_):
    kids = [
        el("card", "shape", 0, end - start, "glass card", x=0.5, y=0.5, width=1, height=1, props={"kind": "rounded", "radius": 40},
           style={"glass": {"blur": 26, "tint": "rgba(255,255,255,0.16)"}, "shadow": {"y": 24, "blur": 60, "color": "rgba(0,0,0,0.3)"}}),
        el("num", "counter", 0.1, end - start, "value", x=0.5, y=0.42,
           props={"from": 0, "to": value, "prefix": prefix, "suffix": suffix, "decimals": decimals, "duration": 1.3},
           style={**font("numeric"), "size": 0.1, "gradient": grad("white_silk")}),
        el("lbl", "text", 0.3, end - start, "label", x=0.5, y=0.76,
           props={"spans": [{**font("light"), "text": label, "size": 0.038, "color": "#FFFFFF"}]}, enter=M("fade", 0.3)),
    ]
    return [el("statcard", "group", start, end, reason, layer=layer, x=x, y=y, width=0.56, height=0.16, children=kids,
               idle={"float_y": 0.004, "period": 4.0}, enter=M("rise", 0.5, easing="silk", blur=12),
               exit=M("blur", 0.3))]


def percentage(start, end, value: float, x=0.5, y=0.2, layer="behind_subject", gradient="neon", size=0.26,
               reason="large percentage the speaker states", **_):
    return [el("pct", "counter", start, end, reason, layer=layer, x=x, y=y,
               props={"from": 0, "to": value, "suffix": "%", "duration": 1.1, "easing": "out_expo"},
               style={**font("numeric", weight=900), "size": size, "gradient": grad(gradient),
                      "glow": {"color": "#FF4FD8", "blur": 22}},
               enter=M("scale", 0.4, easing="out_back"), exit=M("blur", 0.3))]


def price_display(start, end, price: float, label="Listed at", x=0.5, y=0.62, millions=True, layer="foreground",
                  reason="price the speaker states", **_):
    to, dec, suf = (price / 1e6, 1 if price % 1e6 else 0, "M") if millions and price >= 1e6 else (price, 0, "")
    return stat_card(start, end, to, label, prefix="$", suffix=suf, decimals=dec, x=x, y=y, layer=layer, reason=reason)


def property_stats(start, end, beds: float | None = None, baths: float | None = None, sqft: float | None = None,
                   x=0.5, y=0.72, layer="foreground", reason="property facts the speaker lists", **_):
    items = [(n, lbl, ic) for n, lbl, ic in ((beds, "Beds", "bed"), (baths, "Baths", "bath"), (sqft, "Sq Ft", "area"))
             if n is not None]
    kids = []
    for i, (n, lbl, ic) in enumerate(items):
        cx = (i + 0.5) / len(items)
        d = 0.15 * i
        kids += [
            el(f"i{i}", "icon", d, end - start, f"{lbl} icon", x=cx, y=0.3, props={"name": ic},
               style={"color": "#FFFFFF", "size": 0.06}, enter=M("draw", 0.6, delay=0, easing="out_cubic")),
            el(f"n{i}", "counter", d + 0.1, end - start, f"{lbl} value", x=cx, y=0.62,
               props={"from": 0, "to": n, "duration": 1.0, "decimals": 0 if float(n).is_integer() else 1},
               style={**font("numeric", weight=700), "size": 0.055, "color": "#FFFFFF"}, enter=M("fade", 0.2)),
            el(f"l{i}", "text", d + 0.2, end - start, f"{lbl} label", x=cx, y=0.9,
               props={"spans": [{**font("light"), "text": lbl.upper(), "size": 0.024, "tracking": 0.18, "color": "#FFFFFF"}]},
               enter=M("fade", 0.3)),
        ]
    kids.insert(0, el("bg", "shape", 0, end - start, "glass strip", x=0.5, y=0.55, width=1, height=1.1,
                      props={"kind": "rounded", "radius": 34}, style={"glass": {"blur": 22, "tint": "rgba(20,18,24,0.35)"}}))
    return [el("pstats", "group", start, end, reason, layer=layer, x=x, y=y, width=0.8, height=0.13, children=kids,
               enter=M("rise", 0.45, easing="silk", blur=10), exit=M("blur", 0.3))]


# ================================================================== media graphics
def floating_card(start, end, src: str, kind="video", x=0.75, y=0.5, w=0.34, h=0.24, rotate=4, tilt=-14,
                  start_from=0.0, layer="foreground", depth_float=0.006, reason="floating media card", **_):
    """Rounded card with owner media, tilted in 3D (perspective) and floating gently."""
    return [el("card", "media", start, end, reason, layer=layer, x=x, y=y, width=w, height=h, rotation=rotate,
               rotate_y=tilt, perspective=1400, props={"src": src, "kind": kind, "start_from": start_from, "radius": 34},
               style={"shadow": {"y": 30, "blur": 70, "color": "rgba(0,0,0,0.5)"}, "sheen": True},
               idle={"float_y": depth_float, "period": 4.5, "rotate": 1.2},
               enter=M("scale", 0.55, easing="overshoot", blur=14), exit=M("blur", 0.3, easing="in_cubic"))]


def card_stack(start, end, srcs: list[dict], layer="foreground", reason="stack of floating media cards", **_):
    """srcs: [{src, kind, start_from}] - fanned around the presenter, staggered in, different depths."""
    slots = [(0.18, 0.62, -8, 16), (0.82, 0.6, 7, -16), (0.5, 0.78, -2, 0), (0.2, 0.3, 6, 14), (0.8, 0.28, -6, -12)]
    out = []
    for i, s in enumerate(srcs[:len(slots)]):
        x, y, rot, tilt = slots[i]
        scale = 1.0 if i == 2 else 0.85
        out += [dict(e, id=f"c{i}", z=i) for e in floating_card(start + 0.12 * i, end, s["src"], s.get("kind", "video"),
                x=x, y=y, w=0.34 * scale, h=0.24 * scale, rotate=rot, tilt=tilt, start_from=s.get("start_from", 0),
                layer=layer, depth_float=0.004 + 0.003 * i, reason=reason)]
    return out


def pip(start, end, src: str, kind="video", corner="top_right", w=0.36, h=0.26, start_from=0.0, layer="overlay",
        reason="picture-in-picture B-roll", **_):
    pos = {"top_right": (0.76, 0.2), "top_left": (0.24, 0.2), "bottom_right": (0.76, 0.66), "bottom_left": (0.24, 0.66)}[corner]
    return [el("pip", "media", start, end, reason, layer=layer, x=pos[0], y=pos[1], width=w, height=h,
               props={"src": src, "kind": kind, "start_from": start_from, "radius": 28},
               style={"stroke": {"width": 3, "color": "rgba(255,255,255,0.85)"}, "shadow": {"y": 20, "blur": 50}},
               enter=M("slide_left", 0.45, easing="out_expo", distance=0.08), exit=M("slide_right", 0.35, easing="in_cubic"))]


def parallax_cards(start, end, srcs: list[dict], layer="background", reason="parallax depth composition", **_):
    """Cards at three depths drifting at different speeds inside a perspective group that slowly rotates."""
    depths = [(0.15, 0.25, 0.55, 0.3), (0.85, 0.35, 0.8, 0.6), (0.3, 0.7, 1.0, 1.0), (0.75, 0.75, 0.7, 0.45)]
    kids = []
    dur = end - start
    for i, s in enumerate(srcs[:len(depths)]):
        x, y, sc, speed = depths[i]
        kids.append(el(f"p{i}", "media", 0.1 * i, dur, "parallax card", x=x, y=y, width=0.36 * sc, height=0.26 * sc,
                       rotate_y=-18 + 12 * i, props={"src": s["src"], "kind": s.get("kind", "image"),
                                                    "start_from": s.get("start_from", 0), "radius": 30},
                       style={"shadow": {"y": 26, "blur": 60}, "blur": 0 if sc >= 0.8 else 3 * (1 - sc) * 3},
                       keyframes=[{"t": 0, "x": x + 0.05 * speed}, {"t": dur, "x": x - 0.05 * speed, "easing": "linear"}],
                       enter=M("scale", 0.5, easing="silk", blur=10)))
    return [el("parallax", "group", start, end, reason, layer=layer, x=0.5, y=0.5, width=1, height=1, perspective=1600,
               keyframes=[{"t": 0, "rotate_y": 8}, {"t": dur, "rotate_y": -8, "easing": "in_out_sine"}], children=kids,
               exit=M("fade", 0.4))]


def background_wall(start, end, srcs: list[dict], cols=3, layer="background", reason="media wall behind presenter", **_):
    """Grid of owner images/clips filling the background (presenter stays in front via the subject mask)."""
    kids = []
    rows = (len(srcs) + cols - 1) // cols
    for i, s in enumerate(srcs):
        r, cidx = divmod(i, cols)
        kids.append(el(f"w{i}", "media", 0.04 * i, end - start, "wall tile", x=(cidx + 0.5) / cols, y=(r + 0.5) / rows,
                       width=1 / cols * 0.94, height=1 / rows * 0.94,
                       props={"src": s["src"], "kind": s.get("kind", "image"), "start_from": s.get("start_from", 0), "radius": 18},
                       style={"shadow": None}, enter=M("scale", 0.4, easing="out_back")))
    return [el("wall", "group", start, end, reason, layer=layer, x=0.5, y=0.5, width=1, height=1, children=kids,
               exit=M("fade", 0.3))]


# ================================================================== real estate
def tracked_label(start, end, text: str, sub: str | None = None, target="face", offset=(0.0, -0.12),
                  leader=True, layer="foreground", reason="label that follows a feature in the shot", **_):
    """Label attached to a tracked target ('point:<id>' for a property feature, or 'face'/'subject')."""
    spans = [{**font("hero_sans", weight=700), "text": text, "size": 0.04, "color": "#FFFFFF", "case": "upper", "tracking": 0.08}]
    if sub:
        spans.append({**font("light"), "text": sub, "size": 0.028, "color": "#FFFFFF", "break": True})
    kids = [
        el("box", "shape", 0, end - start, "label box", x=0.5, y=0.5, width=1, height=1, props={"kind": "rounded", "radius": 22},
           style={"glass": {"blur": 18, "tint": "rgba(15,14,20,0.45)"}, "shadow": {"y": 12, "blur": 30}}, enter=M("grow", 0.4, easing="out_expo")),
        el("txt", "text", 0.15, end - start, "label text", x=0.5, y=0.5, props={"spans": spans, "line_height": 1.15},
           enter=M("fade", 0.3)),
    ]
    out = [el("label", "group", start, end, reason, layer=layer, x=0.5, y=0.5, width=0.42, height=0.075 if sub else 0.05,
              track={"target": target, "offset": list(offset), "smoothing": 0.6}, children=kids, exit=M("blur", 0.3))]
    if leader:
        out.append(el("leader", "line", start, end, "leader line to the feature", layer=layer, x=0.5, y=0.5,
                      track={"target": target, "offset": [0, 0], "smoothing": 0.6},
                      props={"points": [[0, 0], [offset[0] * 1.0, offset[1] * 16 / 9 * 0.62]], "dot_end": False},
                      style={"color": "#FFFFFF", "width": 3}, enter=M("draw", 0.35, easing="out_cubic"), exit=M("fade", 0.2)))
    return out


def location_label(start, end, place: str, sub: str | None = None, x=0.5, y=0.16, layer="foreground",
                   reason="where we are", **_):
    spans = [{**font("hero_serif"), "text": place, "size": 0.085, "color": "#FFFFFF", "shadow": SHADOW_SOFT}]
    if sub:
        spans.append({**font("light"), "text": sub.upper(), "size": 0.026, "tracking": 0.3, "color": "#FFFFFF",
                      "break": True, "shadow": SHADOW_SOFT})
    return [
        el("pin", "icon", start, end, "location pin", layer=layer, x=x, y=y - 0.055, props={"name": "pin"},
           style={"color": "#FFFFFF", "size": 0.05}, enter=M("draw", 0.5)),
        el("loc", "text", start + 0.15, end, reason, layer=layer, x=x, y=y, props={"spans": spans},
           enter=M("rise", 0.5, easing="silk", unit="word", stagger=0.06, blur=10), exit=M("blur", 0.3)),
    ]


def lower_third(start, end, name: str, title: str, brand="#74468E", y=0.72, layer="foreground",
                reason="identify the speaker", **_):
    kids = [
        el("bar", "shape", 0, end - start, "brand bar", x=0.02, y=0.5, anchor=(0, 0.5), width=0.012, height=0.9,
           props={"kind": "rect"}, style={"fill": brand}, enter=M("wipe_up", 0.35, easing="out_expo")),
        el("name", "text", 0.12, end - start, "name", x=0.06, y=0.32, anchor=(0, 0.5),
           props={"spans": [{**font("hero_serif"), "text": name, "size": 0.07, "color": "#FFFFFF", "shadow": SHADOW_SOFT}], "align": "left"},
           enter=M("slide_left", 0.45, easing="out_expo", distance=0.03)),
        el("title", "text", 0.22, end - start, "title", x=0.06, y=0.76, anchor=(0, 0.5),
           props={"spans": [{**font("light"), "text": title.upper(), "size": 0.026, "tracking": 0.24, "color": "#FFFFFF",
                             "shadow": SHADOW_SOFT}], "align": "left"},
           enter=M("fade", 0.4)),
    ]
    return [el("l3", "group", start, end, reason, layer=layer, x=0.08, y=y, anchor=(0, 0.5), width=0.84, height=0.09,
               children=kids, exit=M("slide_left", 0.35, easing="in_cubic", distance=0.03))]


def feature_callout(start, end, text: str, point=(0.5, 0.5), label_at=(0.7, 0.35), icon: str | None = None,
                    target: str | None = None, layer="foreground", reason="call out a property feature", **_):
    """Leader line from a feature point to a label. With `target` ('point:<id>'), the point is motion-tracked."""
    dx, dy = label_at[0] - point[0], label_at[1] - point[1]
    track = {"target": target, "offset": [0, 0], "smoothing": 0.6} if target else None
    out = [
        el("dot", "shape", start, end, "feature dot", layer=layer, x=point[0], y=point[1], width=0.022, height=0.022 * 9 / 16,
           track=track, props={"kind": "circle"}, style={"fill": "#FFFFFF", "glow": {"color": "#FFFFFF", "blur": 14}},
           enter=M("pop", 0.3, easing="overshoot")),
        el("lead", "line", start + 0.1, end, "leader", layer=layer, x=point[0], y=point[1], track=track,
           props={"points": [[0, 0], [dx, dy * 16 / 9]]}, style={"color": "#FFFFFF", "width": 3},
           enter=M("draw", 0.45, easing="out_cubic")),
    ]
    spans = [{**font("hero_sans", weight=700), "text": text, "size": 0.034, "color": "#FFFFFF", "case": "upper", "tracking": 0.08,
              "shadow": SHADOW_SOFT}]
    lab = el("lab", "text", start + 0.45, end, reason, layer=layer, x=label_at[0], y=label_at[1], anchor=(0.5, 1.0),
             props={"spans": spans}, enter=M("rise", 0.4, easing="silk", blur=8), exit=M("blur", 0.3))
    if target:
        lab["track"] = {"target": target, "offset": [dx, dy], "smoothing": 0.6}
    out.append(lab)
    if icon:
        out.append(el("ic", "icon", start + 0.4, end, "feature icon", layer=layer, x=label_at[0], y=label_at[1] - 0.05,
                      props={"name": icon}, style={"color": "#FFFFFF", "size": 0.045}, enter=M("draw", 0.4)))
    return out


# ================================================================== visual effects
def light_sweep(start, end, x=0.5, y=0.5, w=1.0, h=1.0, angle=105, layer="overlay", reason="light sweep accent", **_):
    return [el("sweep", "fx", start, end, reason, layer=layer, x=x, y=y, width=w, height=h,
               props={"kind": "light_sweep", "duration": min(1.0, end - start), "angle": angle}, style={"blend": "screen"})]


def anamorphic_flare(start, end, x=0.7, y=0.24, color="#FF2A1A", core="#FF6A2A", hot="#FFB27A",
                     band_height=0.065, rays=36, ray_len=0.22, grow=0.9, star_delay=0.35, drift=0.05,
                     intensity=1.0, alpha=0.8, bloom=0.045, blend="screen", layer="behind_subject", z=1, seed=7,
                     reason="anamorphic light behind the hero word (owner ref 'With Thanksgiving')", **_):
    """Lens-flare light behind a hero word, measured from the owner's reference (Video-32959 @ 39.3 s): a soft
    red->orange horizontal band ~5 % H tall centred on the word that GROWS outward from a hot spot to the frame
    edges (~0.9 s), a thin bright core streak, a hot-spot bloom and a starburst of thin tapered rays (mostly up/down)
    that draws out ~0.35 s after the word lands. During the hold the hot spot drifts left -> right by `drift` (W)
    and the light breathes. Rendered by the compositor's `anamorphic_flare` fx (remotion/src/elements/Graphics.tsx).
    `blend`: screen for mid/dark backgrounds (reference); on near-white walls screen is invisible - use normal with
    a lower alpha. Default layer behind_subject keeps it off the presenter. Never put it UNDER a
    colorized_difference stack (muddy colour)."""
    import random
    rng = random.Random(seed)
    # ray_len (W): rays must reach well past the word (reference: ~2x the text height beyond the letters) -
    # scale it with the hero size. Fine (1.5-3.5 px), many, a fan mostly up/down like the reference.
    ray_list = []
    for i in range(rays):
        up = i % 3 != 2                       # reference: more rays above the word than below
        ray_list.append({"a": round((90 if up else 270) + rng.uniform(-55, 55), 1),
                         "len": round(ray_len * rng.uniform(0.4, 1.0), 4), "w": round(rng.uniform(1.5, 3.5), 1),
                         "o": round(rng.uniform(0.45, 0.9), 2), "d": round(i * 0.006, 3)})
    streaks = [{"dy": round(rng.uniform(-0.45, 0.45), 3), "h": round(rng.uniform(0.03, 0.07), 3),
                "rx": round(rng.uniform(0.55, 1.0), 3), "o": round(rng.uniform(0.35, 0.7), 2)} for _ in range(6)]
    return [el("flare", "fx", start, end, reason, layer=layer, z=z, x=0.5, y=0.5, width=1, height=1,
               props={"kind": "anamorphic_flare", "x": x, "y": y, "color": color, "core": core, "hot": hot,
                      "band_height": band_height, "grow": grow, "star_delay": star_delay, "drift": drift,
                      "intensity": intensity, "alpha": alpha, "bloom": bloom, "rays": ray_list,
                      "streaks": streaks},
               style={"blend": blend}, enter=M("fade", 0.12), exit=M("fade", 0.22, easing="in_cubic"))]


def glow_orb(start, end, color="rgba(255,79,216,0.55)", x=0.5, y=0.3, radius=0.35, layer="behind_subject",
             reason="soft glow behind the presenter", **_):
    return [el("orb", "fx", start, end, reason, layer=layer, x=x, y=y, props={"kind": "glow", "radius": radius, "pulse": True},
               style={"color": color}, enter=M("fade", 0.6), exit=M("fade", 0.5))]


def gradient_wash(start, end, colors=None, opacity=0.3, layer="overlay", reason="colour wash for mood", **_):
    return [el("wash", "fx", start, end, reason, layer=layer, x=0.5, y=0.5, width=1, height=1,
               props={"kind": "gradient_wash", "opacity": opacity, "rotate_speed": 12},
               style={"colors": colors or ["#8768B0", "#FF5FCF", "#A8FEFC"]}, enter=M("fade", 0.6), exit=M("fade", 0.6))]


def flash(start, end, layer="overlay", reason="light flash on a beat / transition", **_):
    return [el("flash", "fx", start, end, reason, layer=layer, x=0.5, y=0.5, width=1, height=1,
               props={"kind": "flash", "at": 0.0, "duration": min(0.35, end - start)})]


def vignette(start, end, strength=0.5, layer="overlay", reason="focus the eye", **_):
    return [el("vig", "fx", start, end, reason, layer=layer, x=0.5, y=0.5, width=1, height=1,
               props={"kind": "vignette", "strength": strength}, enter=M("fade", 0.5))]


def grain(start, end, opacity=0.1, layer="overlay", reason="filmic texture", **_):
    return [el("grain", "fx", start, end, reason, layer=layer, x=0.5, y=0.5, width=1, height=1,
               props={"kind": "grain", "opacity": opacity})]


def depth_blur(start, end, focus=0.45, blur=10, layer="background", reason="simulated depth of field", **_):
    return [el("dof", "fx", start, end, reason, layer=layer, x=0.5, y=0.5, width=1, height=1,
               props={"kind": "depth_blur", "focus": focus, "blur": blur}, enter=M("fade", 0.4), exit=M("fade", 0.4))]


# ================================================================== UI listicles (Premium Reel, V9 / board)
_HW = 16 / 9  # frame H / W (vertical 9:16): converts heights (fractions of H) into widths (fractions of W)


def _text_w(text: str, family: str, weight: int, size: float) -> float:
    """Rendered width of `text` as a fraction of frame width (size = fraction of frame width), from the real font
    metrics when the font is installed, else a conservative estimate."""
    try:
        from ..captions.fonts import _pil_font, resolve
        f = resolve(family, weight, False)
        if f:
            pil = _pil_font(f["path"], 200, weight if f["variable"] else None)
            return pil.getlength(text) / 200 * size
    except Exception:  # noqa: BLE001 - measuring is best-effort; the estimate below is safe
        pass
    return len(text) * size * 0.6


def neon_pill_list(end, items: list[dict], start=None, height=0.05, label_size=0.034, fill="#080808",
                   border="#FF35BE", border_width=2.5, glow="#D600FF", label_color="#FFFFFF", font_family="Inter",
                   weight=700, build=0.5, exit_stagger=0.0, layer="foreground",
                   reason="list items the speaker names, built as neon pills", **_):
    """One neon pill per item: items [{text, start, x, y}] (start = the item's spoken word; x/y = pill centre in
    the free space around the subject). Build per pill over `build` s: thin ring -> filled dark dot -> capsule
    stretching out horizontally -> label wipes in. The whole group leaves together at `end` with the reverse build
    (label -> capsule shrinks to a dot -> dot out); `exit_stagger` (<= 0.05) spreads the exits within ~0.1 s."""
    if not items:
        raise ValueError("neon_pill_list needs at least one item")
    st = build / 3.0
    out = []
    for i, it in enumerate(items):
        s0 = it.get("start", start if start is not None else None)
        if s0 is None:
            raise ValueError(f"neon_pill_list item {i} has no start (tie it to the spoken word)")
        e0 = it.get("end", end) - exit_stagger * (len(items) - 1 - i)
        dur = e0 - s0
        if dur < build * 2:
            raise ValueError(f"neon_pill_list item {i} '{it['text']}' is on screen {dur:.2f} s (< 2 x build)")
        pad = height * _HW * 0.62
        pw = round(_text_w(it["text"], font_family, weight, label_size) + 2 * pad, 4)
        dot = round(height * _HW / pw, 4)  # dot diameter as a fraction of the pill width
        edge = {"width": border_width, "color": border}
        halo = {"color": glow, "blur": 12}
        kids = [
            el(f"p{i}_ring", "shape", 0, dur, "build 1: thin neon ring", x=0.5, y=0.5, width=dot, height=1, z=0,
               props={"kind": "circle"}, style={"fill": "rgba(30,30,34,0.28)", "stroke": edge, "glow": halo},
               enter=M("pop", min(0.12, st), easing="out_back"), exit=M("pop", st, easing="in_cubic")),
            el(f"p{i}_dot", "shape", 0.6 * st, dur, "build 2: ring fills to a dark dot", x=0.5, y=0.5, width=dot, height=1,
               z=1, props={"kind": "circle"}, style={"fill": fill, "stroke": edge, "glow": halo},
               enter=M("fade", 0.4 * st, easing="out_cubic"), exit=M("pop", st, easing="in_cubic")),
            el(f"p{i}_capsule", "shape", st, dur, "build 3: dot stretches into a capsule", x=0.5, y=0.5, width=1, height=1,
               z=2, props={"kind": "pill"}, style={"fill": fill, "stroke": edge, "glow": halo},
               enter=M("grow", st, easing="out_cubic"), exit=M("grow", st, delay=st, easing="in_cubic")),
            el(f"p{i}_label", "text", 2 * st, dur, "build 4: label", x=0.5, y=0.5, z=3,
               props={"spans": [{"font": font_family, "weight": weight, "text": it["text"], "size": label_size,
                                 "color": label_color}]},
               enter=M("wipe_right", st, easing="out_cubic", blur=6), exit=M("fade", 0.8 * st, delay=2 * st)),
        ]
        out.append(el(f"pill{i}", "group", s0, e0, it.get("reason", reason), layer=layer, x=it["x"], y=it["y"],
                      width=pw, height=height, children=kids))
    return out


def glass_notification(start, end, name: str, body: str, avatar: str | None = None, avatar_kind="image",
                       avatar_start_from=0.0, x=0.5, y=0.32, width=0.70, height=0.065, drift=-0.04,
                       tint="rgba(54,63,63,0.62)", blur=26, max_chars=40, font_family="Inter", layer="foreground",
                       reason="the tip as a phone notification in the speaker's own words", **_):
    """iOS-style frosted banner: avatar (owner media; an initial tile when none is given) + bold name + one-line
    body (the creator's own words, truncated with an ellipsis after `max_chars`). Pops from a small pill to full
    width in ~0.2 s (Dynamic-Island style), drifts slowly sideways (`drift` x over its life), collapses to exit."""
    dur = end - start
    if dur < 0.6:
        raise ValueError("glass_notification needs at least 0.6 s on screen")
    text = body
    if len(body) > max_chars:  # cut on a word boundary, like iOS
        cut = body[: max_chars - 1]
        text = (cut.rsplit(" ", 1)[0] if " " in cut else cut).rstrip(" ,.;:") + "…"
    a_h = 0.70  # avatar height as a fraction of the banner
    a_w = round(a_h * height * _HW / width, 4)
    pad = round((1 - a_h) / 2 * height * _HW / width, 4)  # same inset on the left as top/bottom
    c0 = 0.12  # content appears once the banner has popped open
    kids = [
        el("bg", "shape", 0, dur, "frosted banner", x=0.5, y=0.5, width=1, height=1, z=0, props={"kind": "pill"},
           style={"glass": {"blur": blur, "tint": tint, "saturate": 1.5},
                  "stroke": {"width": 1.2, "color": "rgba(255,255,255,0.16)"},
                  "shadow": {"y": 14, "blur": 40, "color": "rgba(0,0,0,0.22)"}},
           enter=M("grow", 0.2, easing="out_back"), exit=M("grow", 0.22, easing="in_cubic")),
    ]
    if avatar:
        kids.append(el("avatar", "media", c0, dur, "sender avatar (owner media)", x=pad + a_w / 2, y=0.5, width=a_w,
                       height=a_h, z=1, props={"src": avatar, "kind": avatar_kind, "start_from": avatar_start_from,
                                               "radius": 22, "fit": "cover"},
                       style={"shadow": {"y": 0, "blur": 0, "color": "rgba(0,0,0,0)"}},
                       enter=M("fade", 0.12), exit=M("fade", 0.1, delay=0.12)))
    else:
        kids += [
            el("avatar", "shape", c0, dur, "sender initial tile", x=pad + a_w / 2, y=0.5, width=a_w, height=a_h, z=1,
               props={"kind": "rounded", "radius": 22}, style={"gradient": ["#8E8E96", "#5A5A62"]},
               enter=M("fade", 0.12), exit=M("fade", 0.1, delay=0.12)),
            el("initial", "text", c0, dur, "sender initial", x=pad + a_w / 2, y=0.5, z=2,
               props={"spans": [{"font": font_family, "weight": 600, "text": name[:1].upper(), "size": 0.036,
                                 "color": "#FFFFFF"}]},
               enter=M("fade", 0.12), exit=M("fade", 0.1, delay=0.12)),
        ]
    kids.append(el("text", "text", c0, dur, "name + body", x=2 * pad + a_w + 0.02, y=0.5, anchor=(0, 0.5), z=3,
                   props={"align": "left", "line_height": 1.28, "spans": [
                       {"font": font_family, "weight": 650, "text": name, "size": 0.0295, "color": "#FFFFFF"},
                       {"font": font_family, "weight": 400, "text": text, "size": 0.0275,
                        "color": "rgba(255,255,255,0.92)", "break": True}]},
                   enter=M("fade", 0.12), exit=M("fade", 0.1, delay=0.12)))
    return [el("notif", "group", start, end, reason, layer=layer, x=x, y=y, width=width, height=height, children=kids,
               keyframes=[{"t": 0, "x": x}, {"t": dur, "x": round(x + drift, 4), "easing": "linear"}])]


# ================================================================== depth / compositing (Premium Reel, V6 / V9)
def hologram_ghost(start, end, src: str, kind="image", x=0.75, y=0.28, w=0.34, h=0.3, opacity=0.8,
                   scan_period=0.0047, duty=0.62, line_duty=0.3, fade_bottom=0.15, build=0.33, out=0.33, cols=12,
                   start_from=0.0, fit="contain", track=None, seed=None, layer="background",
                   reason="the person the speaker refers to, as a scan-line hologram on the wall", **_):
    """Owner-supplied cut-out (transparent PNG or clip of a person) composited on a wall region as a hologram:
    ~80 % opacity, horizontal scan lines (period `scan_period` x H), the bottom `fade_bottom` fading to lines only.
    Builds in as a pixel-block mosaic over `build` s (on the pronoun) and disintegrates in blocks over `out` s at
    the clause end. Layer background (presenter in front via the mask) or behind_subject; `track` world-locks it."""
    if layer not in ("background", "behind_subject", "foreground"):
        raise ValueError("hologram_ghost layer must be background, behind_subject or foreground")
    if (end - start) < build + out:
        raise ValueError("hologram_ghost is shorter than its build + disintegration")
    return [el("ghost", "media", start, end, reason, layer=layer, x=x, y=y, width=w, height=h, opacity=opacity,
               track=track,
               props={"src": src, "kind": kind, "start_from": start_from, "fit": fit, "radius": 0,
                      "position": "50% 100%",  # bottom-aligned so the bottom fade lands on the cut-out's crop edge
                      "mosaic": {"in": build, "out": out, "cols": cols, "seed": seed}},
               style={"shadow": {"y": 0, "blur": 0, "color": "rgba(0,0,0,0)"},
                      "scanlines": {"period": scan_period, "duty": duty, "line_duty": line_duty,
                                    "fade_bottom": fade_bottom}})]


def countdown_screen(start, end, seconds: int = 30, corners: list | None = None, targets: list[str] | None = None,
                     w=0.36, h=0.13, hold=0.0, ring_color="#F0B0C0", track_color="rgba(255,255,255,0.16)",
                     digit_color="#FFFFFF", screen_fill="#050506", sublabel: str | None = None, smoothing=0.3,
                     font_family="Inter", layer="foreground",
                     reason="visible countdown proving the time promise the speaker makes", **_):
    """Timer composited onto a screen in the shot (laptop / phone / TV): black screen, big white mm:ss digits and a
    thin pale-rose ring that depletes. Counts down one digit per real second from `seconds` (after `hold` s) and
    reaches 00:00 at start + hold + seconds. Screen quad: `corners` [[x,y] TL, TR, BR, BL] (output-normalised) and/or
    `targets` ['point:<id>' x4] from `p1m track-point` on the four screen corners (tracked through punch-ins)."""
    if not corners and not targets:
        raise ValueError("countdown_screen needs the screen quad: corners and/or targets")
    if corners:
        tl_, tr, br, bl = corners
        dist = lambda a, b, sx, sy: (((a[0] - b[0]) * sx) ** 2 + ((a[1] - b[1]) * sy) ** 2) ** 0.5  # noqa: E731
        w = round((dist(tl_, tr, 1, _HW) + dist(bl, br, 1, _HW)) / 2, 4)        # fractions of W
        h = round((dist(tl_, bl, 1 / _HW, 1) + dist(tr, br, 1 / _HW, 1)) / 2, 4)  # fractions of H
        cx, cy = sum(p[0] for p in corners) / 4, sum(p[1] for p in corners) / 4
    else:
        cx, cy = 0.5, 0.5
    dur = end - start
    m = min(w, h * _HW)            # the box's short side, fraction of W
    r = round(0.36 * m, 4)         # ring radius (fraction of W, as the arc primitive expects)
    th = max(1.6, r * 1080 * 0.028)
    tick = {"delay": hold, "duration": float(seconds), "easing": "linear"}
    kids = [
        el("screen", "shape", 0, dur, "screen replacement", x=0.5, y=0.5, width=1, height=1, z=0,
           props={"kind": "rect"}, style={"fill": screen_fill}),
        el("ring", "arc", 0, dur, "depleting ring", x=0.5, y=0.5, z=1,
           props={"radius": r, "thickness": th, "start": 0, "sweep": 359.9, "progress": [1, 0], "knob": False,
                  "track": track_color, **tick}, style={"color": ring_color}),
        el("digits", "counter", 0, dur, "mm:ss, one digit per real second", x=0.5, y=0.5, z=2,
           props={"from": seconds, "to": 0, "format": "mm:ss", "rounding": "ceil", **tick},
           style={"font": font_family, "weight": 600, "size": round(0.5 * r, 4), "color": digit_color,
                  "tracking": -0.01}),
    ]
    if sublabel:
        kids.append(el("sub", "text", 0, dur, "timer sublabel", x=0.5, y=0.5 + r * 0.55 / (h * _HW), z=3,
                       props={"spans": [{"font": font_family, "weight": 500, "text": sublabel, "size": round(0.11 * r, 4),
                                         "color": "rgba(255,255,255,0.75)"}]}))
    quad = {"corners": corners, "targets": targets, "smoothing": smoothing}
    return [el("timer", "group", start, end, reason, layer=layer, x=round(cx, 4), y=round(cy, 4), width=w, height=h,
               quad=quad, children=kids, enter=M("fade", 0.12), exit=M("fade", 0.2))]


# ================================================================== registry metadata
SFX_SOFT = ["whoosh", "shimmer"]
META: dict[str, dict[str, Any]] = {
    "editorial_stack": dict(name="Editorial typography composition", category="typography", fn=editorial_stack,
        description="Mixed-font lockup (serif hero + light/italic connective lines), words rise in with blur, staggered.",
        use_cases=["hook statements", "key claims", "brand phrases"], avoid=["running captions (use the caption track)", "more than ~8 words"],
        default_animation="rise + blur, word stagger 0.07 s, silk easing; exit blur 0.3 s", sfx=["whoosh"], masking="none",
        performance="cheap (DOM text)", example={"start": 0.2, "end": 3.0, "lines": [{"text": "successful", "style": "hero_italic", "size": 0.16, "gradient": "rose"},
            {"text": "real estate", "style": "hero_serif", "size": 0.13, "color": "#FFFFFF"},
            {"spans": [{"text": "agent", "style": "hero_serif", "size": 0.17, "gradient": "lavender"}, {"text": " in 2027,", "style": "bold_italic", "size": 0.05}]}]}),
    "text_behind_subject": dict(name="Text behind subject", category="typography", fn=text_behind_subject,
        description="Oversized hero word on the behind_subject layer; the presenter occludes it via the SAM 2 matte.",
        use_cases=["the single most important word of a hook", "location / brand names"],
        avoid=["fast camera whips", "subjects that leave frame", "when the mask is flagged (auto fallback to foreground)"],
        default_animation="char rise + blur, stagger 0.025 s; exit blur", sfx=["whoosh"], masking="required (behind_subject layer)",
        performance="SAM 2 on the needed range only (~4-6 fps, cached) + RGBA subject frames", example={"start": 0.3, "end": 3.2, "text": "LUXURY", "style": "hero_sans", "gradient": "lavender"}),
    "colorized_difference": dict(name="Colorized difference hero (recipe C)", category="typography", fn=colorized_difference,
        description="Big bold word IN FRONT of the subject, textured by the plate: white difference + gradient color + "
                    "soft-light + 22 % screen lift + soft screen glow (owner-approved Premium Reel 'recipe C').",
        use_cases=["the big bold front words of a Premium Reel (one per beat, on the subject's torso)",
                   "orange (sunset_deep) / blue (electric_deep) hero pairs"],
        avoid=["over near-white walls or skies (difference goes dark) - keep fit_width ~0.58 on the torso",
               "light/glow layers underneath the stack (muddy colour) - put them above or behind the subject",
               "camera motion blur on the stack (it drops the blend)", "more than one front word at a time"],
        default_animation="blur in 0.22 s out_expo / blur out 0.14 s; pass enter/exit/keyframes for the word's own move",
        sfx=["whoosh", "impact"], masking="none (pairs with behind_subject heroes for depth)",
        performance="5 DOM text layers with CSS blends (cheap)",
        example={"start": 1.0, "end": 2.4, "text": "dialed.", "gradient": "sunset_deep", "size": 0.34}),
    "word_morph": dict(name="Spring word morph", category="typography", fn=word_morph,
        description="One keyword morphs into the next: shared letters spring to new positions, others drop out / pop in.",
        use_cases=["lists of spoken keywords (buy -> sell -> invest)", "before/after word pairs", "counting words"],
        avoid=["long phrases (one word at a time)", "left->right gradients (painted per letter)", "invented words"],
        default_animation="pop in; spring morph 0.55 s per change; blur out", sfx=["click", "whoosh"],
        masking="none", performance="cheap (per-letter DOM)",
        example={"start": 0.2, "end": 3.0, "words": ["tuned", "dialed"], "times": [0.2, 1.6]}),
    "gradient_text": dict(name="Gradient typography", category="typography", fn=gradient_text,
        description="Vertical/angled gradient fill with optional texture (shine, foil, metal, noise) and glow.",
        use_cases=["accent words", "brand colour words"], avoid=["long sentences", "low-contrast backgrounds without shadow"],
        default_animation="wipe right 0.6 s out_expo + blur", sfx=["shimmer"], masking="none", performance="cheap",
        example={"start": 0.2, "end": 2.5, "text": "investment", "gradient": "teal", "texture": "shine"}),
    "keyword_reveal": dict(name="Oversized keyword reveal", category="typography", fn=keyword_reveal,
        description="Huge single word fitted to the frame width, wipe-up reveal, zoom-through exit.",
        use_cases=["one-word punchlines", "chapter titles"], avoid=["more than one word", "every sentence"],
        default_animation="wipe up 0.42 s; exit zoom-through", sfx=["impact", "whoosh"], masking="none", performance="cheap",
        example={"start": 0.2, "end": 1.8, "text": "SOLD"}),
    "kinetic_words": dict(name="Kinetic typography", category="typography", fn=kinetic_words,
        description="Words on staggered diagonal positions swinging in on their own beats (overshoot easing).",
        use_cases=["rhythmic short phrases ('to / back / it up.')"], avoid=["long phrases", "serious/legal statements"],
        default_animation="swing + overshoot, word stagger 0.12 s", sfx=["pop", "click"], masking="none", performance="cheap",
        example={"start": 0.2, "end": 2.2, "words": ["to", "back", "it up."]}),
    "underline": dict(name="Animated underline", category="typography", fn=underline,
        description="Line drawn under a word (draw-on, draw-off).", use_cases=["emphasise a word already on screen"],
        avoid=["under running captions"], default_animation="draw 0.45 s out_expo", sfx=["click"], masking="none", performance="cheap",
        example={"start": 0.4, "end": 2.0, "x0": 0.3, "x1": 0.7, "y": 0.42}),
    "strike_through": dict(name="Strike-through", category="typography", fn=strike_through,
        description="Red line drawn across a phrase the speaker negates ('IS NOT'), retracts on exit.",
        use_cases=["negations, myths"], avoid=["anything that should stay readable as true"], default_animation="draw 0.35 s after 0.25 s",
        sfx=["click"], masking="none", performance="cheap", example={"start": 0.2, "end": 2.0, "y": 0.25}),
    "stretch_text": dict(name="Text stretch / morph", category="typography", fn=stretch_text,
        description="Squash-stretch entrance while weight and tracking morph (variable fonts).",
        use_cases=["energetic emphasis"], avoid=["luxury/calm edits"], default_animation="stretch 0.6 s + weight 300->900",
        sfx=["whoosh"], masking="none", performance="cheap (variable font)", example={"start": 0.2, "end": 2.0, "text": "GROW"}),
    "counter_pill": dict(name="Social follower counter", category="data", fn=counter_pill,
        description="Dark pill growing from a dot with an icon and a counting number; optional italic label.",
        use_cases=["follower / view / client counts the speaker states"], avoid=["numbers not spoken or not verified"],
        default_animation="pill grow 0.45 s, count 1.6 s out_expo", sfx=["pop", "digital"], masking="none", performance="cheap",
        example={"start": 0.3, "end": 3.5, "value_to": 6000, "label": "followers"}),
    "neon_arc": dict(name="Neon progress arc", category="data", fn=neon_arc,
        description="Glowing circular progress arc with a knob, usually behind the presenter's head.",
        use_cases=["growth / progress talk", "with a counter"], avoid=["without a number or goal to represent"],
        default_animation="arc progress 1.4 s out_expo", sfx=["shimmer", "riser"], masking="recommended (behind_subject)",
        performance="cheap (SVG + drop-shadow)", example={"start": 0.2, "end": 3.5, "progress": 0.85, "y": 0.3}),
    "stat_bar": dict(name="Animated statistic bar", category="data", fn=stat_bar,
        description="Glowing bar filling to a value with a moving % label.", use_cases=["percentages, comparisons"],
        avoid=["invented figures"], default_animation="fill 1.2 s out_expo", sfx=["riser", "digital"], masking="none",
        performance="cheap", example={"start": 0.2, "end": 3.0, "value": 74}),
    "bar_chart": dict(name="Animated chart", category="data", fn=bar_chart, description="Bars grow staggered with labels.",
        use_cases=["2-6 spoken figures"], avoid=["unlabelled or invented data"], default_animation="grow 0.7 s, stagger 0.1 s",
        sfx=["digital"], masking="none", performance="cheap", example={"start": 0.2, "end": 3.0, "values": [212, 403], "labels": ["without", "with"]}),
    "stat_card": dict(name="Floating statistics card", category="data", fn=stat_card,
        description="Glass card with a counting number and a label, floating gently.", use_cases=["single strong figure"],
        avoid=["more than one figure per card"], default_animation="rise + blur, count 1.3 s", sfx=["whoosh", "digital"],
        masking="none", performance="glass = backdrop blur (moderate)", example={"start": 0.2, "end": 3.0, "value": 5, "suffix": "M+", "label": "monthly reach"}),
    "percentage": dict(name="Animated percentage", category="data", fn=percentage,
        description="Huge neon-gradient percentage counting up, behind the presenter by default.",
        use_cases=["one spoken percentage"], avoid=["several numbers at once"], default_animation="scale in + count 1.1 s",
        sfx=["riser", "impact"], masking="recommended", performance="cheap", example={"start": 0.2, "end": 2.5, "value": 73}),
    "price_display": dict(name="Property price display", category="real_estate", fn=price_display,
        description="Glass card with the listing price counting up ($1.2M).", use_cases=["price the speaker states"],
        avoid=["prices not in the dialogue or listing data"], default_animation="rise + count", sfx=["digital", "shimmer"],
        masking="none", performance="moderate (glass)", example={"start": 0.2, "end": 3.0, "price": 1200000}),
    "property_stats": dict(name="Bed / bath / square-footage stats", category="real_estate", fn=property_stats,
        description="Glass strip with drawn icons and counting values for beds, baths, sq ft.",
        use_cases=["listing facts the speaker lists"], avoid=["facts not stated / not verified"],
        default_animation="icons draw, values count, 0.15 s stagger", sfx=["click", "digital"], masking="none",
        performance="moderate (glass)", example={"start": 0.2, "end": 3.5, "beds": 4, "baths": 3, "sqft": 3000}),
    "floating_card": dict(name="Floating media card", category="media", fn=floating_card,
        description="Rounded image/video card with 3D tilt, soft shadow, sheen and gentle float.",
        use_cases=["show supplied work / B-roll while the speaker talks about it"], avoid=["stock or invented footage"],
        default_animation="scale in with overshoot + blur", sfx=["whoosh"], masking="none",
        performance="video cards decode extra streams (OffthreadVideo)", example={"start": 0.2, "end": 3.0, "src": "<owner media>"}),
    "card_stack": dict(name="Stacked / fanned media cards", category="media", fn=card_stack,
        description="Up to five floating cards fanned around the presenter, staggered, at different depths.",
        use_cases=["'and grow' / portfolio moments"], avoid=["fewer than 2 real media items"], default_animation="staggered scale-in 0.12 s",
        sfx=["whoosh"], masking="optional (cards behind presenter need behind_subject layer)", performance="one decode per video card",
        example={"start": 0.2, "end": 3.0, "srcs": [{"src": "<owner media>"}]}),
    "pip": dict(name="Picture-in-picture", category="media", fn=pip, description="Bordered rounded B-roll window in a corner.",
        use_cases=["show what the speaker references"], avoid=["covering the face", "bottom safe zone"],
        default_animation="slide in from the side", sfx=["whoosh"], masking="none", performance="one video decode",
        example={"start": 0.2, "end": 3.0, "src": "<owner media>"}),
    "parallax_cards": dict(name="Parallax / simulated 3D depth", category="media", fn=parallax_cards,
        description="Cards at three depths drifting at different speeds inside a slowly rotating perspective group; far cards blurred.",
        use_cases=["background energy behind a presenter", "portfolio montage"], avoid=["busy footage backgrounds"],
        default_animation="scale in; continuous drift + rotateY", sfx=[], masking="recommended (background layer)",
        performance="moderate", example={"start": 0.2, "end": 4.0, "srcs": [{"src": "<owner media>"}]}),
    "background_wall": dict(name="Media wall background", category="media", fn=background_wall,
        description="Grid of owner images/clips replacing the background; presenter stays in front via the mask.",
        use_cases=["'I sold several from Instagram' style moments"], avoid=["without real owner media", "when the mask is flagged"],
        default_animation="tiles scale in, staggered", sfx=["whoosh"], masking="required (background layer)",
        performance="one decode per video tile", example={"start": 0.2, "end": 3.0, "srcs": [{"src": "<owner media>"}]}),
    "tracked_label": dict(name="Motion-tracked label", category="real_estate", fn=tracked_label,
        description="Glass label + leader line attached to a tracked target (feature point or presenter).",
        use_cases=["name a feature that moves in shot", "identify a person"], avoid=["untracked / unverified features"],
        default_animation="box grows, text fades, leader draws", sfx=["click"], masking="none",
        performance="needs a track (p1m track-point / analysis)", example={"start": 0.2, "end": 3.0, "text": "Chef's kitchen", "target": "face"}),
    "location_label": dict(name="Animated location label", category="real_estate", fn=location_label,
        description="Pin icon drawn on + serif place name + tracked-out sublabel.", use_cases=["establishing shots"],
        avoid=["unverified locations"], default_animation="pin draws; words rise", sfx=["whoosh"], masking="none",
        performance="cheap", example={"start": 0.2, "end": 3.0, "place": "Mooresville", "sub": "North Carolina"}),
    "lower_third": dict(name="Branded lower third", category="real_estate", fn=lower_third,
        description="Brand bar wipes up, serif name slides in, tracked-out title fades.", use_cases=["introduce the agent"],
        avoid=["the bottom ~22 % on vertical platforms (default y=0.72 sits inside the Reels safe area)"],
        default_animation="bar wipe, name slide 0.45 s", sfx=["whoosh"], masking="none", performance="cheap",
        example={"start": 0.2, "end": 3.0, "name": "Jane Doe", "title": "Realtor"}),
    "feature_callout": dict(name="Property feature callout", category="real_estate", fn=feature_callout,
        description="Glowing dot on the feature, drawn leader line, label; motion-tracked with target='point:<id>'.",
        use_cases=["a feature the speaker names"], avoid=["features not visible", "guessing positions"],
        default_animation="dot pops, leader draws, label rises", sfx=["click", "pop"], masking="none", performance="cheap (+ point track)",
        example={"start": 0.2, "end": 3.0, "text": "Quartz island", "point": [0.5, 0.6], "label_at": [0.7, 0.4]}),
    "neon_pill_list": dict(name="Neon pill listicle", category="ui", fn=neon_pill_list,
        description="One neon pill per spoken list item (fill #080808, 2-3 px #FF35BE border, #D600FF glow, white bold "
                    "label): ring -> dark dot -> capsule -> label over 0.5 s; the group leaves together with the reverse build.",
        use_cases=["2-4 list items the speaker names (plan / strategy / execution)", "zig-zag around the head or a column beside the subject"],
        avoid=["more than ~4 pills at once", "labels longer than ~3 words", "covering the face", "items not said in the dialogue"],
        default_animation="per item: ring pop 0.1 s, dot fill, capsule grow 0.17 s, label wipe; exit reverse ~0.5 s, all pills together",
        sfx=["pop", "click"], masking="none", performance="cheap (DOM shapes + text)",
        example={"end": 4.5, "items": [{"text": "Marketing Plan", "start": 0.3, "x": 0.27, "y": 0.4},
                                       {"text": "Strategy", "start": 1.6, "x": 0.74, "y": 0.58}]}),
    "glass_notification": dict(name="Glass iOS notification", category="ui", fn=glass_notification,
        description="Frosted iOS-style banner (~0.70 W x 0.065 H, pill radius, backdrop blur) with avatar, bold name and the "
                    "creator's own words; pops open Dynamic-Island style, drifts, collapses to exit.",
        use_cases=["one tip per notification in a listicle", "a quote / DM the creator actually wrote"],
        avoid=["invented senders or messages", "more than one on screen", "long bodies (truncated after max_chars)"],
        default_animation="pill grow 0.2 s out_back, content fade 0.12 s, linear sideways drift, collapse 0.22 s",
        sfx=["pop", "ui"], masking="none (behind_subject optional, like the reference)",
        performance="backdrop-filter blur (moderate)",
        example={"start": 0.3, "end": 3.3, "name": "Your Name", "body": "Don't overprice your property"}),
    "hologram_ghost": dict(name="Scan-line hologram ghost", category="vfx", fn=hologram_ghost,
        description="Owner-supplied cut-out of a person composited on the wall at ~80 % opacity with horizontal scan lines "
                    "(0.47 % H), bottom 15 % fading to lines only; pixel-block mosaic build 0.33 s, block disintegration out.",
        use_cases=["'this guy' / 'my past self' / the people the speaker talks about"],
        avoid=["without a real owner cut-out (transparent PNG / matted clip)", "over the presenter's face", "when the background mask is flagged"],
        default_animation="mosaic build 0.33 s (random blocks + pixelation resolving), reverse disintegration 0.33 s",
        sfx=["digital", "reveal"], masking="recommended (background layer keeps the presenter in front)",
        performance="SVG pixelate filter during build/exit only; CSS mask for scan lines (cheap)",
        example={"start": 0.2, "end": 3.0, "src": "<owner cut-out png>", "x": 0.75, "y": 0.28}),
    "countdown_screen": dict(name="Countdown timer on a screen", category="ui", fn=countdown_screen,
        description="mm:ss timer (big white digits, thin depleting pale-rose ring, black screen) pinned to a laptop/phone "
                    "screen quad (static corners or four point tracks); ticks one digit per real second to 00:00.",
        use_cases=["'in under 30 seconds' promises: the timer is the listicle's spine and hits 00:00 on the CTA"],
        avoid=["when no time is promised", "screens you cannot see four corners of", "timers that don't run in real time"],
        default_animation="fade in 0.12 s; digits ceil(remaining) per second; ring depletes linearly",
        sfx=["tick", "click"], masking="none", performance="cheap (+ 4 point tracks for a moving camera)",
        example={"start": 0.0, "end": 9.0, "seconds": 8, "hold": 0.5, "corners": [[0.05, 0.62], [0.36, 0.63], [0.36, 0.78], [0.05, 0.77]]}),
    "light_sweep": dict(name="Light sweep", category="vfx", fn=light_sweep, description="Diagonal light band sweeping across (screen blend).",
        use_cases=["reveal accents", "on luxury words"], avoid=["repeating on every element"], default_animation="one pass, in_out_cubic",
        sfx=["shimmer"], masking="none", performance="cheap", example={"start": 0.2, "end": 1.2}),
    "anamorphic_flare": dict(name="Anamorphic flare / light leak (owner 'With Thanksgiving' ref)", category="vfx",
        fn=anamorphic_flare,
        description="Red->orange horizontal light band that grows from a hot spot to the frame edges, thin core streak, "
                    "bloom and a starburst of thin rays, drifting left->right during the hold - light 'behind the text "
                    "shining through' (measured from the owner's reference).",
        use_cases=["behind a hook / hero word in the headroom", "warm attention beats (one or two per reel)"],
        avoid=["under a colorized_difference stack (muddy colour) - use layer behind_subject",
               "screen blend over near-white walls (invisible) - use blend normal there",
               "more than ~2 per reel", "over the face"],
        default_animation="band grows outward from the hot spot 0.9 s, rays draw out at +0.35 s, drift + breathe during the hold, fade 0.22 s; ray_len scales with the hero size (rays must clear the letters)",
        sfx=["riser", "shimmer"], masking="recommended (behind_subject keeps it off the presenter)",
        performance="one fx element: CSS radial gradients + an SVG ray fan (cheap)",
        example={"start": 0.5, "end": 2.6, "x": 0.7, "y": 0.24}),
    "glow_orb": dict(name="Glow / bloom orb", category="vfx", fn=glow_orb, description="Soft pulsing radial glow, behind the presenter.",
        use_cases=["mood behind a speaker", "with neon graphics"], avoid=["over faces"], default_animation="fade 0.6 s, slow pulse",
        sfx=[], masking="recommended", performance="cheap", example={"start": 0.2, "end": 3.0}),
    "gradient_wash": dict(name="Animated gradient wash", category="vfx", fn=gradient_wash, description="Slowly rotating colour gradient, soft-light blend.",
        use_cases=["brand-colour mood"], avoid=["skin-critical shots at high opacity"], default_animation="fade in/out 0.6 s",
        sfx=[], masking="none", performance="cheap", example={"start": 0.2, "end": 3.0}),
    "flash": dict(name="Light flash", category="vfx", fn=flash, description="White flash spike (screen blend) for cuts/beats.",
        use_cases=["transitions on a beat"], avoid=["frequent use (photosensitivity)"], default_animation="0.35 s spike",
        sfx=["impact", "whoosh"], masking="none", performance="cheap", example={"start": 0.5, "end": 0.9}),
    "vignette": dict(name="Vignette", category="vfx", fn=vignette, description="Radial edge darkening.", use_cases=["focus"],
        avoid=["bright airy looks"], default_animation="fade in", sfx=[], masking="none", performance="cheap", example={"start": 0, "end": 3.0}),
    "grain": dict(name="Film grain", category="vfx", fn=grain, description="Deterministic animated grain overlay.",
        use_cases=["cinematic texture"], avoid=["heavy compression targets"], default_animation="continuous", sfx=[], masking="none",
        performance="cheap", example={"start": 0, "end": 3.0}),
    "depth_blur": dict(name="Depth-based blur", category="vfx", fn=depth_blur,
        description="Backdrop blur graded away from a focus band (simulated depth of field); on the background layer the presenter stays sharp.",
        use_cases=["separate presenter from a busy background"], avoid=["when the mask is flagged"], default_animation="fade",
        sfx=[], masking="recommended (background layer keeps the presenter sharp)", performance="backdrop-filter (moderate)",
        example={"start": 0, "end": 3.0}),
}


def build(effect: str, params: dict) -> list[dict]:
    if effect not in META:
        raise KeyError(f"unknown effect '{effect}' (see effects/registry.json)")
    fn: Callable = META[effect]["fn"]
    return fn(**params)
