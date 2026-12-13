"""Style recipes: turn the Editor app's selections (style, caption style, effects, intensity) plus a beat sheet
into one batch plan for a project - the reusable form of the owner-approved per-project make_plan.py scripts.

    from p1m.recipes import make_plan
    plan = make_plan("my-project", {"style": "page_cuts", "captions": "gold_heroes",
                                    "effects": ["subtle_zoom", "whip_pan"], "intensity": "balanced"})

CLI: `p1m recipe <project> --style page_cuts [--captions ...] [--effects a,b] [--intensity balanced]
[--beats beats.json] [--apply]`. Editorial judgement (hero words, pages) belongs in the beat sheet; without one,
auto_beats picks heroes heuristically (fine for preview loops and first drafts)."""
from __future__ import annotations

from pathlib import Path

from .beats import INTENSITY, auto_beats, load_beats, to_json
from .context import Ctx, load_ctx
from .styles import STYLES, Selection, build


def make_plan(project, selection: dict, beats: dict | None = None, version: int | None = None,
              ctx: Ctx | None = None) -> dict:
    if selection["style"] not in STYLES:
        raise KeyError(f"unknown style '{selection['style']}' (have: {', '.join(STYLES)})")
    eff = selection.get("effects")                     # None/missing = the style's defaults; [] = none chosen
    sel = Selection(style=selection["style"], captions=selection.get("captions"),
                    effects=list(STYLES[selection["style"]].effects_default if eff is None else eff),
                    intensity=selection.get("intensity", "balanced"),
                    caption_options=selection.get("caption_options"), graphics=selection.get("graphics"))
    if sel.intensity not in INTENSITY:
        raise KeyError(f"unknown intensity '{sel.intensity}' (have: {', '.join(INTENSITY)})")
    ctx = ctx or load_ctx(project, version)
    if sel.caption_options:
        from .caption_system import Options
        Options.from_dict(sel.caption_options)        # fail early on an unknown look / colour / placement
        ctx.caption_options = sel.caption_options
    if sel.graphics:                                   # HQ's Graphics step: a bad pick never fails the edit
        from .graphics_pack import GraphicsOptions
        try:
            GraphicsOptions.from_dict(sel.graphics)
        except (KeyError, ValueError, TypeError) as e:
            ctx.notes.append(f"Graphics choices ignored ({e}).")
            sel.graphics = None
    if not ctx.words:
        ctx.notes.append("No speech found in the timeline: captions and hero words were skipped.")
    b = load_beats(ctx, beats, sel.intensity)
    spec = STYLES[sel.style]
    build(spec, ctx, b, sel)
    return {"name": f"recipe {spec.label} / {sel.captions or spec.captions_default} / {sel.intensity}",
            "selection": sel.__dict__, "beats": to_json(b), "notes": ctx.notes, "steps": ctx.steps}


__all__ = ["make_plan", "load_ctx", "auto_beats", "STYLES", "INTENSITY", "Path"]
