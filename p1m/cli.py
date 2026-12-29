"""p1m - Phase1Media editing engine command line.

    p1m doctor                              inspect hardware/software, recommend model settings
    p1m init <project>                      create a project
    p1m ingest <project> <files/dirs...>    register originals (read-only), probe, detect log, build proxies
    p1m analyze <project>                   contact sheets, shot changes, audio levels/beats, dialogue report
    p1m transcribe <project> [--import f]   word-level transcripts (faster-whisper) - cached
    p1m plan <project> --preset <name>      first-cut timeline from analysis + preset
    p1m timeline <project> show|history|diff|revert|validate|ops
    p1m render <project> [--final]          draft (proxy, 960px) or final render + automatic QA
    p1m captions <project>                  export SRT/VTT/ASS sidecars for the current timeline
    p1m validate <file> --project <p>       QA an existing render against a timeline
    p1m schema                              write schema/timeline.schema.json
    p1m demo                                build the synthetic demo project and render it
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import click

from .project import ENGINE_ROOT, LIBRARY_ROOT, PRESETS_ROOT, Project
from .util import P1MError, read_json, write_json


def _transcripts(proj: Project) -> dict[str, dict]:
    out = {}
    for sid in proj.meta["sources"]:
        p = proj.dir("transcripts") / f"{sid}.json"
        if p.exists():
            out[sid] = read_json(p)
    return out


@click.group()
def main() -> None:
    """Phase1Media AI video editing engine."""


@main.command()
@click.option("--json", "as_json", is_flag=True)
def doctor(as_json: bool) -> None:
    from .env.doctor import format_report, inspect
    r = inspect()
    click.echo(json.dumps(r, indent=2) if as_json else format_report(r))


@main.command()
@click.argument("name")
def init(name: str) -> None:
    p = Project.create(name)
    click.echo(f"Project ready: {p.root}")


@main.command()
@click.argument("project")
@click.argument("files", nargs=-1, required=True)
@click.option("--copy", is_flag=True, help="Copy originals into footage/ instead of symlinking")
@click.option("--proxy-height", default=720, show_default=True)
@click.option("--reference", is_flag=True, help="Register as reference videos (style analysis)")
def ingest(project: str, files: tuple[str, ...], copy: bool, proxy_height: int, reference: bool) -> None:
    from .media.ingest import ingest as do_ingest
    proj = Project.open(project)
    for e in do_ingest(proj, list(files), copy=copy, proxy_height=proxy_height,
                       kind="reference" if reference else "footage"):
        v = (e["probe"].get("video") or {})
        col = e.get("color") or {}
        click.echo(f"  {e['id']}: {v.get('width')}x{v.get('height')} {v.get('fps')}fps {v.get('codec')} "
                   f"{v.get('bit_depth')}-bit, {e['duration']:.1f}s, colour={col.get('profile')} "
                   f"({col.get('source')}, conf {col.get('confidence')}) proxy={e.get('proxy')}")
        prof = col.get("profile", "rec709")
        if prof in ("hlg", "pq") and col.get("source") == "stream-tags":
            click.echo(f"    i {e['id']} is HDR ({prof}): `p1m plan` sets input_transform=hdr_to_sdr "
                       f"(BT.2390 tonemap to Rec.709). Disable with set_input_transform if unwanted.")
        elif prof not in ("rec709",):
            args = json.dumps({"source": e["id"], "lut": "/path/to/camera_log_to_709.cube"})
            click.echo(f"    ! {e['id']} looks like {prof}: after planning attach the camera maker's conversion LUT:\n"
                       f"      p1m timeline apply {project} set_input_lut '{args}'")


@main.command()
@click.argument("project")
@click.option("--source", "only", multiple=True)
@click.option("--force", is_flag=True)
@click.option("--sheet-frames", default=16, show_default=True)
@click.option("--track/--no-track", default=True, show_default=True,
              help="Subject + face tracking (GPU keypoint detector) for reframing, masks and tracked graphics")
def analyze(project: str, only: tuple[str, ...], force: bool, sheet_frames: int, track: bool) -> None:
    from .analysis.audio import analyze_audio, load_audio, rms_db
    from .analysis.dialogue import analyze_dialogue
    from .analysis.scenes import detect_cuts, shots_from_cuts
    from .media.frames import contact_sheet
    from .util import cached_json, params_key
    proj = Project.open(project)
    trs = _transcripts(proj)
    for sid, s in proj.meta["sources"].items():
        if only and sid not in only:
            continue
        media = proj.resolve(s["proxy"]) if s.get("proxy") else Path(s["original"])
        key = params_key(s["fingerprint"], "analysis-v1", sheet_frames)
        cache = proj.dir("cache") / f"analysis_{sid}_{key}.json"

        def compute() -> dict:
            rep: dict = {"source": sid, "probe": s["probe"], "color": s.get("color")}
            if s["has_video"]:
                cuts = detect_cuts(media)
                rep["shots"] = shots_from_cuts(cuts, s["duration"])
                rep["contact_sheet"] = contact_sheet(media, s["duration"], proj.dir("frames") / sid,
                                                     count=sheet_frames, label=sid)["sheet"]
            if s["has_audio"]:
                rep["audio"] = analyze_audio(media, music=not s["has_video"])
            return rep
        rep, cached = cached_json(cache, compute, force)
        if track and s["has_video"]:
            from .analysis.tracking import track_subject
            tcache = proj.dir("cache") / f"track_{sid}_{params_key(s['fingerprint'], 'track-v1', 6)}.json"
            # tracks come from the proxy (fast decode); coordinates are normalised so they apply to the original
            rep["track"], _ = cached_json(tcache, lambda: track_subject(media, 0.0, s["duration"], fps=6), force)
        if sid in trs and s["has_audio"]:
            x = load_audio(media, 50000)
            _, db = rms_db(x, 50000, 0.02)
            rep["dialogue"] = analyze_dialogue(trs[sid], db, source_duration=s["duration"])
        write_json(proj.dir("analysis") / f"{sid}.report.json", rep)
        d = rep.get("dialogue") or {}
        tr_n = sum(1 for x in (rep.get("track") or {}).get("samples", []) if x.get("person"))
        click.echo(f"  {sid}: {'cached ' if cached else ''}shots={len(rep.get('shots', []))} tracked={tr_n} "
                   f"loudness={rep.get('audio', {}).get('loudness', {}).get('integrated_lufs')} LUFS "
                   f"silences={len(rep.get('audio', {}).get('silences', []))} "
                   f"fillers={len(d.get('fillers', []))} retakes={len(d.get('retakes', []))} "
                   f"-> analysis/{sid}.report.json")


@main.command("facelock")
@click.argument("project")
@click.option("--source", "only", multiple=True)
@click.option("--force", is_flag=True)
def facelock_cmd(project, only, force) -> None:
    """Per-frame nose path (face-lock camera / captions that follow the head). Renders compute it on demand; run
    this to precompute it and see how much zoom a full lock needs."""
    from .analysis.facelock import load_or_compute
    from .render.camera import lock_zoom_needed
    proj = Project.open(project)
    for sid, s in proj.meta["sources"].items():
        if (only and sid not in only) or not s.get("has_video"):
            continue
        media = proj.resolve(s["proxy"]) if s.get("proxy") else Path(s["original"])
        d = load_or_compute(proj.dir("analysis"), sid, media, log=click.echo, force=force)
        pts = [(q[1], q[2]) for q in d["samples"]]
        lost = sum(1 for q in d["samples"] if not q[4])
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        v = (s.get("probe") or {}).get("video") or {}
        z = lock_zoom_needed(v.get("width") or 1080, v.get("height") or 1920, 1080, 1920, pts, (0.5, 0.42)) \
            if v.get("width") else None
        click.echo(f"  {sid}: {len(pts)} frames ({d['detections']} detections, {lost} far from a detection); "
                   f"nose x {min(xs):.3f}-{max(xs):.3f}, y {min(ys):.3f}-{max(ys):.3f}"
                   + (f"; a full lock at (0.5, 0.42) in 9:16 needs zoom {z:.3f}" if z else ""))


@main.command("track-point")
@click.argument("project")
@click.argument("source")
@click.argument("point_id")
@click.option("--t", "t", type=float, required=True, help="source seconds where the feature is visible")
@click.option("--x", type=float, required=True, help="normalised x of the feature at --t")
@click.option("--y", type=float, required=True, help="normalised y of the feature at --t")
@click.option("--from", "t0", type=float, default=None, help="track from (source s; default: source start)")
@click.option("--to", "t1", type=float, default=None, help="track to (source s; default: source end)")
def track_point_cmd(project, source, point_id, t, x, y, t0, t1) -> None:
    """Track a feature (for motion-tracked labels/callouts: graphics track target 'point:<POINT_ID>')."""
    from .analysis.points import save_point, track_point
    proj = Project.open(project)
    s = proj.source(source)
    tr = track_point(Path(s["original"]), t, x, y, t0 if t0 is not None else 0.0,
                     t1 if t1 is not None else s["duration"])
    save_point(proj.dir("analysis"), source, point_id, tr)
    click.echo(f"  tracked '{point_id}' over {len(tr['samples'])} frames, {tr['lost_frames']} lost "
               f"-> analysis/{source}.points.json (use track target 'point:{point_id}')")


@main.command()
@click.argument("project")
@click.option("--model", default=None, help="faster-whisper model (default from `p1m doctor`)")
@click.option("--device", default="auto")
@click.option("--compute-type", default="default")
@click.option("--language", default="en")
@click.option("--import", "import_file", type=click.Path(exists=True), help="Import a whisper/WhisperX JSON")
@click.option("--source", "only", multiple=True)
@click.option("--force", is_flag=True)
def transcribe(project, model, device, compute_type, language, import_file, only, force) -> None:
    from .analysis.transcribe import FasterWhisperTranscriber, import_transcript, transcribe_source
    proj = Project.open(project)
    sources = {k: v for k, v in proj.meta["sources"].items() if v["has_audio"] and (not only or k in only)}
    if import_file:
        if len(sources) != 1:
            raise click.UsageError("--import needs exactly one --source")
        sid = next(iter(sources))
        write_json(proj.dir("transcripts") / f"{sid}.json", {**import_transcript(Path(import_file)), "source": sid})
        click.echo(f"  imported transcript for {sid}")
        return
    if model is None:
        from .env.doctor import inspect
        rec = inspect()["recommendations"]["whisper"]
        model, device, compute_type = rec["model"], rec["device"], rec["compute_type"]
    tr = FasterWhisperTranscriber(model, device, compute_type, second_listen=_has_cuda(device))
    for sid, s in sources.items():
        res, cached = transcribe_source(Path(s["original"]), proj.dir("cache"), tr, language, force)
        write_json(proj.dir("transcripts") / f"{sid}.json", {**res, "source": sid})
        n = sum(len(x["words"]) for x in res["segments"])
        click.echo(f"  {sid}: {n} words ({'cached' if cached else model})")
        if res.get("review"):
            click.echo(f"  {sid}: {len(res['review'])} doubtful word(s): settle them with `p1m words {project}`")


def _has_cuda(device: str) -> bool:
    """The second listen doubles the listening time: fine on a GPU, too slow on the CPU-only routine."""
    if device == "cpu":
        return False
    from .env.doctor import cuda_device_count
    return cuda_device_count() > 0


@main.command("words")
@click.argument("project")
@click.option("--fix", nargs=2, multiple=True, metavar="N TEXT", help="write the right word(s) for doubt N")
@click.option("--keep", type=int, multiple=True, metavar="N", help="doubt N was heard right")
def words_cmd(project, fix, keep) -> None:
    """The doubtful words of the transcript, and settling them. Do this BEFORE the recipe draws the captions."""
    from .analysis.transcribe import all_words, settle_word
    from .captions.build import rebuild_captions
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    trs = _transcripts(proj)
    doubts = [(sid, k) for sid in sorted(trs) for k in range(len(trs[sid].get("review") or []))]
    todo = [(int(n), t) for n, t in fix] + [(n, None) for n in keep]
    for n, text in todo:
        if not 1 <= n <= len(doubts):
            raise click.UsageError(f"there is no doubt {n} (1..{len(doubts)})")
        sid, k = doubts[n - 1]
        trs[sid] = settle_word(trs[sid], k, text)
        write_json(proj.dir("transcripts") / f"{sid}.json", trs[sid])
    if fix:
        st = TimelineStore(proj)
        tl = st.load()
        if tl.graphics:
            click.echo("  the captions are already drawn: apply the recipe again on the cut without graphics, or "
                       "change the drawn word with update_graphic and set_caption_text")
        else:
            new = st.save(rebuild_captions(tl, trs), "transcript corrections")
            click.echo(f"  captions rebuilt: v{new.version}")
    for n, (sid, k) in enumerate(doubts, 1):
        r = trs[sid]["review"][k]
        ws = all_words(trs[sid])
        before = " ".join(w["text"] for w in ws if w["end"] <= r["start"] + 1e-3)[-60:]
        after = " ".join(w["text"] for w in ws if w["start"] >= r["end"] - 1e-3)[:40]
        alt = f" | second listen: \"{r['alt']}\"" if r.get("alt") is not None else ""
        state = {"open": "OPEN ", "kept": "kept ", "fixed": "fixed"}[r["status"]]
        click.echo(f"  {n}. [{state}] {sid} {r['start']:.2f}s  ...{before} [{r.get('fixed') or r['heard']}] {after}..."
                   f"{alt}  ({r['why']})")
    if not doubts:
        click.echo("  no doubtful words")


@main.command()
@click.argument("project")
@click.option("--preset", default="talking_head_high_retention", show_default=True)
@click.option("--source", "only", multiple=True, help="Sources in edit order (default: all, ingest order)")
@click.option("--music", type=click.Path(exists=True))
@click.option("--music-license", default=None, help="Usage-rights note for the music track")
def plan(project, preset, only, music, music_license) -> None:
    from .plan import build_timeline, load_preset
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    srcs = proj.meta["sources"]
    order = list(only) if only else [k for k, v in srcs.items() if v["has_video"]]
    sources = {k: srcs[k] for k in order}
    pr = load_preset(preset)
    tl, reports = build_timeline(proj.root.name, sources, _transcripts(proj), pr, music, music_license)
    tl = TimelineStore(proj).save(tl, f"auto plan with preset {preset}")
    for sid, r in reports.items():
        write_json(proj.dir("analysis") / f"{sid}.dialogue.json", r)
    click.echo(f"  timeline v{tl.version}: {len(tl.clips)} clips, {tl.duration:.2f}s, "
               f"{len(tl.camera)} camera moves, {len(tl.captions.items)} caption pages, {len(tl.audio.sfx)} sfx")
    _echo_cuts(proj)


def _echo_cuts(proj) -> None:
    from .analysis.dialogue import cut_lines
    for f in sorted(proj.dir("analysis").glob("*.dialogue.json")):
        for line in cut_lines(json.loads(f.read_text(encoding="utf-8"))):
            click.echo(f"  {f.name.split('.')[0]}: {line}")


@main.command()
@click.argument("project")
def cuts(project) -> None:
    """What the first cut removed (retakes, fillers) and similar sentences it kept for you to judge."""
    _echo_cuts(Project.open(project))


@main.group()
def timeline() -> None:
    """Inspect and edit versioned timelines."""


def _store(project: str):
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    return proj, TimelineStore(proj)


@timeline.command("show")
@click.argument("project")
@click.option("--version", "-v", type=int)
@click.option("--json", "as_json", is_flag=True)
def tl_show(project, version, as_json) -> None:
    from .util import fmt_tc
    _, st = _store(project)
    tl = st.load(version)
    if as_json:
        click.echo(tl.model_dump_json(indent=2))
        return
    click.echo(f"v{tl.version} '{tl.meta.message}' {tl.output.width}x{tl.output.height}@{tl.output.fps} "
               f"{tl.duration:.2f}s preset={tl.meta.preset}")
    for c, s in zip(tl.clips, tl.clip_starts()):
        click.echo(f"  clip {c.id} {fmt_tc(s)} {c.source}[{c.src_in:.2f}-{c.src_out:.2f}]")
    for m in tl.camera:
        click.echo(f"  cam  {m.id} {fmt_tc(m.start)}-{fmt_tc(m.end)} {m.kind} x{m.to_scale} ({m.reason})")
    for it in tl.captions.items:
        click.echo(f"  cap  {it.id} {fmt_tc(it.start)} {' '.join(w.text for w in it.words)}")
    for m in tl.audio.music:
        click.echo(f"  mus  {m.id} {fmt_tc(m.start)} {Path(m.path).name} {m.gain_db} dB duck={m.duck.enabled}")
    for e in tl.audio.sfx:
        click.echo(f"  sfx  {e.id} {fmt_tc(e.at)} {Path(e.path).name} {e.gain_db} dB ({e.reason})")


@timeline.command("history")
@click.argument("project")
def tl_history(project) -> None:
    _, st = _store(project)
    for h in st.history():
        click.echo(f"  v{h['version']:<4} {h['created']}  {h['message']}")


@timeline.command("diff")
@click.argument("project")
@click.argument("a", type=int)
@click.argument("b", type=int)
def tl_diff(project, a, b) -> None:
    _, st = _store(project)
    click.echo("\n".join(st.diff(a, b)) or "(no differences)")


@timeline.command("revert")
@click.argument("project")
@click.argument("version", type=int)
def tl_revert(project, version) -> None:
    _, st = _store(project)
    click.echo(f"  saved v{st.revert(version).version} (copy of v{version})")


@timeline.command("validate")
@click.argument("file", type=click.Path(exists=True))
def tl_validate(file) -> None:
    from .timeline.schema import Timeline
    tl = Timeline.model_validate(read_json(file))
    click.echo(f"valid: {len(tl.clips)} clips, {tl.duration:.2f}s")


@timeline.command("apply")
@click.argument("project")
@click.argument("op")
@click.argument("args_json", default="{}")
@click.option("-m", "--message", default=None)
def tl_apply(project, op, args_json, message) -> None:
    """Apply a timeline operation, e.g.
    p1m timeline apply demo zoom_on_word '{"query":"price","kind":"push_in","scale":1.1}'
    ARGS_JSON may be @path/to/args.json (robust on Windows PowerShell, which mangles quoted JSON with spaces)."""
    from .timeline import ops
    proj, st = _store(project)
    tl = st.load()
    fn = getattr(ops, op, None)
    if fn is None or op.startswith("_") or op in ("find_words", "timeline_to_source", "source_to_timeline"):
        raise click.UsageError(f"unknown op {op}")
    if args_json.startswith("@"):
        args_json = Path(args_json[1:]).read_text(encoding="utf-8-sig")
    kwargs = json.loads(args_json)
    if op in ("zoom_on_word", "tighten_pacing", "snap_to_beats"):
        kwargs["transcripts"] = _transcripts(proj)
    res = fn(tl, **kwargs)
    if isinstance(res, tuple):
        res, info = res
        click.echo(f"  {info}")
    new = st.save(res, message or f"{op} {args_json}")
    click.echo(f"  saved v{new.version}")
    click.echo("\n".join("  " + d for d in st.diff(tl.version, new.version)[:40]))


@timeline.command("batch")
@click.argument("project")
@click.argument("plan_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--dry-run", is_flag=True, help="resolve and validate every step, save nothing")
@click.option("-m", "--message", default=None)
def tl_batch(project, plan_file, dry_run, message) -> None:
    """Apply a plan of ops in one version (e.g. a P1M1 edit plan made in a cloud session). Times may be phrase
    anchors: {"$phrase": "lasts a lifetime", "edge": "start", "offset": -0.05}. All-or-nothing."""
    from .timeline.batch import apply_batch
    proj, st = _store(project)
    tl = st.load()
    plan = json.loads(Path(plan_file).read_text(encoding="utf-8-sig"))
    res, log = apply_batch(tl, _transcripts(proj), plan)
    click.echo("\n".join("  " + line for line in log))
    if dry_run:
        click.echo("  dry run: nothing saved")
        return
    name = plan.get("name") if isinstance(plan, dict) else None
    new = st.save(res, message or f"batch {name or Path(plan_file).name} ({len(log)} steps)")
    click.echo(f"  saved v{new.version}")
    click.echo("\n".join("  " + d for d in st.diff(tl.version, new.version)[:40]))


@timeline.command("find")
@click.argument("project")
@click.argument("query")
def tl_find(project, query) -> None:
    from .timeline.ops import find_words
    proj, st = _store(project)
    for h in find_words(st.load(), _transcripts(proj), query):
        click.echo(f"  {h['start']:.2f}-{h['end']:.2f}s  {h['text']}")


@main.command()
@click.argument("project")
@click.option("--final", is_flag=True, help="Full resolution from originals")
@click.option("--version", "-v", type=int)
@click.option("--out", type=click.Path())
def render(project, final, version, out) -> None:
    from .render.pipeline import render as do_render
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    tl = TimelineStore(proj).load(version)
    mode = "final" if final else "draft"
    target = Path(out) if out else (proj.dir("exports" if final else "previews") /
                                    f"{proj.root.name}_v{tl.version:04d}_{mode}.mp4")
    info = {sid: s["probe"] for sid, s in proj.meta["sources"].items() if sid in tl.sources}
    res = do_render(tl, target, proj.root, mode=mode, workdir=proj.dir("cache") / f"render_v{tl.version}",
                    source_info=info)
    click.echo(f"  -> {res['output']} ({res['seconds']}s)")
    if not res["validation"]["ok"]:
        sys.exit(2)


@main.command("analyze-ref")
@click.argument("video", type=click.Path(exists=True, dir_okay=False))
@click.option("--out", "out_dir", type=click.Path(file_okay=False), default=None,
              help="default: references/_analysis/<video name>")
@click.option("--ocr-fps", default=4.0, show_default=True)
@click.option("--no-transcribe", is_flag=True)
@click.option("--motion-only", is_flag=True,
              help="re-measure entrances / exits on an existing style.json (keeps OCR, colours, timing)")
def analyze_ref(video, out_dir, ocr_fps, no_transcribe, motion_only) -> None:
    """Analyse a reference reel -> style.json + findings.md + contact sheets (P5). Measured: cuts, OCR'd text
    events with colours/gradients/size/placement, entrance / exit motion, caption timing vs speech, SFX
    candidates."""
    from .analysis.reference import analyze_reference, remeasure_motion
    v = Path(video)
    out = Path(out_dir) if out_dir else ENGINE_ROOT / "references" / "_analysis" / v.stem
    if motion_only:
        remeasure_motion(v, out, log=click.echo)
        return
    analyze_reference(v, out, ocr_fps=ocr_fps, transcribe=not no_transcribe, log=click.echo)


@main.group("ref-board")
def ref_board_cmd() -> None:
    """Style boards from a liked reel: download it, extract and measure every frame, render the board."""


@ref_board_cmd.command("fetch")
@click.argument("url")
@click.option("--temp", "temp_root", type=click.Path(file_okay=False), default=None,
              help="default: Z:/Phase1Media-Editor/References/_temp")
@click.option("--no-analyze", is_flag=True, help="skip the OCR / transcript / text-motion pass (analyze-ref)")
def ref_board_fetch(url, temp_root, no_analyze) -> None:
    """Download a public reel (Instagram, TikTok, YouTube Shorts) and measure every frame: cuts and transition
    types, per-shot zooms / punch-ins / shake, grade stats, every-frame contact sheets, plus analyze-ref."""
    from .analysis.refboard import TEMP_ROOT, fetch_and_measure
    d = fetch_and_measure(url, Path(temp_root) if temp_root else TEMP_ROOT, analyze=not no_analyze,
                          log=click.echo)
    click.echo(f"  -> {d}")


@ref_board_cmd.command("render")
@click.argument("board_json", type=click.Path(exists=True, dir_okay=False))
@click.option("--out", "out_dir", type=click.Path(file_okay=False), default=None)
def ref_board_render(board_json, out_dir) -> None:
    """Final check + render: board.html, style_guide.md, style_tokens.json next to board.json."""
    from .analysis.refboard import render_board
    rep = render_board(Path(board_json), Path(out_dir) if out_dir else None, log=click.echo)
    if not rep["ok"]:
        sys.exit(2)


@main.group("bundle")
def bundle_cmd() -> None:
    """Portable project bundles: move an edit between the PC and the cloud routine."""


@bundle_cmd.command("export")
@click.argument("project")
@click.argument("out_dir", type=click.Path(file_okay=False))
@click.option("--footage", "footage_mode", type=click.Choice(["copy", "reencode", "none"]), default="copy",
              show_default=True)
@click.option("--crf", default=16, show_default=True, help="x264 CRF when --footage reencode")
@click.option("--with-masks", is_flag=True, help="ship SAM 2 mask caches (default: target regenerates them)")
def bundle_export(project, out_dir, footage_mode, crf, with_masks) -> None:
    from .bundle import export_bundle
    dest = export_bundle(Project.open(project), Path(out_dir), footage_mode, crf, with_masks, log=click.echo)
    click.echo(f"  -> {dest}")


@bundle_cmd.command("import")
@click.argument("bundle_dir", type=click.Path(exists=True, file_okay=False))
@click.option("--force", is_flag=True, help="replace an existing project of the same name")
def bundle_import(bundle_dir, force) -> None:
    from .bundle import import_bundle
    proj = import_bundle(Path(bundle_dir), force=force, log=click.echo)
    click.echo(f"  -> {proj.root}")


def _sync_opts(f):
    for opt in reversed([
        click.option("--no-footage", is_flag=True, help="skip footage originals"),
        click.option("--no-proxies", is_flag=True, help="skip proxies (rebuilt by `p1m ingest` if needed)"),
        click.option("--no-exports", is_flag=True, help="skip exports/"),
        click.option("--previews", is_flag=True, help="include renders/previews (drafts)"),
        click.option("--masks/--no-masks", default=None,
                     help="SAM 2 mask caches (push: only with --masks; pull: taken unless --no-masks)"),
    ]):
        f = opt(f)
    return f


def _opts(no_footage, no_proxies, no_exports, previews, masks=None):
    from .storage.sync import Options
    return Options(footage=not no_footage, proxies=not no_proxies, exports=not no_exports, previews=previews,
                   masks=masks)


@main.group("sync")
def sync_cmd() -> None:
    """Keep projects in the R2 vault (cloud/vault) so any machine or cloud session can open them."""


@sync_cmd.command("push")
@click.argument("projects", nargs=-1)
@click.option("--all", "all_", is_flag=True, help="every project under the projects root")
@click.option("--force", is_flag=True, help="overwrite vault copies that changed elsewhere")
@click.option("--dry-run", is_flag=True)
@_sync_opts
def sync_push(projects, all_, force, dry_run, no_footage, no_proxies, no_exports, previews, masks) -> None:
    from .storage.sync import local_projects, push
    from .storage.vault import backend_from_env
    be = backend_from_env()
    roots = local_projects() if all_ else [Project.open(p).root for p in projects]
    if not roots:
        raise click.UsageError("name a project or pass --all")
    bad = 0
    for r in roots:
        res = push(Project(r), be, _opts(no_footage, no_proxies, no_exports, previews, masks), force, dry_run,
                   log=click.echo)
        bad += len(res["plan"].conflicts)
    if bad:
        sys.exit(3)


@sync_cmd.command("pull")
@click.argument("projects", nargs=-1)
@click.option("--all", "all_", is_flag=True, help="every project in the vault")
@click.option("--force", is_flag=True, help="take the vault's copy of files that also changed here (not footage)")
@click.option("--dry-run", is_flag=True)
@_sync_opts
def sync_pull(projects, all_, force, dry_run, no_footage, no_proxies, no_exports, previews, masks) -> None:
    from .storage.sync import pull, read_index
    from .storage.vault import backend_from_env
    be = backend_from_env()
    slugs = sorted(read_index(be)["projects"]) if all_ else list(projects)
    if not slugs:
        raise click.UsageError("name a project or pass --all")
    bad = 0
    for s in slugs:
        res = pull(s, be, None, _opts(no_footage, no_proxies, no_exports, previews, masks), force, dry_run, log=click.echo)
        bad += len(res["plan"].conflicts)
    if bad:
        sys.exit(3)


@sync_cmd.command("status")
@click.argument("projects", nargs=-1)
@click.option("--all", "all_", is_flag=True)
@click.option("--json", "as_json", is_flag=True)
def sync_status(projects, all_, as_json) -> None:
    from collections import Counter
    from .storage.sync import local_projects, read_index, status
    from .storage.vault import backend_from_env
    be = backend_from_env()
    if all_ or not projects:
        slugs = sorted({p.name for p in local_projects()} | set(read_index(be)["projects"]))
    else:
        slugs = [Project.open(p).root.name if (Path(p) / "project.json").exists() else p for p in projects]
    rows = [status(s, be) for s in slugs]
    if as_json:
        click.echo(json.dumps(rows, indent=1))
        return
    for r in rows:
        where = "local+vault" if r["local"] and r["remote"] else ("local only" if r["local"] else "vault only")
        c = Counter(r["files"].values())
        state = ", ".join(f"{n} {k}" for k, n in sorted(c.items())) or "in sync"
        click.echo(f"{r['project']:<36} {where:<12} {state}")
        if projects:
            for rel, k in sorted(r["files"].items()):
                click.echo(f"    {k:<12} {rel}")


@main.group("projects", invoke_without_command=True)
@click.option("--json", "as_json", is_flag=True)
@click.pass_context
def projects_cmd(ctx, as_json) -> None:
    """List projects in the vault (index.json) and which of them are on this machine."""
    if ctx.invoked_subcommand:
        return
    from .storage.sync import local_projects, read_index
    from .storage.vault import backend_from_env
    idx = read_index(backend_from_env())["projects"]
    here = {p.name for p in local_projects()}
    if as_json:
        click.echo(json.dumps({"vault": idx, "local": sorted(here)}, indent=1))
        return
    for slug, p in sorted(idx.items(), key=lambda kv: kv[1].get("pushed_at") or "", reverse=True):
        mark = "*" if slug in here else " "
        click.echo(f"{mark} {slug:<36} {(p.get('pushed_at') or '')[:10]}  {p.get('bytes', 0) / 2**20:>8.0f} MB  "
                   f"{p.get('latest_timeline') or '-':<6} {p.get('latest_export') or ''}")
    for slug in sorted(here - set(idx)):
        click.echo(f"  {slug:<36} (not in the vault yet: p1m sync push {slug})")
    click.echo("* = on this machine")


@projects_cmd.command("find")
@click.argument("text", required=False)
@click.option("--job", help="a Lovable Editor project_id (finds the project a job or its revisions live in)")
def projects_find(text, job) -> None:
    """Print matching vault project slugs, newest first (one per line; exit 1 when none)."""
    from .storage.sync import find_projects, read_index
    from .storage.vault import backend_from_env
    if not text and not job:
        raise click.UsageError("give TEXT or --job")
    hits = find_projects(read_index(backend_from_env()), job=job, text=text)
    for s in hits:
        click.echo(s)
    if not hits:
        sys.exit(1)


@projects_cmd.command("tag")
@click.argument("project")
@click.option("--job", help="Lovable Editor project_id this project was made for")
@click.option("--revision", is_flag=True, help="the job is a revision of this project")
@click.option("--client")
@click.option("--tag", "tags", multiple=True)
def projects_tag(project, job, revision, client, tags) -> None:
    """Record client / tags / Lovable job ids in project.json (they show in the vault index after a push)."""
    from .storage.sync import tag_project
    meta = tag_project(Project.open(project), job, "revision" if revision else "new", client, list(tags))
    click.echo(json.dumps({k: meta.get(k) for k in ("client", "tags", "jobs")}, indent=1))


@main.command("editor-pack")
@click.argument("project")
@click.option("--version", "-v", type=int, help="timeline version (default: latest)")
@click.option("--attach-to", "edit_id", help="the app's edit id: upload with the worker token (completed edits only)")
def editor_pack_cmd(project, version, edit_id) -> None:
    """Build the Editor app's timeline-editor pack (proxies, waveforms, filmstrips, path-free timeline); with
    --attach-to, upload it to that delivered edit from the studio PC."""
    from .jobs.editor_pack import backfill, build
    if edit_id:
        res = backfill(project, edit_id, version)
        click.echo(f"  uploaded {res['uploaded']} files; missing: {res['missing'] or 'none'}")
        if res["missing"]:
            sys.exit(2)
    else:
        click.echo(f"  -> {build(project, version)}")


@main.command("remux-audio")
@click.argument("project")
@click.option("--version", "-v", type=int, help="timeline with the new sound (default: latest)")
@click.option("--base", "base_version", type=int, required=True, help="version whose final export has the picture")
@click.option("--out", type=click.Path())
def remux_audio_cmd(project, version, base_version, out) -> None:
    """Sound-only revision: remix audio for --version and reuse --base's rendered picture (no re-render)."""
    from .render.remux import remux_audio
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    st = TimelineStore(proj)
    tl, base_tl = st.load(version), st.load(base_version)
    base_video = proj.dir("exports") / f"{proj.root.name}_v{base_tl.version:04d}_final.mp4"
    target = Path(out) if out else proj.dir("exports") / f"{proj.root.name}_v{tl.version:04d}_final.mp4"
    res = remux_audio(tl, base_tl, base_video, target, proj.root)
    click.echo(f"  -> {res['output']} ({res['seconds']}s, picture from v{base_tl.version})")
    if not res["validation"]["ok"]:
        sys.exit(2)


