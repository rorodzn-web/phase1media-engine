"""Caption presets (Step 3 "Caption style"). Each draws every spoken word as graphics (the engine's own burn-in
captions are hidden but stay in the SRT/VTT sidecars) and can be combined with any style that lists it as
compatible in the catalog. Styles with a signature caption system (Swiss Split, Gold Dusk) register their own."""
from __future__ import annotations

from typing import Callable

from . import kit
from .beats import INTENSITY, Beats, line_end
from .context import Ctx


def chest_y(ctx: Ctx, line: list[int]) -> float:
    """Micro-caption band: below the face (chest/sternum), inside the safe bottom."""
    h = ctx.head_mean(ctx.T(line[0]), ctx.E(line[-1]), n=3)
    # the tracker's face 'r' is ~0.9x the eye-ear spread (about a face width), so r itself reaches the chin
    face_bottom = h.face_y + h.face_r * ctx.width / ctx.height
    return round(min(max(face_bottom + 0.16, 0.56), kit.SAFE_BOTTOM - 0.05), 4)


def _hide_burn_in(ctx: Ctx) -> None:
    if not ctx.tl.captions.items:              # a montage with no speech has nothing to hide
        return
    ctx.S("hide_captions", "captions are drawn as graphics by the caption preset (kept in SRT/VTT)",
          start=0.0, end=ctx.end)


def _micro(ctx: Ctx, beats: Beats, cfg: dict, size=0.08) -> None:
    for ln in beats.lines:
        kit.micro_line(ctx, ln, line_end(ctx, ln, beats), y=chest_y(ctx, ln), size=size, tap_db=cfg["tap_db"])


def bold_pop(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """White bold word-by-word chest captions + one coloured hero word per phrase ABOVE the head, alternating the
    board's Sunset / Electric gradients. No mattes, so it renders fast everywhere."""
    cfg = INTENSITY[intensity]
    _hide_burn_in(ctx)
    _micro(ctx, beats, cfg)
    for k, h in enumerate(beats.heroes):
        kit.hero_front(ctx, h.text, h.word, h.until, width=min(h.width, 0.84),
                       accent=("sunset" if k % 2 == 0 else "electric") if h.accent else None)


def behind_subject(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """White micro captions + big hero words BEHIND the head (SAM 2 matte; adds masking time on the cloud)."""
    cfg = INTENSITY[intensity]
    _hide_burn_in(ctx)
    _micro(ctx, beats, cfg)
    for h in beats.heroes:
        kit.hero_behind(ctx, h.text, h.word, h.until, width=h.width, accent="sunset" if h.accent else None,
                        hold=h.hold, impact_db=cfg["impact_db"])


def gold_heroes(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """The Gold Page treatment: honey-gold League Spartan heroes behind the head for the payoff words, white for
    the rest, white Poppins micro words on their onsets (owner-approved EyeFly v12 / IMG_5039)."""
    cfg = INTENSITY[intensity]
    _hide_burn_in(ctx)
    _micro(ctx, beats, cfg)
    for h in beats.heroes:
        kit.hero_behind(ctx, h.text, h.word, h.until, width=h.width, accent="gold" if h.accent else None,
                        hold=h.hold, impact_db=cfg["impact_db"])


def clean_lower_third(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """Calm running captions: one thin Inter phrase at a time in the lower third, blur-in / fade-out, no hero
    words, no taps (premium-reel mode D)."""
    _hide_burn_in(ctx)
    y = round(kit.SAFE_BOTTOM - 0.06, 4)
    lines = beats.lines if not beats.heroes else _merge_heroes(beats)
    for ln in lines:
        text = " ".join(ctx.words[i]["text"] for i in ln)
        size = min(0.058, 0.84 / max(kit.text_w(text, 1.0, kit.THIN_F, 500), 1e-6))
        kit.word(ctx, text, ctx.T(ln[0]) - 0.03, line_end(ctx, ln, beats), 0.5, y, size, font=kit.THIN_F, weight=500,
                 enter=kit.mv("blur", 0.2, blur=10), exit=kit.mv("fade", 0.15, "in_cubic"),
                 why=f"lower-third caption: '{text}'")


def release_test(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """TEST ONLY (branch test/release-drift, never released): loud magenta lines that no real style uses."""
    _hide_burn_in(ctx)
    for ln in (beats.lines if not beats.heroes else _merge_heroes(beats)):
        text = " ".join(ctx.words[i]["text"] for i in ln).upper()
        kit.word(ctx, text, ctx.T(ln[0]) - 0.03, line_end(ctx, ln, beats), 0.5, 0.80, min(0.12, 0.84 / max(kit.text_w(
            text, 1.0, kit.THIN_F, 500), 1e-6)), font=kit.THIN_F, weight=500, color="#FF00C8", enter=kit.mv("blur", 0.2, blur=10),
            exit=kit.mv("fade", 0.15, "in_cubic"), why=f"release test caption: '{text}'")


def _merge_heroes(beats: Beats) -> list[list[int]]:
    """Clean captions have no hero tier: put hero words back into the line flow."""
    idx = sorted({i for ln in beats.lines for i in ln} | {h.word for h in beats.heroes})
    out, cur = [], []
    line_of = {i: k for k, ln in enumerate(beats.lines) for i in ln}
    prev_line = None
    for i in idx:
        k = line_of.get(i, prev_line)
        if cur and (k != prev_line or len(cur) >= 4) and i not in {h.word for h in beats.heroes}:
            out.append(cur)
            cur = []
        cur.append(i)
        prev_line = k
    if cur:
        out.append(cur)
    return out


def no_captions(ctx: Ctx, beats: Beats, intensity: str) -> None:
    _hide_burn_in(ctx)


def custom(ctx: Ctx, beats: Beats, intensity: str) -> None:
    """The client's own caption build (look, colour, finish, words on screen, placement): caption_system.custom."""
    from .caption_system import custom as run
    run(ctx, beats, intensity)


PRESETS: dict[str, Callable[[Ctx, Beats, str], None]] = {
    "custom": custom,
    "bold_pop": bold_pop,
    "behind_subject": behind_subject,
    "gold_heroes": gold_heroes,
    "clean_lower_third": clean_lower_third,
    "none": no_captions,
    "release_test": release_test,
}
