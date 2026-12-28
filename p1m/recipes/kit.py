"""Shared building blocks for style recipes, lifted from the owner-approved per-project scripts
(projects/eyefly-reel/make_plan.py = Gold Page v12, projects/img5039-gold/make_plan.py, hormozi-dialed V2) so a
recipe reproduces the approved look instead of re-inventing it.

Every function appends ops to `ctx.steps` (batch-plan format) and returns the element it made."""
from __future__ import annotations

from functools import lru_cache

from ..graphics.effects import _text_w
from ..project import LIBRARY_ROOT
from .. import sound_rules
from .context import Ctx

REAL = LIBRARY_ROOT / "sfx" / "real"
TAP_REF_DB, IMPACT_REF_DB = -12.0, -18.0      # balanced-intensity tap / impact levels

# ------------------------------------------------------------------ palette (owner board + approved styles)
WHITE = "#FFFFFF"
GOLD = {"colors": ["#FFE07A", "#F5A524"], "angle": 90}            # Gold Page honey gold
GOLD_GLOW = "#F5A52466"
SUNSET = {"colors": ["#FF7835", "#FFA500"], "angle": 90}          # Figma board "Sunset"
ELECTRIC = {"colors": ["#00A8FF", "#00E5FF"], "angle": 90}        # Figma board "Electric"
ACCENTS = {"gold": (GOLD, GOLD_GLOW), "sunset": (SUNSET, "#FF783566"), "electric": (ELECTRIC, "#00A8FF66")}

HERO_F, MICRO_F, THIN_F = "League Spartan", "Poppins", "Inter"
SHADOW = {"x": 0, "y": 4, "blur": 14, "color": "rgba(0,0,0,0.55)"}
NONE = {"preset": "none", "duration": 0}

# safe area at 1080x1920 (premium-reel 3.3): top 220, bottom 380, left 75, right 150 px
SAFE_TOP, SAFE_BOTTOM = 220 / 1920, 1 - 380 / 1920


def mv(preset, dur, ease="out_expo", blur=16, dist=0.09, mb=False) -> dict:
    return {"preset": preset, "duration": dur, "easing": ease, "blur": blur, "distance": dist, "motion_blur": mb}


# Owner rule: every big word gets its own entrance and exit, consecutive words never share a direction.
MOVES = [(mv("zoom_through", 0.22), mv("slide_right", 0.14, "in_expo", dist=0.12)),
         (mv("stretch", 0.22), mv("drop", 0.14, "in_expo", dist=0.10)),
         (mv("slide_left", 0.2, dist=0.12), mv("rise", 0.14, "in_expo", dist=0.10)),
         (mv("rise", 0.2, dist=0.10), mv("slide_left", 0.14, "in_expo", dist=0.12)),
         (mv("swing", 0.26, "out_back"), mv("zoom_through", 0.18, "in_expo")),
         (mv("drop", 0.2, dist=0.10), mv("slide_right", 0.14, "in_expo", dist=0.12))]


def next_move(ctx: Ctx) -> tuple[dict, dict]:
    m = MOVES[ctx.n_move % len(MOVES)]
    ctx.n_move += 1
    return m


def _half_out(m: dict, x: float, w: float, hpx: float) -> float:
    """How far a word of width `w` at `x` reaches past a frame side when the move is half done (still visible)."""
    k = {"zoom_through": 1.75, "stretch": 1.3}.get(m["preset"], 1.0)
    dx = m["distance"] * hpx if m["preset"] in ("slide_left", "slide_right") else 0.0
    return max(w * k / 2 + dx - x, x + w * k / 2 + dx - 1, 0.0)


def inside_moves(pair: tuple[dict, dict], x: float, w: float, hpx: float) -> tuple[dict, dict]:
    """Owner rule: no clipped words. A wide word zooming or sliding past the frame edge while it can still be read
    gets a move up or down instead (in and out differ)."""
    ent, ext = pair
    if _half_out(ent, x, w, hpx) > 0:
        ent = mv("rise", 0.2, dist=0.10) if ext["preset"] != "rise" else mv("drop", 0.2, dist=0.10)
    if _half_out(ext, x, w, hpx) > 0:
        ext = mv("drop", 0.14, "in_expo", dist=0.10) if ent["preset"] != "drop" else \
            mv("rise", 0.14, "in_expo", dist=0.10)
    return ent, ext