@main.command()
@click.argument("project")
@click.option("--version", "-v", type=int)
def captions(project, version) -> None:
    from .captions.ass import build_ass
    from .captions.build import to_srt, to_vtt
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    tl = TimelineStore(proj).load(version)
    base = proj.dir("exports") / f"{proj.root.name}_v{tl.version:04d}"
    base.with_suffix(".srt").write_text(to_srt(tl.captions.items))
    base.with_suffix(".vtt").write_text(to_vtt(tl.captions.items))
    base.with_suffix(".ass").write_text(build_ass(tl))
    click.echo(f"  wrote {base}.srt/.vtt/.ass")


@main.command()
@click.argument("file", type=click.Path(exists=True))
@click.option("--project", required=True)
@click.option("--version", "-v", type=int)
def validate(file, project, version) -> None:
    from .media.probe import probe
    from .render.validate import format_checks, validate_output
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    tl = TimelineStore(proj).load(version)
    v = probe(file)["video"] or {}
    rep = validate_output(file, tl, v.get("width", 0), v.get("height", 0))
    click.echo(("PASSED" if rep["ok"] else "FAILED") + "\n" + format_checks(rep))
    sys.exit(0 if rep["ok"] else 2)


@main.command("remotion-sync")
@click.argument("project")
@click.option("--version", "-v", type=int)
@click.option("--originals", is_flag=True, help="Link originals instead of proxies (slow in Studio)")
def remotion_sync(project, version, originals) -> None:
    """Expose a timeline to Remotion Studio: remotion/public/timeline.json + media links."""
    import os
    import shutil as _sh
    from .timeline.store import TimelineStore
    proj = Project.open(project)
    tl = TimelineStore(proj).load(version)
    pub = ENGINE_ROOT / "remotion" / "public"
    media_dir = pub / "media"
    _sh.rmtree(media_dir, ignore_errors=True)
    media_dir.mkdir(parents=True)

    def link(path: str) -> str:
        src = proj.resolve(path)
        dst = media_dir / f"{len(list(media_dir.iterdir())):03d}_{src.name}"
        try:
            os.symlink(src.resolve(), dst)
        except OSError:  # Windows without Developer Mode: hard link (same NTFS volume, instant), else copy
            try:
                os.link(src.resolve(), dst)
            except OSError:
                _sh.copy2(src, dst)
        return f"media/{dst.name}"
    d = tl.model_dump(mode="json")
    for sid, s in d["sources"].items():
        v = (proj.meta["sources"].get(sid, {}).get("probe") or {}).get("video") or {}
        s["width"], s["height"] = v.get("width"), v.get("height")
        chosen = s["path"] if originals or not s.get("proxy") else s["proxy"]
        s["proxy"] = link(chosen)
    for m in d["audio"]["music"]:
        m["path"] = link(m["path"])
    for e in d["audio"]["sfx"]:
        e["path"] = link(e["path"])
    # caption layout + resolved typography exactly as the engine computes them, and the font library with
    # libass line metrics (shared with the Remotion compositor: p1m/render/composite.py)
    from .render.composite import export_captions, export_fonts
    export_captions(tl, d)
    d["fonts"] = export_fonts(pub)
    write_json(pub / "timeline.json", d)
    click.echo(f"  synced v{tl.version} -> {pub / 'timeline.json'}  (cd remotion && npm run studio)")


