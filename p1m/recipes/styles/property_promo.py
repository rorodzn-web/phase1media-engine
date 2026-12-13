"""Property Promo = the Phase1Media house style (skill phase1media-style) for listing / neighbourhood footage:
an extra-bold caps hero word behind the presenter (one accent colour family + white), thin running
micro-captions, flash transitions on scene changes, spoken-number stat graphics (only what is said, from
`p1m graphics suggest`), warm airy look. B-roll shots without speech carry no captions."""
from __future__ import annotations

import re

from .. import kit
from ..beats import INTENSITY, Beats, line_end
from ..captions import _hide_burn_in, chest_y
from ..context import Ctx
from .base import Selection, StyleSpec

PLUM = {"colors": ["#C59ACE", "#381849"], "angle": 180}       # measured luxe plum (premium-reel V9 / house V4)
LISTING = re.compile(r"\b(list(ed|ing)?|pric(e|ed)|asking|sold|offer(ed)?|bedrooms?|baths?|sq(uare)? ?f(ee)?t)\b",
                     re.I)


def property_hero(ctx: Ctx, beats: Beats, intensity: str) -> None:
    cfg = INTENSITY[intensity]
    _hide_burn_in(ctx)
    for ln in beats.lines:
        kit.micro_line(ctx, ln, line_end(ctx, ln, beats), y=chest_y(ctx, ln), size=0.06, font=kit.THIN_F,
                       weight=400, tap_db=None, why="running micro-caption")
    for h in beats.heroes:
        start = ctx.T(h.word) - 0.04
        hd = ctx.head_mean(start, h.until)
        width = min(h.width, 0.9)
        size = kit.fit(h.text, width, "Montserrat", 900)
        y = min(max(hd.top + 0.03, 0.14), 0.32)
        x = min(max(hd.x, 0.05 + width / 2), 0.95 - width / 2)
        ent, ext = kit.next_move(ctx)
        e = kit.word(ctx, h.text, start, h.until, x, y, size, font="Montserrat", weight=900,
                     grad=PLUM if h.accent else None, color=None if h.accent else kit.WHITE, layer="behind_subject",
                     enter=ent, exit=kit.NONE if h.hold else ext, tracking=-0.01,
                     why=f"house hero: {h.text} (Montserrat Black caps) behind the presenter")
        if h.accent:
            e["sfx"] = [{"on": "enter", "tag": "impact", "gain_db": cfg["impact_db"] - 2}]


def stat_graphics(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    """Spoken numbers -> data graphics, only with evidence from the dialogue (auto-safe suggestions)."""
    from ...graphics.suggest import suggest
    from ...util import read_json
    trs = {}
    for sid in ctx.project.meta.get("sources", {}):
        p = ctx.project.dir("transcripts") / f"{sid}.json"
        if p.exists():
            trs[sid] = read_json(p)
    for s in [s for s in suggest(ctx.tl, trs, has_track=ctx.has_subject_track()) if s.auto][:3]:
        # The suggester's price cues include "for"/"at" ("an investment of $9,997" became "Listed at $9,997" in the
        # R1 test): a price card only when the dialogue really talks about a listing price.
        if s.effect == "price_display" and not LISTING.search(s.evidence or ""):
            ctx.notes.append(f"Skipped a price card for \"{s.evidence}\": it isn't said to be a listing price.")
            continue
        ctx.S("add_effect", f"stat graphic from the dialogue: \"{s.evidence}\"", effect=s.effect, params=s.params)
        _yield_captions(ctx, s.start, s.end)


def _yield_captions(ctx: Ctx, a: float, b: float) -> None:
    """One text tier at a time: running captions step aside while a stat card holds the chest band."""
    keep = []
    for st in ctx.steps:
        e = st["args"].get("element") if st["op"] == "add_graphic" else None
        if e and e["reason"].startswith("running micro-caption") and e["start"] < b and e["end"] > a:
            continue
        keep.append(st)
    ctx.steps[:] = keep


SPEC = StyleSpec(
    id="property_promo", label="Property Promo", skill="phase1media-style",
    captions_default="property_hero",
    captions_allowed=["property_hero", "clean_lower_third", "behind_subject", "bold_pop", "custom", "none"],
    effects_default=["subtle_zoom", "flash"],
    own_captions={"property_hero": property_hero},
    after=stat_graphics, punch_scale=1.08, texture=(0.12, 0.05),
)
