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
    "light_sweep": dict(name="Light sweep", category="vfx", fn=light_sweep, description="Diagonal light band sweeping across (screen blend).",
        use_cases=["reveal accents", "on luxury words"], avoid=["repeating on every element"], default_animation="one pass, in_out_cubic",
        sfx=["shimmer"], masking="none", performance="cheap", example={"start": 0.2, "end": 1.2}),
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