@main.command()
def schema() -> None:
    from .timeline.schema import json_schema
    p = write_json(ENGINE_ROOT / "schema" / "timeline.schema.json", json_schema())
    click.echo(f"  wrote {p}")


@main.command()
def presets() -> None:
    for p in sorted(PRESETS_ROOT.glob("*.json")):
        d = read_json(p)
        click.echo(f"  {d['id']:<34} {d['name']} - {d.get('description', '')[:70]}")


@main.group(invoke_without_command=True)
@click.pass_context
def fonts(ctx) -> None:
    """List the font library (`p1m fonts`) or import fonts (`p1m fonts import FILE...`)."""
    if ctx.invoked_subcommand:
        return
    from .captions.fonts import index
    for f in index():
        w = f"w{f['weight_range'][0]}-{f['weight_range'][1]}" if f.get("weight_range") else f"w{f['weight']}"
        click.echo(f"  {f['family']:<22} {f['style']:<16} {w:<10} {'italic ' if f['italic'] else ''}"
                   f"{'variable ' if f['variable'] else ''}{Path(f['path']).parent.name}/{Path(f['path']).name}")


@fonts.command("import")
@click.argument("files", nargs=-1, required=True, type=click.Path(exists=True))
def fonts_import(files) -> None:
    """Add custom .ttf/.otf fonts to library/fonts/custom/<family>/ (check the licence covers video use)."""
    from .captions.fonts import import_fonts
    for e in import_fonts(list(files)):
        click.echo(f"  + {e['family']} {e['style']} -> {e['path']}")
    click.echo("  Reminder: make sure each font's licence allows commercial video / social media use.")


