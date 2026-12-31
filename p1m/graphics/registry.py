"""Effect registry builder: effects/registry.json is GENERATED from code (Phase 2 effects in graphics/effects.py,
primitives, animation presets) plus the hand-written Phase 1 entries, so new effects are immediately available.

Status vocabulary (never claim more than was verified):
  tested  - implemented, automated tests pass AND a render was inspected (showcase still in effects/previews/)
  built   - implemented and schema-validated by tests, not yet verified visually
  partial - works with documented gaps
  pending - not implemented"""
from __future__ import annotations

import inspect
import json
from pathlib import Path

from ..project import ENGINE_ROOT
from .effects import META

REGISTRY = ENGINE_ROOT / "effects" / "registry.json"
PREVIEWS = ENGINE_ROOT / "effects" / "previews"
VERIFIED = ENGINE_ROOT / "effects" / "verified.json"  # {effect_id: {"showcase": id, "frames_inspected": [...], "date"}}
REQUIRED = ("id", "name", "description", "params", "preview", "use_cases", "avoid", "default_animation", "sfx",
            "masking", "performance", "status")

PHASE1_EXTRA = {  # fields the Phase 1 entries lacked (spec section 9)
    "camera": dict(avoid=["arbitrary intervals", "every sentence"], default_animation="ease_in_out over the move",
                   sfx=["whoosh"], masking="none", performance="engine warp (cheap)"),
    "captions": dict(avoid=["covering the face", "bottom platform UI zone"], default_animation="see style.animation",
                     sfx=["pop"], masking="none", performance="libass (engine) / DOM (compositor)"),
    "audio": dict(avoid=["masking dialogue"], default_animation="n/a", sfx=[], masking="none", performance="NumPy mix"),
    "color": dict(avoid=["log conversion on normalised footage"], default_animation="n/a", sfx=[], masking="none",
                  performance="FFmpeg filter at decode"),
}

PRIMITIVES = [
    ("text", "Rich text: spans with font, weight, italic, size, colour|gradient|texture, tracking, case, dx/dy, rotate, "
             "break, glow, shadow, stroke, morph; align, line_height, fit_width; word/char/line motion units"),
    ("shape", "rect | rounded | circle | pill | ring; fill, gradient, stroke, shadow, glow, inner_glow, glass; grow preset"),
    ("line", "polyline/curve from points (frame-width units when width is null); draw preset; arrow, dot_end, glow, cap"),
    ("arc", "circular progress: radius, thickness, start, sweep, progress [from,to], knob, track; glow, gradient"),
    ("counter", "number from->to with prefix/suffix/decimals/separator, duration/easing; tabular figures; text style"),
    ("bar", "stat bar value [from,to], label_format '{v}%', max_value; gradient, glow"),
    ("chart", "bar or line chart: values, labels, max, stagger"),
    ("media", "image/video card: src (owner media), kind, start_from, fit, radius; stroke, shadow, glow, glass, sheen"),
    ("icon", "generic stroked icons (person, users, home, bed, bath, area, pin, heart, play, arrow_right, check, star, "
             "chart_up, dollar, key, calendar, camera); draw preset"),
    ("fx", "light_sweep, glow, gradient_wash, vignette, grain, flash, depth_blur"),
    ("group", "nested composition: children in the group's own box; perspective + preserve-3d for parallax"),
]


def _params(fn) -> dict:
    out = {}
    for name, p in inspect.signature(fn).parameters.items():
        if name in ("_",) or p.kind in (p.VAR_KEYWORD, p.VAR_POSITIONAL):
            continue
        out[name] = "required" if p.default is inspect._empty else repr(p.default)
    return out


def _verified() -> dict:
    return json.loads(VERIFIED.read_text()) if VERIFIED.exists() else {}