def span(text, size, font, weight, color=None, grad=None, glow=None, tracking=-0.02, shadow=True) -> dict:
    sp = {"text": text, "font": font, "weight": weight, "size": size, "tracking": tracking}
    if shadow:
        sp["shadow"] = SHADOW
    if grad:
        sp["gradient"] = grad
    else:
        sp["color"] = color or WHITE
    if glow:
        sp["glow"] = glow
    return sp


def element(ctx: Ctx, kind, start, end, why, **kw) -> dict:
    start = round(max(0.0, start), 3)
    end = round(min(end, ctx.end), 3)
    if end < start + 0.12:                     # overlapping word timings: keep every word on screen >= 0.12 s
        end = round(min(start + 0.12, ctx.end), 3)
    if end <= start:                           # starts at the very end of the edit: nothing to show
        start = round(max(0.0, end - 0.12), 3)
    e = {"id": ctx.next_id(), "type": kind, "start": start, "end": end, "reason": why}
    e.update(kw)
    ctx.S("add_graphic", why, element=e)
    return e


def word(ctx: Ctx, text, start, end, x, y, size, *, font=MICRO_F, weight=700, color=WHITE, grad=None, glow=None,
         layer="foreground", enter=None, exit=None, z=4, why="", tracking=-0.02, shadow=True, opacity=1.0,
         textfx: dict | None = None) -> dict:
    """One text element. `textfx` = a text-animation config (p1m.graphics.textfx.textfx(...)); it replaces the
    element's own entrance and exit."""
    props = {"spans": [span(text, size, font, weight, color, grad, glow, tracking, shadow)],
             "align": "center", "line_height": 1.25}
    if textfx:
        props["textfx"] = textfx
        enter, exit = NONE, NONE
    return element(ctx, "text", start, end, why or f"'{text}'", layer=layer, z=z, x=round(x, 4), y=round(y, 4),
                   opacity=opacity, props=props,
                   enter=enter or mv("blur", 0.12, blur=14), exit=exit or NONE)


def text_w(text, size, font=MICRO_F, weight=700) -> float:
    return _text_w(text, font, weight, size)


# How far the middle of the capitals is drawn below the element's y (font sizes), measured in the renderer on a test
# card (2026-12-19): the font files alone are off by up to 0.17 for League Spartan, 0.12 for Anton, 0.10 for Poppins.
DRAWN_SHIFT = {"Montserrat": -0.026, "League Spartan": 0.078, "Anton": 0.111, "Bebas Neue": -0.056, "Archivo Black": 0.019,
               "Poppins": -0.100, "Manrope": 0.019, "Space Grotesk": 0.078, "Inter": 0.030, "DM Serif Display": 0.019,
               "Bodoni Moda": -0.011, "Cormorant Garamond": 0.093, "Instrument Serif": -0.019, "Playfair Display": 0.096,
               "Permanent Marker": 0.030, "Caveat": 0.011, "JetBrains Mono": -0.011}


@lru_cache(maxsize=128)
def cap_metrics(font: str, weight: int = 700) -> tuple[float, float]:
    """(height of a capital, how far its middle sits below the element's y), both in font sizes, from the real font:
    0.7 is right for most, but Anton's capitals are 0.86 tall."""
    try:
        from ..captions.fonts import _pil_font, resolve
        f = resolve(font, weight, False)
        pil = _pil_font(f["path"], 400, weight if f["variable"] else None)
        asc, desc = pil.getmetrics()
        top, bottom = pil.getbbox("H", anchor="ls")[1::2]          # relative to the baseline
        return (bottom - top) / 400, DRAWN_SHIFT.get(font, ((asc - desc) / 2 + (top + bottom) / 2) / 400)
    except Exception:  # noqa: BLE001 - measuring is best-effort
        return 0.7, 0.0


def fit(text, width, font=HERO_F, weight=900) -> float:
    """Font size (fraction of frame width) that makes `text` exactly `width` wide."""
    return round(width / max(_text_w(text, font, weight, 1.0), 1e-6), 4)


