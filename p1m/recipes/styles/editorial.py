"""Editorial = P1M1 "Premium Editorial Reel" (skill p1m1): one hero word per idea in a high-contrast Didone serif
with the lavender vertical gradient behind the presenter's head, light white running captions at the chest, calm
blur-in entrances and a ~0.3 s blur-dissolve exit, restrained sound (no taps), natural airy look."""
from __future__ import annotations

from ...graphics.tokens import GRADIENTS
from .. import kit
from ..beats import INTENSITY, Beats, line_end
from ..captions import _hide_burn_in, chest_y
from ..context import Ctx
from .base import StyleSpec

LAVENDER = {"colors": GRADIENTS["lavender"], "angle": 180}
SERIF, SERIF_W = "Bodoni Moda", 700


def editorial_serif(ctx: Ctx, beats: Beats, intensity: str) -> None:
    _hide_burn_in(ctx)
    for ln in beats.lines:                                      # tier 3: light running captions, 1-3 words
        kit.micro_line(ctx, ln, line_end(ctx, ln, beats), y=chest_y(ctx, ln), size=0.062, font=kit.THIN_F,
                       weight=300, tap_db=None, why="running caption")
    for h in beats.heroes:                                      # tier 1: serif hero behind the head
        start = ctx.T(h.word) - 0.04
        hd = ctx.head_mean(start, h.until)
        width = min(h.width + 0.04, 0.9)
        size = kit.fit(h.text, width, SERIF, SERIF_W)
        y = min(max(hd.top + 0.02, 0.16), 0.32)
        x = min(max(hd.x, 0.05 + width / 2), 0.95 - width / 2)
        kit.word(ctx, h.text, start, h.until, x, y, size, font=SERIF, weight=SERIF_W,
                 grad=LAVENDER if h.accent else None, color=None if h.accent else kit.WHITE,
                 glow=None, layer="behind_subject", shadow=False, tracking=0.0,
                 enter=kit.mv("blur", 0.3 if intensity == "light" else 0.22, blur=18),
                 exit=kit.NONE if h.hold else kit.mv("blur", 0.3, "in_cubic", blur=16),
                 why=f"editorial hero: {h.text} (Didone serif, {'lavender' if h.accent else 'white'}) behind the head")
    _ = INTENSITY[intensity]


SPEC = StyleSpec(
    id="editorial", label="Editorial", skill="p1m1",
    captions_default="editorial_serif",
    captions_allowed=["editorial_serif", "clean_lower_third", "behind_subject", "custom", "none"],
    effects_default=["subtle_zoom"],
    own_captions={"editorial_serif": editorial_serif},
    punch_scale=1.06, texture=(0.12, 0.05),
)