def build_registry() -> dict:
    base = json.loads(REGISTRY.read_text()) if REGISTRY.exists() else {"effects": []}
    phase1 = [e for e in base["effects"] if not e["id"].startswith(("graphics.", "primitive.", "animation."))]
    out = []
    for e in phase1:
        e = dict(e)
        cat = e.get("category", "")
        for k, v in PHASE1_EXTRA.get(cat, {}).items():
            e.setdefault(k, v)
        e.setdefault("name", e["id"].split(".", 1)[1].replace("_", " ").capitalize())
        e.setdefault("description", (e.get("use_cases") or [""])[0])
        e.setdefault("preview", e.get("preview", "p1m demo -> projects/demo (showcase draft)"))
        e.setdefault("params", {})
        out.append(e)
    ver = _verified()
    for eid, m in META.items():
        v = ver.get(eid)
        prev = PREVIEWS / f"{eid}.jpg"
        out.append({
            "id": f"graphics.{eid}", "name": m["name"], "category": m["category"], "description": m["description"],
            "status": "tested" if v else "built",
            "verified": v, "timeline_path": f"graphics[] via ops.add_effect effect='{eid}'",
            "params": _params(m["fn"]), "example": m["example"],
            "preview": str(prev.relative_to(ENGINE_ROOT)).replace("\\", "/") if prev.exists() else None,
            "use_cases": m["use_cases"], "avoid": m["avoid"], "default_animation": m["default_animation"],
            "sfx": m["sfx"], "masking": m["masking"], "performance": m["performance"],
        })
    for name, desc in PRIMITIVES:
        out.append({"id": f"primitive.{name}", "name": f"{name} primitive", "category": "primitive", "description": desc,
                    "status": "built", "timeline_path": f"graphics[].type='{name}'", "params": {}, "preview": None,
                    "use_cases": ["building new compositions without engine changes"], "avoid": [],
                    "default_animation": "set per element (enter/exit/keyframes)", "sfx": [], "masking": "none",
                    "performance": "DOM/SVG"})
    from ..timeline.schema import MOTION_PRESETS
    out.append({"id": "animation.motion_presets", "name": "Motion presets", "category": "animation",
                "description": "Entrance/exit presets for any element; unit element|word|char|line with stagger",
                "values": list(MOTION_PRESETS), "status": "built", "params": {"duration": "s", "delay": "s",
                "easing": "name|bezier()|spring()", "unit": "", "stagger": "s", "distance": "", "blur": "px", "motion_blur": "bool"},
                "preview": None, "use_cases": ["coordinated entrances/exits"], "avoid": ["the same preset on everything"],
                "default_animation": "fade", "sfx": [], "masking": "none", "performance": "motion_blur renders 6 samples/frame"})
    out.append({"id": "animation.easings", "name": "Easing curves", "category": "animation",
                "description": "Named cubic-beziers incl. anticipation/overshoot/silk/snap, springs, custom bezier(x1,y1,x2,y2), "
                               "spring(damping,stiffness,mass)", "status": "built", "params": {}, "preview": None,
                "values": ["linear", "hold", "spring", "spring_soft", "spring_bouncy", "in/out/in_out x sine|quad|cubic|quart|quint|expo|circ|back",
                           "anticipate", "overshoot", "silk", "snap"],
                "use_cases": ["every animation"], "avoid": [], "default_animation": "out_cubic", "sfx": [], "masking": "none",
                "performance": "pure functions (deterministic)"})
    from .textfx import catalog as _textfx_catalog
    out.append({"id": "animation.text_fx", "name": "Text animation library", "category": "animation",
                "description": "64 text animations rebuilt frame by frame from five reference reels (A01-A20, B01-B20, C01-C24). "
                               "On any text element: props.textfx = {in, hold, out, speed, accent, ink, tag, swap}; "
                               "set the element's enter/exit to none. Build with p1m.graphics.textfx.textfx(...) or "
                               "kit.word(..., textfx=...)",
                "values": [f"{v['id']} ({v['code']}, {v['job']}, {v['tier']})" for v in _textfx_catalog()],
                "status": "built", "params": {"in": "id", "hold": "id", "out": "id", "speed": "x (1 = reference pace)",
                "accent": "colour", "ink": "colour", "tag": "split_reveal word / ticker_tape text / parallax_layers subtitle",
                "swap": "strike_swap word, or word_cycle words (list or 'a|b')",
                "seed": "int"}, "preview": "Z:/Phase1Media-Editor/text-anim-library (board + sample video)",
                "use_cases": ["running captions: fade_up, rise, mask_rise, blur_in, letter_flip, word_stagger, typewriter_fast",
                              "hero words: scale_punch, zoom_shake, slot_roll, blur_bounce, extrude_3d, count_up, box_reveal, neon_flicker, count_in",
                              "running captions (set C): pop_in, mask_slide, stretch, jelly, skew_slide, color_sweep",
                              "title intros: frame_draw, split_line_open, brush_stroke, ticker_tape, parallax_layers, word_cycle",
                              "hero holds and exits: letter_wave, light_sweep, dust_away, diagonal_slice, gravity_fall"],
                "avoid": ["a hero animation on every running caption", "two hero animations on screen at once",
                          "weight_shift on a static font (needs a variable font: Inter, Montserrat, League Spartan, Manrope)"],
                "default_animation": "fade_up", "sfx": ["tap", "swish", "whoosh"], "masking": "optional (behind_subject works)",
                "performance": "DOM per letter; pixel_break, pixel_reveal and dust_away draw on a canvas"})
    out.append({"id": "animation.every_word", "name": "Every Word caption", "category": "animation",
                "description": "A caption word that recolours the picture behind it (light tone over dark, deep tone over bright), slides "
                               "in with motion blur, never stops drifting, and whips, sucks or flickers out. props.everyword = "
                               "{text, size, light, deep, from, out, ...}; build with p1m.graphics.everyword.word(...)",
                "status": "built", "params": {"from": "bottom | left | right | top",
                "out": "whip_left | whip_right | genie | flicker | none", "light/deep": "tones(brand colour)"},
                "preview": "skill every-word", "use_cases": ["the Every Word caption placement (p1m/recipes/everyword.py)"],
                "avoid": ["mixing with other caption styles", "a parent with opacity, filter or a blend mode (stops the recolouring)"],
                "default_animation": "from bottom, whip_right", "sfx": ["everyword"], "masking": "optional (behind_subject works)",
                "performance": "one backdrop filter per coloured word; motion blur draws up to 40 copies of a fast word"})
    out.append({"id": "animation.hologram", "name": "Glass hologram", "category": "animation",
                "description": "A see-through glowing glass object (61 models: gift, house, camera, calendar with its day, shield, "
                               "...) or a light graphic (cash burst, confetti, route arc, growth chart, light beam, comment "
                               "button) for the word being said. props.hologram on an fx element; build with "
                               "p1m.graphics.hologram.hologram(...), pick from speech with hologram.for_words(...)",
                "status": "built", "params": {"kind": "object | cash | confetti | route | growth | beam | pill",
                "name": "object only, see hologram.names()", "tone": "ice | green | red | gold", "label": "what it shows, e.g. the day"},
                "preview": "skill glass", "use_cases": ["the Glass caption placement (p1m/recipes/glass.py)", "a word that names a thing"],
                "avoid": ["more than one at a time", "a word that only sounds like the object", "over the face or the captions"],
                "default_animation": "switches on out of a blur, flickers, floats", "sfx": ["glass", "hologram"],
                "masking": "behind_subject", "performance": "drawn on the CPU, the same on every machine; no WebGL"})
    return {"schema": "phase1media-effect-registry/2", "generated_by": "p1m effects --write", "effects": out}


def write_registry() -> dict:
    reg = build_registry()
    REGISTRY.write_text(json.dumps(reg, indent=2, default=str), encoding="utf-8")
    return reg