def micro_line(ctx: Ctx, idx: list[int], end: float, *, y=0.70, size=0.08, font=MICRO_F, weight=700,
               color=WHITE, tap_db: float | None = -12.0, why="micro") -> list[dict]:
    """Spoken words `idx` on one centred line, each appearing on its own onset (word-by-word build); they leave
    together at `end`. Adds an iPhone tap per word (owner-approved) unless tap_db is None."""
    texts = [ctx.words[i]["text"] for i in idx]
    t0s = [ctx.T(i) for i in idx]
    sp = text_w(" ", size, font, weight)
    ws = [text_w(t, size, font, weight) for t in texts]
    total = sum(ws) + sp * (len(ws) - 1)
    scale = min(1.0, 0.84 / total) if total > 0 else 1.0          # keep long lines inside the safe width
    size, ws, sp = size * scale, [w * scale for w in ws], sp * scale
    x = 0.5 - (sum(ws) + sp * (len(ws) - 1)) / 2
    out = []
    for t, t0, wd in zip(texts, t0s, ws):
        out.append(word(ctx, t, max(0.0, t0 - 0.02), end, x + wd / 2, y, size, font=font, weight=weight, color=color,
                        exit=mv("blur", 0.1, "in_cubic", blur=12), why=f"{why}: '{t}' on its onset"))
        x += wd + sp
    if tap_db is not None:
        ctx.taps.extend((t0, tap_db) for t0 in t0s)
    return out


def hero_behind(ctx: Ctx, text: str, i: int, end: float, *, width=0.8, accent: str | None = "gold", hold=False,
                impact_db: float | None = -18.0, why="") -> dict:
    """Hero word behind the speaker's head (SAM 2 matte): centred on the head x inside 0.04 margins, its middle on
    the head top (accent) or just below it (white). Accent words get the approved gradient + glow and a subtle
    impact; white words a faint white glow. Sizes/offsets are the owner-approved Gold Page values (2026-12-01)."""
    start = ctx.T(i) - 0.06
    ent, ext = next_move(ctx)
    h = ctx.head_mean(start, min(end, ctx.end))
    hpx = ctx.height / ctx.width
    if accent:
        width = min(round(width * 1.15, 3), 0.92)
        size = fit(text, width)
        half_cap = size * 0.7 / hpx / 2
        y = min(max(h.top, max(0.10, SAFE_TOP * 0.9) + half_cap), 0.30)
        grad, glow = ACCENTS[accent]
        color = None
    else:
        size = fit(text, width)
        y = min(max(h.top + 0.035, 0.17), 0.30)
        grad, glow, color = None, "#FFFFFF33", WHITE
    x = min(max(h.x, 0.04 + width / 2), 0.96 - width / 2)
    e = word(ctx, text, start, end, x, y, size, font=HERO_F, weight=900, grad=grad, color=color,
             glow={"color": glow, "blur": 14}, layer="behind_subject", z=4, enter=ent, exit=NONE if hold else ext,
             why=why or f"hero: {text} ({accent or 'white'}) behind the speaker's head (SAM 2 matte)")
    if accent and impact_db is not None:
        e["sfx"] = [hero_cue(ctx, impact_db)]
    return e


def hero_front(ctx: Ctx, text: str, i: int, end: float, *, width=0.78, accent: str | None = "sunset",
               why="") -> dict:
    """Hero word in FRONT, above the head (no matte needed: fast on the cloud). Sits in the headroom between the
    safe top and the head top; never over the face."""
    start = ctx.T(i) - 0.06
    ent, ext = next_move(ctx)
    h = ctx.head_mean(start, min(end, ctx.end))
    hs = [ctx.head(start + (min(end, ctx.end) - start) * k / 5) for k in range(6)]
    top = min(x.top for x in hs)                      # highest the head gets while the word is up
    k = ctx.width / ctx.height
    # Front text may sit over the hair, never over the face: the limit is the forehead, not the head top.
    face_top = min(x.face_y - 0.75 * x.face_r * k for x in hs) - 0.015
    lo = SAFE_TOP + 0.01
    room = face_top - lo
    size = fit(text, width)
    cap = size * 0.72 * k
    if cap > room:                                    # shrink to the room, down to 55 % of the width
        size = max(room / (0.72 * k), fit(text, width * 0.55))
        cap = size * 0.72 * k
        width = text_w(text, size, HERO_F, 900)
    if cap <= room:
        # prefer clear of the hair; slide down over the hair only as far as needed
        y = max(lo + cap / 2, min(top - 0.035 - cap / 2, face_top - cap / 2))
    else:                                             # no headroom: torso band, between the face and the captions
        face_bottom = max(x.face_y + x.face_r * k for x in hs)
        y = face_bottom + 0.03 + cap / 2
    x = min(max(h.x, 0.06 + width / 2), 0.94 - width / 2)
    grad, glow = ACCENTS.get(accent or "", (None, "#FFFFFF33"))
    return word(ctx, text, start, end, x, y, size, font=HERO_F, weight=900, grad=grad,
                color=None if grad else WHITE, glow={"color": glow, "blur": 12}, z=5, enter=ent, exit=ext,
                why=why or f"hero: {text} above the head (front layer)")