@main.group()
def graphics() -> None:
    """Compositions: list, context-aware suggestions (`p1m graphics suggest`)."""


@graphics.command("list")
@click.argument("project")
def graphics_list(project) -> None:
    _, st = _store(project)
    tl = st.load()
    for g in tl.graphics:
        n = sum(1 for _ in g.walk())
        click.echo(f"  {g.id:<22} {g.layer:<15} {g.start:6.2f}-{g.end:6.2f}s  {g.effect or g.type:<20} "
                   f"({n} el)  {g.reason}")


@graphics.command("suggest")
@click.argument("project")
@click.option("--apply", "do_apply", is_flag=True, help="apply the auto-safe suggestions as one new version")
@click.option("--broll", multiple=True, help="owner media for card effects (project-relative or absolute paths)")
def graphics_suggest(project, do_apply, broll) -> None:
    """Propose graphics from what the dialogue says (numbers, prices, property facts, features, growth)."""
    from .graphics.suggest import suggest
    from .timeline import ops
    proj, st = _store(project)
    tl = st.load()
    trs = _transcripts(proj)
    has_track = any((read_json(proj.dir("analysis") / f"{c.source}.report.json") or {}).get("track")
                    for c in tl.clips if (proj.dir("analysis") / f"{c.source}.report.json").exists())
    sugs = suggest(tl, trs, has_track=has_track,
                   broll=[{"src": b, "kind": "video" if b.lower().endswith((".mp4", ".mov")) else "image"} for b in broll])
    if not sugs:
        click.echo("  no data-driven graphics in this dialogue (nothing is invented)")
    for s in sugs:
        click.echo(f"  {'AUTO' if s.auto else 'ask '} {s.start:6.2f}-{s.end:6.2f}s {s.effect:<16} conf={s.confidence:.2f} "
                   f"{s.reason} | \"{s.evidence}\"" + (f"  [{'; '.join(s.notes)}]" if s.notes else ""))
    if do_apply:
        auto = [s for s in sugs if s.auto]
        if not auto:
            click.echo("  nothing auto-safe to apply")
            return
        for s in auto:
            tl = ops.add_effect(tl, s.effect, s.params)
        new = st.save(tl, "graphics suggest --apply: " + ", ".join(s.effect for s in auto))
        click.echo(f"  saved v{new.version}")


