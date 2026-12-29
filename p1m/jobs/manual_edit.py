"""Manual edits from the app's timeline editor (plan R8, docs/TIMELINE_EDITOR_PLAN.md §4 E1).

The app never sends a timeline: it sends the list of edit steps the person made, against the timeline version it
showed them (`manual_edit.base_version`). Each step is checked against an allow-list (op name, argument names, no
file paths - sound effects come from the licensed library by id), then all steps are applied as ONE new timeline
version and rendered: a sound-only change reuses the base version's picture (`remux-audio`, seconds); anything
else renders through the incremental pipeline. No Claude involved - this is deterministic.

Payload: a normal v2 `video_edit` payload with "job": "manual_edit" and
    "manual_edit": {"base_version": 13, "steps": [{"op": "set_caption_text", "args": {...}}, ...],
                    "summary": "optional text for the delivery message"}"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..project import ENGINE_ROOT, Project
from ..util import P1MError

MAX_STEPS = 500
MAX_ARGS_BYTES = 64 * 1024

# op -> allowed argument names (required ones are enforced by the op itself)
ALLOWED: dict[str, set[str]] = {
    # main video track
    "split_clip": {"clip_id", "at"},
    "move_clip": {"clip_id", "index"},
    "trim_clip": {"clip_id", "src_in", "src_out"},
    "remove_clip": {"clip_id"},
    "set_clip_speed": {"clip_id", "speed", "ramp"},
    "set_transition": {"kind", "clip_id", "at", "duration", "color"},
    "set_clip_volume": {"clip_id", "gain_db", "muted"},
    # camera (punch-ins / zooms)
    "add_camera_move": {"kind", "start", "end", "reason", "to_scale", "from_scale", "anchor", "easing", "ramp"},
    "remove_camera_moves": {"start", "end"},
    # captions
    "set_caption_text": {"item_id", "words"},
    "set_caption_timing": {"item_id", "start", "end"},
    "set_caption_item_style": {"item_id", "style"},
    "set_caption_style": None,                    # any CaptionStyle field (validated by the schema)
    "hide_captions": {"start", "end", "item_ids", "show"},
    "split_caption": {"item_id", "before_word"},
    "merge_captions": {"item_ids"},
    "shift_caption": {"item_id", "delta"},
    # audio
    "set_music_gain": {"music_id", "gain_db"},
    "update_music": {"music_id", "start", "src_in", "duration", "gain_db", "fade_in", "fade_out", "muted", "lane"},
    "update_sfx": {"sfx_id", "at", "gain_db", "fade_in", "fade_out", "pitch", "muted", "lane"},
    "remove_sfx": {"sfx_id"},
    "add_sfx": {"sfx", "at", "gain_db"},          # `sfx` = library file id, e.g. "real/swoosh_air_qubodup.mp3"
    # graphics
    "update_graphic": {"id", "changes"},
    "shift_graphic": {"id", "delta"},
    "remove_graphic": {"id"},
}
GRAPHIC_KEYS = {"start", "end", "x", "y", "scale", "rotation", "opacity", "lane", "z", "layer", "enter", "exit",
                "keyframes", "props", "style"}
FORBIDDEN_KEYS = {"path", "src", "file", "url", "lut", "input_lut", "texture", "mask", "proxy", "image", "video",
                  "font_file"}


def _walk_keys(x: Any, where: str) -> None:
    if isinstance(x, dict):
        for k, v in x.items():
            if str(k).lower() in FORBIDDEN_KEYS:
                raise P1MError(f"{where}: '{k}' can't be set from the app (no file references)")
            _walk_keys(v, f"{where}.{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            _walk_keys(v, f"{where}[{i}]")


def library_sfx() -> dict[str, dict]:
    """Licensed library sounds the app may add: {file id: index entry}."""
    idx = ENGINE_ROOT / "library" / "sfx" / "index.json"
    if not idx.exists():
        return {}
    data = json.loads(idx.read_text(encoding="utf-8"))
    entries = data if isinstance(data, list) else data.get("sounds", [])
    out = {e["file"]: e for e in entries
           if e.get("file") and e.get("license") and "recording" not in (e.get("tags") or [])}
    from ..sound_rules import owner_index                 # the owner's own sounds, where this machine has them
    out.update(owner_index())
    return out


def validate_steps(steps: Any) -> list[dict]:
    """Allow-list check; returns batch steps ready for `apply_batch` (library ids turned into engine paths)."""
    if not isinstance(steps, list) or not steps:
        raise P1MError("manual_edit.steps must be a non-empty list")
    if len(steps) > MAX_STEPS:
        raise P1MError(f"too many edit steps ({len(steps)} > {MAX_STEPS})")
    sounds = None
    out = []
    for i, st in enumerate(steps):
        if not isinstance(st, dict) or not isinstance(st.get("op"), str):
            raise P1MError(f"step {i}: needs an 'op'")
        op, args = st["op"], st.get("args") or {}
        if op not in ALLOWED:
            raise P1MError(f"step {i}: '{op}' isn't a timeline-editor operation")
        if not isinstance(args, dict) or len(json.dumps(args)) > MAX_ARGS_BYTES:
            raise P1MError(f"step {i}: args must be a small object")
        allowed = ALLOWED[op]
        if allowed is not None and set(args) - allowed:
            raise P1MError(f"step {i} ({op}): unexpected argument(s) {sorted(set(args) - allowed)}")
        if op == "add_sfx":
            sounds = library_sfx() if sounds is None else sounds
            sid = args.get("sfx")
            if sid not in sounds and str(sid).startswith("owner/"):
                from ..sound_rules import fallback_for          # owner sound missing here (cloud): its CC0 stand-in
                sid = fallback_for(sid) or sid
            if sid not in sounds:
                raise P1MError(f"step {i}: '{sid}' isn't a licensed library sound")
            args = {"path": f"library/sfx/{sid}", "at": args.get("at"), "gain_db": args.get("gain_db", -14.0),
                    "tag": (sounds[sid].get("tags") or [None])[0], "reason": "manual edit"}
            out.append({"op": op, "args": args})
            continue
        _walk_keys(args, f"step {i} ({op})")
        if op == "update_graphic":
            bad = set((args.get("changes") or {})) - GRAPHIC_KEYS
            if bad:
                raise P1MError(f"step {i}: graphics can't change {sorted(bad)} from the app")
        if op == "add_camera_move":
            args = {"reason": "manual edit", **args}
        out.append({"op": op, "args": args})
    return out


def apply_manual(slug: "str | Project", base_version: int, steps: Any, *, log=print) -> dict:
    """Apply validated steps on `base_version` -> one new head version. Returns {version, base, diff,
    picture_changed, steps}."""
    from ..render.remux import picture_diff
    from ..timeline.batch import apply_batch
    from ..timeline.store import TimelineStore
    batch = validate_steps(steps)
    proj = slug if isinstance(slug, Project) else Project.open(slug)
    store = TimelineStore(proj)
    if base_version not in store.versions():
        raise P1MError(f"timeline version {base_version} isn't on this machine")
    base = store.load(base_version)
    tl, _ = apply_batch(base, {}, {"name": "manual edit", "steps": batch})
    new = store.save(tl, f"manual edit from the app: {len(batch)} change(s) on v{base_version}")
    diff = store.diff(base_version, new.version)
    log(f"  [manual] v{base_version} -> v{new.version}: {len(batch)} step(s), {len(diff)} change(s)")
    return {"version": new.version, "base": base_version, "diff": diff,
            "picture_changed": bool(picture_diff(base, new)), "steps": len(batch)}


def restore_project(job, *, log=print) -> Project:
    """The project folder from the original job, or (cloud) its pushed state plus the same clips re-downloaded."""
    import re
    import shutil
    from ..bundle import import_bundle
    from . import _download, download_broll, job_dir, state_pull
    try:
        return Project.open(job.slug)
    except Exception:  # noqa: BLE001
        pass
    st = state_pull(job.project_id, log=log)
    if st is None:
        raise P1MError("this edit's project isn't on this machine and the app has no saved state for it")
    man = json.loads((st / "manifest.json").read_text(encoding="utf-8")) if (st / "manifest.json").exists() else {}
    files = [Path(s["file"]).name for s in (man.get("sources") or {}).values() if s.get("file")]
    (st / "footage").mkdir(exist_ok=True)
    for k, c in enumerate(job.clips):
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(c.get("name") or f"clip{k + 1}.mp4"))
        name = f"{int(c.get('order', k + 1)):02d}_{safe}"
        dest = st / "footage" / name
        if name in files or not files:
            if not dest.exists():
                _download(c["url"], dest, c.get("size"))
    extra = download_broll(job, st, log)
    for f in extra:                                # an extra shot the edit used as a source
        if f.name in files:
            shutil.copy2(f, st / "footage" / f.name)
    proj = import_bundle(st, log=log)
    if proj.root.name != job.slug:                 # keep the job's slug so later steps find it
        target = proj.root.parent / job.slug
        if not target.exists():
            shutil.move(str(proj.root), str(target))
        proj = Project.open(job.slug)
    if extra:
        shutil.copytree(st / "broll", proj.root / "broll", dirs_exist_ok=True)
    log(f"  [manual] restored {job.slug} from the saved state ({job_dir(job.project_id).name})")
    return proj


def run_manual(project_id: str, *, log=print) -> Path:
    """Whole manual-edit job: restore, apply, render (or remux), deliver, editor pack, state push."""
    from . import SupersededError, deliver, load_job, overall, render_job, report, require_version, state_push
    from . import editor_pack
    job = load_job(project_id)
    require_version(job)
    me = job.raw.get("manual_edit") or {}
    try:
        base = int(me.get("base_version"))
    except (TypeError, ValueError):
        raise P1MError("manual_edit.base_version is missing") from None
    try:
        report(job, "editing", "Applying your changes.", overall("editing", 0.1))
        proj = restore_project(job, log=log)
        res = apply_manual(job.slug, base, me.get("steps"), log=log)
        report(job, "editing", f"{res['steps']} change(s) applied.", overall("editing", 1.0))
        base_video = proj.dir("exports") / f"{job.slug}_v{base:04d}_final.mp4"
        if not res["picture_changed"] and base_video.exists():
            from ..render.remux import remux_audio
            from ..timeline.store import TimelineStore
            st = TimelineStore(proj)
            report(job, "rendering", "Only the sound changed: remixing it.", overall("rendering", 0.3))
            target = proj.dir("exports") / f"{job.slug}_v{res['version']:04d}_final.mp4"
            out = remux_audio(st.load(res["version"]), st.load(base), base_video, target, proj.root)
            if not out["validation"]["ok"]:
                raise P1MError("sound remix QA failed")
            video = Path(out["output"])
        else:
            r = render_job(project_id, final=True, log=log)
            video = Path(r.get("output") or proj.dir("exports") / f"{job.slug}_v{res['version']:04d}_final.mp4")
        summary = str(me.get("summary") or f"Manual edit: {res['steps']} change(s) applied (version "
                                              f"{res['version']}).")[:500]
        deliver(project_id, video, summary)
        try:
            editor_pack.publish(job, editor_pack.build(job.slug, res["version"], log=log), log=log)
        except SupersededError:
            raise
        except Exception as e:  # noqa: BLE001 - the video is delivered; a missing pack only hides the editor
            log(f"  [pack] editor pack failed: {e}")
        state_push(project_id, log=log)
        return video
    except SupersededError:
        raise
    except Exception as e:
        report(job, "failed", f"Couldn't apply the manual edit: {str(e)[:300]}")
        raise