def camera_keys(ctx: Ctx, beats: list[tuple[float, float, str]], *, start=0.0, end=None, why="") -> None:
    """One keyframed camera move. beats = [(t, scale, easing)]; every key is anchored on the speaker's head so the
    head stays put during punches (owner rule: every move has a reason)."""
    end = ctx.end if end is None else end
    keys = []
    for t, s, e in sorted(beats):
        if start <= t <= end:
            h = ctx.head(t)
            keys.append({"t": round(t, 3), "scale": round(s, 3), "anchor": [round(h.x, 4), round(h.top, 4)],
                         "easing": e})
    if len(keys) >= 2:
        ctx.S("add_camera_move", why or "punch-ins on the hero words, anchored on the speaker's head",
              kind="keyframes", start=round(start, 3), end=round(end, 3), keys=keys)


def texture(ctx: Ctx, vignette=0.16, grain=0.07) -> None:
    """Owner-accepted 'minimal texture' (grain 0.07, vignette 0.16)."""
    if vignette:
        ctx.S("add_effect", "minimal vignette", effect="vignette",
              params={"start": 0.0, "end": ctx.end, "strength": vignette})
    if grain:
        ctx.S("add_effect", "minimal film grain", effect="grain", params={"start": 0.0, "end": ctx.end, "opacity": grain})


def flush_taps(ctx: Ctx) -> None:
    """Word taps on the running captions, >= 70 ms apart. Owner rule (2026-12-12): the deep iPhone tap at a subtle
    level (sound_rules "running_caption_word", -19 dB, set by the owner); where the owner's files are missing, the
    approved CC0 taps (iphone_typing_caitlin_01..06) at the old level, rotated so neighbours differ."""
    last = -1.0
    for k, (t, g) in enumerate(sorted(ctx.taps)):
        t = max(t, last + 0.07)
        if t >= ctx.end:
            break
        last = t
        p = sound_rules.pick("running_caption_word", k, gain_shift=g - TAP_REF_DB)
        ctx.S("add_sfx", f"word tap {k}", path=p.path, at=round(max(0.0, t - p.peak_at), 3), gain_db=p.gain_db,
              tag="tick")
    ctx.taps.clear()


def hero_cue(ctx: Ctx, impact_db: float) -> dict:
    """Sound on a big hero word coming in. Owner rule (2026-12-12): Page 2's two whooshes in turn (every third
    one the woosh), its peak on the word; without the owner's files, the old soft impact. `impact_db` is the intensity's level."""
    c = sound_rules.cue("hero_word", ctx.n_hero_sfx, gain_shift=impact_db - IMPACT_REF_DB)
    ctx.n_hero_sfx += 1
    return c or {"on": "enter", "tag": "impact", "gain_db": impact_db}


def ui_cue(ctx: Ctx, gain_shift: float = 0.0) -> dict:
    """Sound on a listicle / card / graphic coming in (owner rule: the woosh)."""
    return sound_rules.cue("ui_enter", 0, gain_shift=gain_shift)


def music_snaps(ctx: Ctx) -> None:
    """Owner rule (2026-12-12): a finger snap where the video goes from no music to music (peak on the music start).
    Nothing when the video opens with music, or where the owner's snap isn't on this machine."""
    music = [m.model_dump() if hasattr(m, "model_dump") else dict(m) for m in ctx.tl.audio.music]
    for k, t in enumerate(sound_rules.music_snap_times(music, ctx.end)):
        p = sound_rules.pick("music_start", k)
        if p is None:
            ctx.notes.append("The music comes in after a quiet stretch; the owner's finger snap isn't on this "
                             "machine, so it comes in without one.")
            return
        ctx.S("add_sfx", f"finger snap: music comes in at {t:.2f}s", path=p.path, at=round(max(0.0, t - p.peak_at), 3),
              gain_db=p.gain_db, tag="snap")


def whoosh(ctx: Ctx, t: float, gain_db=-15.0, why="whoosh") -> None:
    """Owner-approved whoosh (peaks at 0.10 s), anchored so the peak lands on t."""
    at = round(t - 0.10, 3)
    if at >= 0:
        ctx.S("add_sfx", why, path=str(REAL / "swoosh_air_qubodup.mp3"), at=at, gain_db=gain_db, tag="whoosh")
