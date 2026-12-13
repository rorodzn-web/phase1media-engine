"""Style contract. A style = a signature look (grade, texture, layout, signature graphics) + a default caption
preset + which caption presets / effects it accepts. `build()` runs the same order for every style:

  1. style.before(ctx, beats, sel)   grade, texture, layout (e.g. a split plate)       - optional
  2. caption preset                  sel.captions, or the style's own when it is locked
  3. style.after(ctx, beats, sel)    signature graphics that sit over captions (pages) - optional
  4. effects                         sel.effects scaled by sel.intensity
  5. taps                            the word taps, collected by the caption preset (sound_rules)
  6. music snap                      where the music comes in after a quiet stretch (sound_rules)

Selections the style can't honour are swapped for its default and explained in ctx.notes (never silently)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

from .. import captions as cap
from .. import effects as fx
from .. import kit
from ..beats import Beats
from ..context import Ctx


@dataclass
class Selection:
    style: str
    captions: str | None = None          # None = the style's default
    effects: list[str] = field(default_factory=list)
    intensity: str = "balanced"
    caption_options: dict | None = None  # the 'custom' preset's choices (caption_system.Options)
    graphics: dict | None = None         # HQ Graphics step (graphics_pack.GraphicsOptions); None = no pack graphics


@dataclass
class StyleSpec:
    id: str
    label: str
    skill: str                           # the skill that holds the full recipe / judgement rules
    captions_default: str
    captions_allowed: list[str]
    effects_default: list[str]
    before: Callable[[Ctx, Beats, Selection], None] | None = None
    after: Callable[[Ctx, Beats, Selection], None] | None = None
    own_captions: dict[str, Callable[[Ctx, Beats, str], None]] = field(default_factory=dict)
    punch_scale: float | None = None     # style override of the intensity punch
    texture: tuple[float, float] = (0.16, 0.07)

    def caption_fn(self, cid: str):
        return self.own_captions.get(cid) or cap.PRESETS[cid]


def reset(ctx: Ctx) -> None:
    """The recipe owns the camera and the sound design: drop the planner's automatic camera moves and SFX from the
    base (the cut, captions text, colour and music stay)."""
    if ctx.tl.camera:
        ctx.S("remove_camera_moves", "the recipe sets the camera (planner moves removed)", start=0.0,
              end=round(ctx.end + 1, 3))
    for t in sorted({round(s.at, 3) for s in ctx.tl.audio.sfx}):
        ctx.S("remove_sfx_near", "the recipe sets the sound design (planner SFX removed)", t=t, tolerance=0.0005)


def build(spec: StyleSpec, ctx: Ctx, beats: Beats, sel: Selection) -> None:
    reset(ctx)
    if spec.before:
        spec.before(ctx, beats, sel)
    elif spec.texture:
        kit.texture(ctx, *spec.texture)
    if "face_track" in sel.effects:                  # plan every layout on the face-locked head
        if spec.id in ("swiss_split", "kb_fast"):
            ctx.notes.append(f"Face tracking doesn't fit the {spec.label} style (its own framing), so it was "
                             "skipped.")
        elif not ctx.enable_face_lock():
            ctx.notes.append("Face tracking: no face could be tracked in this footage, so it was skipped.")
    cid = sel.captions or spec.captions_default
    if cid not in spec.captions_allowed:
        ctx.notes.append(f"'{cid}' captions don't fit the {spec.label} style; used its own "
                         f"'{spec.captions_default}' captions instead.")
        cid = spec.captions_default
    spec.caption_fn(cid)(ctx, beats, sel.intensity)
    if spec.after:
        spec.after(ctx, beats, sel)
    if sel.graphics:
        from ..graphics_pack import build_graphics
        build_graphics(ctx, beats, sel.graphics)
    fx.apply(ctx, beats, sel.effects, sel.intensity, punch_scale=spec.punch_scale)
    kit.flush_taps(ctx)
    kit.music_snaps(ctx)