@main.command()
@click.argument("project")
@click.option("--style", required=True, help="talking_head | page_cuts | swiss_split | gold_dusk | editorial | "
              "property_promo (p1m catalog lists them)")
@click.option("--captions", default=None, help="caption preset id (default: the style's own)")
@click.option("--effects", "effects_", default=None, help="comma-separated effect ids, e.g. subtle_zoom,whip_pan "
              "(omit for the style's defaults; pass \"\" for none)")
@click.option("--intensity", default="balanced", type=click.Choice(["light", "balanced", "energetic"]))
@click.option("--beats", "beats_file", type=click.Path(exists=True, dir_okay=False), default=None,
              help="beat sheet JSON (hero words, lines, style extras); default: automatic heroes")
@click.option("--version", "-v", type=int, default=None, help="base timeline version (default: latest)")
@click.option("--out", type=click.Path(dir_okay=False), default=None, help="plan file (default: <project>/recipe_plan.json)")
@click.option("--apply", "do_apply", is_flag=True, help="apply the plan as one new timeline version")
def recipe(project, style, captions, effects_, intensity, beats_file, version, out, do_apply) -> None:
    """Build an edit plan from the Editor app's selections (style, caption style, effects, intensity)."""
    from .recipes import make_plan
    from .timeline.batch import apply_batch
    proj, st = _store(project)
    beats = json.loads(Path(beats_file).read_text(encoding="utf-8-sig")) if beats_file else None
    sel = {"style": style, "captions": captions, "intensity": intensity,
           "effects": None if effects_ is None else [e.strip() for e in effects_.split(",") if e.strip()]}
    plan = make_plan(proj, sel, beats=beats, version=version)
    target = Path(out) if out else proj.root / "recipe_plan.json"
    write_json(target, plan)
    n = {op: sum(1 for s in plan["steps"] if s["op"] == op) for op in dict.fromkeys(s["op"] for s in plan["steps"])}
    click.echo(f"  {plan['name']}: {len(plan['steps'])} steps " + ", ".join(f"{k} {v}" for k, v in n.items()))
    click.echo(f"  heroes: {', '.join(h['text'] for h in plan['beats']['heroes']) or '-'}")
    for note in plan["notes"]:
        click.echo(f"  note: {note}")
    click.echo(f"  plan -> {target}")
    base = st.load(version)
    res, log = apply_batch(base, _transcripts(proj), plan)
    if not do_apply:
        click.echo("  validated (not applied; pass --apply to save a new version)")
        return
    new = st.save(res, f"recipe: {plan['name']}")
    click.echo(f"  saved v{new.version}")


