"""Apply a list of timeline operations in one go (e.g. a P1M1 edit plan written from a transcript in a cloud
session, without the engine). Times may be given as phrase anchors so the plan survives the base cut:

    {"$phrase": "lasts a lifetime", "edge": "start" | "end", "occurrence": 0, "offset": -0.05}

resolves to that phrase's timeline time (word timestamps from the project's transcripts) at the moment the step
runs. Plan file: {"name": "...", "steps": [{"op": "add_effect", "args": {...}, "why": "..."}, ...]}
(a bare list of steps is accepted too). All steps must succeed or nothing is saved."""
from __future__ import annotations

from typing import Any

from ..util import P1MError
from . import ops
from .schema import Timeline

NEEDS_TRANSCRIPTS = {"zoom_on_word", "tighten_pacing", "snap_to_beats"}
FORBIDDEN = {"find_words", "timeline_to_source", "source_to_timeline", "remap_events", "words_on_timeline"}


def resolve_anchors(obj: Any, tl: Timeline, transcripts: dict) -> Any:
    if isinstance(obj, dict):
        if "$phrase" in obj:
            hits = ops.find_words(tl, transcripts, obj["$phrase"])
            k = int(obj.get("occurrence", 0))
            if len(hits) <= k:
                raise P1MError(f"phrase not found on the timeline: {obj['$phrase']!r} (occurrence {k}, "
                               f"{len(hits)} found) - check the transcript / base cut")
            edge = obj.get("edge", "start")
            if edge not in ("start", "end"):
                raise P1MError(f"edge must be start or end, got {edge!r}")
            t = hits[k][edge] + float(obj.get("offset", 0.0))
            return round(min(max(t, 0.0), tl.duration), 3)
        return {k: resolve_anchors(v, tl, transcripts) for k, v in obj.items()}
    if isinstance(obj, list):
        return [resolve_anchors(v, tl, transcripts) for v in obj]
    return obj


def load_steps(plan: Any) -> list[dict]:
    steps = plan.get("steps") if isinstance(plan, dict) else plan
    if not isinstance(steps, list) or not steps:
        raise P1MError("plan needs a non-empty 'steps' list")
    for i, s in enumerate(steps):
        if not isinstance(s, dict) or "op" not in s:
            raise P1MError(f"step {i}: needs an 'op'")
    return steps


def apply_batch(tl: Timeline, transcripts: dict, plan: Any) -> tuple[Timeline, list[str]]:
    log = []
    for i, step in enumerate(load_steps(plan)):
        op = step["op"]
        fn = getattr(ops, op, None)
        if fn is None or op.startswith("_") or op in FORBIDDEN:
            raise P1MError(f"step {i}: unknown op {op}")
        args = resolve_anchors(step.get("args", {}), tl, transcripts)
        if op in NEEDS_TRANSCRIPTS:
            args["transcripts"] = transcripts
        try:
            res = fn(tl, **args)
        except P1MError:
            raise
        except Exception as e:  # validation errors etc. -> say which step
            raise P1MError(f"step {i} ({op}) failed: {e}") from e
        if isinstance(res, tuple):
            res, info = res
            log.append(f"step {i} {op}: {info}")
        if step.get("sfx"):  # sound cues on the first element this step added (plans can't know element ids)
            before = {g.id for g in tl.graphics}
            new = [g for g in res.graphics if g.id not in before]
            if not new:
                raise P1MError(f"step {i} ({op}): 'sfx' needs a step that adds a graphic")
            res = ops.update_graphic(res, new[0].id, {"sfx": step["sfx"]})
        tl = res
        shown = {k: v for k, v in args.items() if k != "transcripts"}
        log.append(f"step {i} {op} {shown}"[:240] + (f"  # {step['why']}" if step.get("why") else ""))
    return tl, log
