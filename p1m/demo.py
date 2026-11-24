"""End-to-end demo + effect showcase on synthetic footage (exercises every Phase 1 capability)."""
from __future__ import annotations

import shutil
from pathlib import Path

from . import testmedia as tm
from .media.ingest import ingest
from .plan import build_timeline, load_preset
from .project import LIBRARY_ROOT, Project
from .render.pipeline import render
from .timeline import ops
from .timeline.schema import CameraKey, Timeline
from .timeline.store import TimelineStore
from .util import write_json


def _setup(name: str) -> tuple[Project, dict]:
    proj = Project.create(name)
    raw = proj.root / "raw"
    raw.mkdir(exist_ok=True)
    clip = raw / "agent_take1.mp4"
    if not clip.exists():
        tm.talking_head(clip)
    music = LIBRARY_ROOT / "music" / "demo_bed_120bpm.wav"
    if not music.exists():
        tm.music_bed(music, duration=30)
    tm.build_starter_sfx_library(LIBRARY_ROOT / "sfx")
    ingest(proj, [clip], proxy_height=540)
    sid = next(iter(proj.meta["sources"]))
    write_json(proj.dir("transcripts") / f"{sid}.json", {**tm.script_transcript(), "source": sid,
                                                         "backend": "scripted-demo"})
    return proj, {"music": str(music), "sid": sid}


def showcase_timeline(base: Timeline) -> Timeline:
    """One clip per effect: every camera move type and every caption mode, labelled by caption text."""
    sid = next(iter(base.sources))
    segs = [("PUSH-IN  ease_in_out", "push_in", dict(to_scale=1.25, easing="ease_in_out"), "highlight"),
            ("PUNCH-IN  spring", "punch_in", dict(to_scale=1.3, easing="spring", ramp=0.5), "word"),
            ("PUNCH-OUT  ease_out", "punch_out", dict(from_scale=1.4, to_scale=1.0, easing="ease_out", ramp=0.35),
             "karaoke"),
            ("KEYFRAMES  pan + zoom", "keyframes", {}, "phrase")]
    d = base.model_dump()
    d["clips"], d["camera"], d["captions"]["items"], d["audio"]["sfx"] = [], [], [], []
    d["audio"]["music"] = d["audio"]["music"][:1]
    t = 0.0
    for i, (label, kind, kw, mode) in enumerate(segs):
        d["clips"].append({"id": f"fx{i}", "source": sid, "src_in": 2.9, "src_out": 5.9})
        s, e = t + 0.3, t + 2.8
        mv = {"id": f"cam{i}", "kind": kind, "start": s, "end": e, "anchor": (0.5, 0.36),
              "reason": f"showcase: {label.split()[0].lower()}", **kw}
        if kind == "keyframes":
            mv["keys"] = [CameraKey(t=s, scale=1.0, anchor=(0.5, 0.5)).model_dump(),
                          CameraKey(t=s + 1.2, scale=1.35, anchor=(0.3, 0.35), easing="ease_in_out").model_dump(),
                          CameraKey(t=e, scale=1.2, anchor=(0.7, 0.4), easing="ease_in_out").model_dump()]
        d["camera"].append(mv)
        words = label.split()
        span = 2.4 / len(words)
        d["captions"]["items"].append({
            "id": f"label{i}", "start": t + 0.2, "end": t + 2.9, "style": {"mode": mode},
            "words": [{"text": w, "start": t + 0.25 + j * span, "end": t + 0.25 + (j + 1) * span,
                       "emphasis": j == 0} for j, w in enumerate(words)]})
        t += 3.0
    whoosh = str(LIBRARY_ROOT / "sfx" / "whoosh_soft_01.wav")
    d["audio"]["sfx"] = [{"id": f"sfx{i}", "path": whoosh, "at": 3.0 * i + 0.25, "gain_db": -14,
                          "tag": "whoosh", "reason": "showcase transition accent"} for i in range(1, 4)]
    d["meta"]["message"] = "effect showcase"
    return Timeline.model_validate(d)


def run_demo(name: str = "demo", final: bool = False, log=print) -> dict:
    proj, ctx = _setup(name)
    store = TimelineStore(proj)
    srcs = proj.meta["sources"]
    trs = {ctx["sid"]: tm.script_transcript()}
    preset = load_preset("talking_head_high_retention")
    preset["pacing"]["max_gap"] = 1.2  # start loose so the "faster pacing" revision has something to do
    tl, _ = build_timeline(proj.root.name, srcs, trs, preset, ctx["music"],
                           "self-generated demo bed")
    v1 = store.save(tl, "auto plan (talking_head_high_retention)")
    log(f"[demo] v{v1.version}: {len(v1.clips)} clips, {v1.duration:.2f}s, {len(v1.camera)} camera moves")
    # natural-language style revisions expressed as targeted ops
    v2 = ops.zoom_on_word(v1, trs, "ocean views", kind="push_in", scale=1.12, hold=0.6,
                          reason="revision: subtle push-in when the agent mentions the views")
    v2 = store.save(v2, "Add a subtle zoom when the agent mentions the ocean views")
    v3 = ops.tighten_pacing(v2, trs, max_gap=0.2)
    v3 = store.save(v3, "Make the pacing faster without changing the dialogue")
    log(f"[demo] v{v3.version}: tightened {v2.duration:.2f}s -> {v3.duration:.2f}s")
    results = {"versions": store.history()}
    out_dir = proj.dir("previews")
    results["draft"] = render(v3, out_dir / f"{name}_v{v3.version:04d}_draft.mp4", proj.root, mode="draft",
                              workdir=proj.dir("cache") / "render_demo", log=log)
    sc = store.save(showcase_timeline(v3), "effect showcase")
    results["showcase"] = render(sc, out_dir / f"{name}_showcase_draft.mp4", proj.root, mode="draft",
                                 workdir=proj.dir("cache") / "render_showcase", log=log)
    if final:
        results["final"] = render(v3, proj.dir("exports") / f"{name}_v{v3.version:04d}_final.mp4", proj.root,
                                  mode="final", workdir=proj.dir("cache") / "render_final", log=log)
    shutil.rmtree(proj.dir("cache") / "render_demo", ignore_errors=True)
    write_json(proj.root / "demo_results.json", results)
    return results