@main.group("job")
def job_group() -> None:
    """Editor app edit jobs (docs/JOB_CONTRACT_V2.md): init, report, recipe, render, deliver, state."""


def _job_err(e: Exception) -> None:
    click.echo(f"  {e}", err=True)
    sys.exit(3 if type(e).__name__ == "SupersededError" else 2)


@job_group.command("init")
@click.argument("payload_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--preset", default="talking_head_high_retention", show_default=True)
def job_init(payload_file, preset) -> None:
    """Footage stage: save the job, download clips in order, ingest, transcribe, analyze, base cut."""
    from .jobs import init_job
    try:
        job = init_job(json.loads(Path(payload_file).read_text(encoding="utf-8-sig")), preset=preset)
    except Exception as e:  # noqa: BLE001
        _job_err(e)
    click.echo(json.dumps(job.public(), indent=1))


@job_group.command("show")
@click.argument("project_id")
def job_show(project_id) -> None:
    """The job's public details (no token, no signed URLs)."""
    from .jobs import load_job
    click.echo(json.dumps(load_job(project_id).public(), indent=1))


@job_group.command("report")
@click.argument("project_id")
@click.argument("stage", type=click.Choice(["footage", "references", "editing", "rendering", "completed", "failed"]))
@click.argument("message")
@click.option("--percent", type=int, default=None, help="overall bar percent 0-100")
@click.option("--frac", type=float, default=None, help="or: fraction 0-1 of this stage (mapped to the bar)")
def job_report(project_id, stage, message, percent, frac) -> None:
    from .jobs import load_job, overall, report
    try:
        job = load_job(project_id)
        ok = report(job, stage, message, percent if percent is not None else overall(stage, frac) if frac is not None
                    else None)
    except Exception as e:  # noqa: BLE001
        _job_err(e)
    click.echo("  accepted" if ok else "  rejected (out of order or stale - don't retry blindly)")


@job_group.command("recipe")
@click.argument("project_id")
@click.option("--beats", "beats_file", type=click.Path(exists=True, dir_okay=False), default=None)
def job_recipe(project_id, beats_file) -> None:
    """Apply the job's selection (style / captions / effects / intensity) as one new timeline version."""
    from .jobs import load_job
    from .recipes import make_plan
    from .timeline.batch import apply_batch
    job = load_job(project_id)
    proj, st = _store(job.slug)
    beats = json.loads(Path(beats_file).read_text(encoding="utf-8-sig")) if beats_file else None
    sel = dict(job.selection)
    logo_url = ((job.raw.get("brand") or {}).get("logo_url") or "") if sel.get("graphics") else ""
    if logo_url.startswith("https://"):          # Logo bug: the client's logo from HQ Brand Assets (signed link)
        from .jobs import fetch_brand_logo
        logo = fetch_brand_logo(logo_url, proj.root / "brand")
        if logo:
            sel["graphics"] = {**sel["graphics"], "logo": str(logo)}
    photo_url = ((job.raw.get("graphics_media") or {}).get("product_image_url") or "") if sel.get("graphics") else ""
    if photo_url.startswith("https://"):         # Product card: the client's own product photo (signed link)
        from .jobs import fetch_brand_logo
        photo = fetch_brand_logo(photo_url, proj.root / "brand", stem="product")
        ci = dict((sel["graphics"].get("card_inputs") or {}))
        if photo and isinstance(ci.get("product"), dict):
            ci["product"] = {**ci["product"], "image": str(photo)}
            sel["graphics"] = {**sel["graphics"], "card_inputs": ci}
    plan = make_plan(proj, sel, beats=beats)
    write_json(proj.root / "recipe_plan.json", plan)
    res, _ = apply_batch(st.load(), _transcripts(proj), plan)
    new = st.save(res, f"job recipe: {plan['name']}")
    click.echo(f"  {plan['name']}: v{new.version}")
    for n in plan["notes"]:
        click.echo(f"  note: {n}")


def _captions_ok(project_id: str) -> None:
    """A client video with a caption problem is neither rendered nor delivered (p1m/jobs/caption_check.py)."""
    from .jobs.caption_check import open_problems
    probs = open_problems(project_id)
    if probs:
        for p in probs:
            click.echo(f"  [caption] {p['t']:6.2f}s  {p['what']}")
        raise click.ClickException(f"{len(probs)} caption problem(s): fix them, or accept them with "
                                   f"`p1m job captions {project_id} --accept \"<reason>\"`")


@job_group.command("captions")
@click.argument("project_id")
@click.option("--accept", "reason", default=None, help="accept what is open now (the style wants it that way)")
def job_captions(project_id, reason) -> None:
    """Check the captions: doubtful words, clipped or overlapping text, big words that came out small."""
    from .jobs.caption_check import accept
    if reason is not None:
        if len(reason.strip()) < 10:
            raise click.UsageError("give a real reason")
        for p in accept(project_id, reason.strip()):
            click.echo(f"  accepted: {p['what']}")
        return
    _captions_ok(project_id)
    click.echo("  captions ok")


@job_group.command("render")
@click.argument("project_id")
@click.option("--draft", is_flag=True, help="draft instead of final")
def job_render(project_id, draft) -> None:
    """Rendering stage with live percent reports."""
    from .jobs import render_job
    if not draft:
        _captions_ok(project_id)
    try:
        res = render_job(project_id, final=not draft)
    except Exception as e:  # noqa: BLE001
        _job_err(e)
    click.echo(f"  -> {res['output']}")


@job_group.command("deliver")
@click.argument("project_id")
@click.argument("video", type=click.Path(exists=True, dir_okay=False))
@click.option("--summary", default="", help="1-3 sentences for the completed message")
def job_deliver(project_id, video, summary) -> None:
    """Upload the final video and report completed (only after the upload succeeded)."""
    from .jobs import deliver
    _captions_ok(project_id)
    try:
        deliver(project_id, Path(video), summary)
    except Exception as e:  # noqa: BLE001
        _job_err(e)
    click.echo("  delivered")


@job_group.command("manual")
@click.argument("job_ref")
def job_manual(job_ref) -> None:
    """Run a timeline-editor job end to end: apply the app's steps, render (or remix sound only), deliver.
    JOB_REF is the project id (payload already saved by the PC worker) or the payload file (cloud)."""
    from .jobs import parse_payload, save_job
    from .jobs.manual_edit import run_manual
    try:
        if Path(job_ref).is_file():
            job = parse_payload(json.loads(Path(job_ref).read_text(encoding="utf-8")))
            if not job.manual:
                raise P1MError("that payload isn't a manual_edit job")
            save_job(job)
            job_ref = job.project_id
        click.echo(f"  delivered {Path(run_manual(job_ref)).name}")
    except Exception as e:  # noqa: BLE001
        _job_err(e)


@job_group.command("editor-pack")
@click.argument("project_id")
@click.option("--version", "-v", type=int, help="timeline version (default: latest)")
@click.option("--no-upload", is_flag=True, help="build it locally only")
def job_editor_pack(project_id, version, no_upload) -> None:
    """Build the timeline editor's pack for this job's edit and upload it to the app."""
    from .jobs import editor_pack, load_job
    try:
        job = load_job(project_id)
        pack = editor_pack.build(job.slug, version)
        if not no_upload:
            editor_pack.publish(job, pack)
    except Exception as e:  # noqa: BLE001
        _job_err(e)


@job_group.command("state")
@click.argument("op", type=click.Choice(["push", "pull"]))
@click.argument("project_id")
def job_state(op, project_id) -> None:
    """Job state (no footage) to / from the app's private jobstate bucket."""
    from .jobs import state_pull, state_push
    if op == "push":
        click.echo("  pushed" if state_push(project_id) else "  not pushed")
    else:
        p = state_pull(project_id)
        click.echo(f"  parent state -> {p}" if p else "  no parent state")


@main.command("release", context_settings={"ignore_unknown_options": True, "help_option_names": []})
@click.argument("args", nargs=-1, type=click.UNPROCESSED)
def release_cmd(args) -> None:
    """Which version this is and what it can make: manifest, check, job, assets, sync, smoke (docs/RELEASES.md)."""
    from .release.__main__ import main as release_main
    sys.exit(release_main(list(args)))


@main.command()
@click.option("--once", is_flag=True, help="one heartbeat + claim, then exit")
@click.option("--dry-run", is_flag=True, help="claim and save jobs but don't start Claude")
def worker(once, dry_run) -> None:
    """Studio PC render worker: heartbeat + claim jobs from the Editor app (outbound HTTPS only)."""
    from .jobs.worker import Worker, claude_ready, find_claude, load_env
    env = load_env()
    c = find_claude(env)
    ok, how = claude_ready(c) if c else (False, "not installed")
    click.echo(f"  claude: {c or '-'} ({'signed in, ' + how if ok else 'NOT ready: ' + how})")
    Worker(env, dry_run=dry_run).loop(once=once)


@main.command()
@click.option("--write", is_flag=True, help="regenerate catalog/options.json (the Editor app's option cards)")
@click.option("--publish", is_flag=True, help="push options.json + card previews to the Editor app (worker token)")
@click.option("--force", is_flag=True, help="with --publish: re-upload previews even if unchanged")
@click.option("--dry-run", is_flag=True, help="with --publish: list what would be uploaded")
def catalog(write, publish, force, dry_run) -> None:
    """List the Editor app's option catalog (styles, caption styles, effects, intensity)."""
    from .recipes.catalog import catalog as build_catalog
    from .release import core
    if (write or publish) and (bad := core.private_sounds_missing()):
        raise click.ClickException("the list would lose the owner's sounds, they are not in this folder: " + "; ".join(bad[:3]))
    cat = build_catalog()
    if write:
        p = write_json(ENGINE_ROOT / "catalog" / "options.json", cat)
        click.echo(f"  wrote {p}")
    for group in ("styles", "captions", "effects", "intensity"):
        click.echo(f"  {group}: " + ", ".join(o["id"] for o in cat[group]))
    if publish:
        from .jobs.catalog_sync import publish as do_publish
        from .jobs.worker import load_env
        res = do_publish(load_env(), force=force, dry_run=dry_run)
        if res.get("missing"):
            raise SystemExit(2)


@main.command()
@click.option("--write", is_flag=True, help="regenerate effects/registry.json")
def effects(write) -> None:
    """List the effect registry (or regenerate it with --write)."""
    from .graphics.registry import build_registry, write_registry
    reg = write_registry() if write else build_registry()
    for e in reg["effects"]:
        click.echo(f"  {e['id']:<30} {e['category']:<12} {e['status']:<8} {e.get('name', '')}")


@main.command()
@click.option("--project", default="img0088-test", show_default=True)
@click.option("--source", default=None)
@click.option("--render/--no-render", default=True, show_default=True)
@click.option("--only", multiple=True, help="e.g. --only SC04")
@click.option("--reel", is_flag=True, help="build the 30 s technique reel from the rendered showcase")
def showcase(project, source, render, only, reel) -> None:
    """Creative Effects Showcase compositions (Remotion Studio: SC01..SC10) + renders + stills."""
    from .showcase import build, build_reel
    if reel:
        r = build_reel(project, log=click.echo)
        click.echo(f"  reel -> {r['output']} ({r['seconds']}s)")
        return
    for r in build(project, source, render=render, only=list(only) or None, log=click.echo):
        ok = r.get("validation_ok")
        click.echo(f"  {r['id']:<30} {'' if ok is None else ('PASSED' if ok else 'FAILED')}  "
                   f"warnings={len(r['report']['warnings'])} subject_frames={r['report'].get('subject_frames')}")


@main.command("sfx-generate")
def sfx_generate() -> None:
    """(Re)generate the engine's CC0 starter SFX into library/sfx (deterministic)."""
    from .audio_sfx import generate
    idx = generate(LIBRARY_ROOT / "sfx")
    click.echo(f"  library/sfx: {len(idx)} sounds")


@main.command()
@click.argument("tags", nargs=-1)
def sfx(tags) -> None:
    """Search the local SFX library by tag."""
    from .plan import sfx_search
    for i in (sfx_search(list(tags)) if tags else read_json(LIBRARY_ROOT / "sfx" / "index.json")):
        click.echo(f"  {i['file']:<24} {','.join(i['tags']):<40} {i['license']}")


@main.group("sfx-source")
def sfx_source_cmd() -> None:
    """Licensed REAL recordings: search Openverse, verify licence on the landing page, fetch with manifest."""


@sfx_source_cmd.command("search")
@click.argument("query")
@click.option("--licences", default="cc0,by", help="subset of cc0,pdm,by")
def sfx_source_search(query, licences) -> None:
    from .sfx_source import search
    for r in search(query, tuple(licences.split(","))):
        click.echo(f"  {r['id']}  {r['license']}{r['license_version'] or ''}  {r['duration']:6.1f}s  "
                   f"{r['title'][:44]!r} by {r['creator'][:20]}  {r['landing_url']}")


@sfx_source_cmd.command("fetch")
@click.argument("openverse_id")
@click.option("--slug", required=True)
@click.option("--tags", required=True, help="comma-separated, e.g. tap,text,caption,ui")
@click.option("--description", default="")
@click.option("--slice", "n_slices", type=int, default=0, help="also cut N single hits (taps/clicks) into WAVs")
@click.option("--slice-tags", default="", help="tags for the sliced hits (default: --tags)")
def sfx_source_fetch(openverse_id, slug, tags, description, n_slices, slice_tags) -> None:
    from .sfx_source import _index_upsert, fetch, get, slice_hits
    root = LIBRARY_ROOT / "sfx"
    m = fetch(get(openverse_id), root, slug, tags.split(","), description)
    click.echo(f"  {m['file']}  {m['licence']}  {m['bytes']} B  sha256 {m['sha256'][:12]}  ({m['licence_seen']})")
    if n_slices:
        st = (slice_tags or tags).split(",")
        for p in slice_hits(root / m["file"], root / "real", slug, n=n_slices):
            _index_upsert(root, {"file": f"real/{p.name}", "tags": st, "description": f"single hit cut from {m['title']}",
                                 "license": m["licence"], "source": m["page_url"], "creator": m["creator"],
                                 "attribution": m["attribution"], "derived_from": m["file"],
                                 "manifest": f"real/manifest/{slug}.json"})
            click.echo(f"    slice {p.name}")


@sfx_source_cmd.command("soften")
@click.argument("file")
@click.option("--slug", required=True, help="output name: real/<slug>.wav")
@click.option("--lowpass", "lowpass_hz", default=5000.0, show_default=True)
@click.option("--fade-start", type=float, default=None, help="s; default fade_end - 0.5")
@click.option("--fade-end", type=float, default=None, help="s; where the hit lands (default: end of file)")
@click.option("--reverb", "reverb_s", default=1.4, show_default=True)
@click.option("--wet", default=0.45, show_default=True)
def sfx_source_soften(file, slug, lowpass_hz, fade_start, fade_end, reverb_s, wet) -> None:
    """Make a softer derivative of a library sound (band-limit, ease out into the hit, reverb tail); it inherits
    the source's licence entry with derived_from."""
    import json as _json
    from .render.audio import decode
    from .sfx_source import _index_upsert, soften, write_wav16
    root = LIBRARY_ROOT / "sfx"
    idx = _json.loads((root / "index.json").read_text())
    src = next((e for e in idx if e["file"] == file), None)
    if src is None or src.get("source") == "self-generated":
        raise click.ClickException(f"{file}: not a licensed library recording in index.json")
    y = soften(decode(root / file), lowpass_hz=lowpass_hz, fade_start=fade_start, fade_end=fade_end,
               reverb_s=reverb_s, wet=wet)
    out = write_wav16(root / "real" / f"{slug}.wav", y)
    desc = (f"softened {Path(file).name}: band 120-{lowpass_hz:.0f} Hz, cosine ease-out"
            f"{f' to {fade_end:.2f} s' if fade_end else ''}, {reverb_s:.1f} s reverb tail (wet {wet})")
    entry = {k: v for k, v in src.items() if k not in ("sha256", "file", "description", "derived_from")}
    entry.update(file=f"real/{out.name}", description=desc, derived_from=file,
                 tags=sorted(set(src["tags"]) | {"soft"}))
    _index_upsert(root, entry)
    click.echo(f"  wrote {out} ({len(y) / 48000:.2f} s)")


@sfx_source_cmd.command("credits")
def sfx_source_credits() -> None:
    from .sfx_source import credits
    root = LIBRARY_ROOT / "sfx"
    (root / "CREDITS.md").write_text(credits(root))
    click.echo(f"  wrote {root / 'CREDITS.md'}")


@main.command()
@click.option("--name", default="demo")
@click.option("--final", is_flag=True)
def demo(name, final) -> None:
    """Synthetic end-to-end demo (no camera footage needed)."""
    from .demo import run_demo
    run_demo(name, final)


def use_engine_tmp() -> Path:
    """Temp files (Python tempfile, Remotion/Chrome, ffmpeg, SAM 2 frame extraction) go to <engine>/.tmp on the
    engine's own drive, not the OS temp dir: renders create GB-sized intermediates and filled C: on the owner's PC
    (2026-11-27). P1M_TMP overrides the location; P1M_KEEP_SYSTEM_TMP=1 disables this."""
    import os
    import tempfile
    d = Path(os.environ.get("P1M_TMP") or (ENGINE_ROOT / ".tmp"))
    if not os.environ.get("P1M_KEEP_SYSTEM_TMP"):
        d.mkdir(parents=True, exist_ok=True)
        for k in ("TEMP", "TMP", "TMPDIR"):
            os.environ[k] = str(d)
        tempfile.tempdir = None  # re-read on next use
    return d


def run() -> None:
    use_engine_tmp()
    try:
        main(standalone_mode=True)
    except P1MError as e:
        click.echo(f"error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    run()
