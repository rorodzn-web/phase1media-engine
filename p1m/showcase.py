"""Creative Effects Showcase: one composition per acceptance effect, built from the owner's footage with the same
timeline ops the AI editor uses, prepared by the compositor (masks, plate, tracks) and rendered by Remotion.

`p1m showcase [--project P] [--source S] [--render] [--only SC04]`
  -> remotion/public/showcase/<id>.json (Studio: open Remotion Studio, compositions SC01..SC10)
  -> projects/<P>/exports/showcase/<id>.mp4 + stills (effects/previews/<effect>.jpg for the registry)

Content rule: text comes from the footage's own dialogue; demo numbers (follower count) are labelled SAMPLE DATA
on screen; media cards use the owner's footage (segments / stills of the same source)."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .media.probe import probe
from .project import ENGINE_ROOT, Project
from .render.composite import REMOTION_ROOT, prepare_job, run_remotion
from .render.pipeline import make_resolver
from .render.validate import validate_output
from .timeline import ops
from .timeline.schema import Timeline
from .util import ffmpeg_base, require_tool, run, write_json

SHOW = REMOTION_ROOT / "public" / "showcase"
PREVIEWS = ENGINE_ROOT / "effects" / "previews"
SAMPLE = {"id": "sample", "type": "text", "layer": "overlay", "x": 0.5, "y": 0.77, "reason": "label demo numbers",
          "props": {"spans": [{"text": "SAMPLE DATA - showcase only", "font": "Inter", "weight": 500, "size": 0.022,
                               "tracking": 0.2, "color": "rgba(255,255,255,0.7)"}]}}


def _base(proj: Project, source: str, t0: float, t1: float) -> Timeline:
    s = proj.meta["sources"][source]
    color = s.get("color") or {}
    hdr = "hdr_to_sdr" if color.get("profile") in ("hlg", "pq") and color.get("source") == "stream-tags" else None
    return Timeline.model_validate({
        "project": proj.root.name, "output": {"width": 1080, "height": 1920, "fps": 30},
        "sources": {source: {"path": s["original"], "proxy": s.get("proxy"), "duration": s["duration"],
                             "fps": s["probe"]["video"]["fps"], "color_profile": color.get("profile", "rec709"),
                             "input_transform": hdr}},
        "clips": [{"id": "c1", "source": source, "src_in": t0, "src_out": t1}],
        "camera": [{"id": "cam1", "kind": "progressive", "start": 0, "end": round(t1 - t0, 3), "from_scale": 1.0,
                    "to_scale": 1.06, "anchor": [0.5, 0.35], "easing": "ease_in_out",
                    "reason": "showcase: slow push to verify alignment of masks and tracked graphics"}],
        "captions": {"enabled": False},
        "audio": {"dialogue": {"normalize_lufs": -16}},
        "export": {"renderer": "remotion"},
    })


def _stills(src: Path, times: list[float], out_dir: Path) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, t in enumerate(times):
        p = out_dir / f"still_{i}.jpg"
        if not p.exists():
            run(ffmpeg_base() + ["-ss", f"{t:.3f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=720:-2", "-q:v", "3", str(p)])
        paths.append(str(p))
    return paths


def specs(proj: Project, source: str, t0: float, t1: float) -> list[tuple[str, str, Timeline, str]]:
    """(id, title, timeline, primary effect) for every showcase composition."""
    src = Path(proj.meta["sources"][source]["original"])
    D = round(t1 - t0, 3)
    stills = _stills(src, [0.6, 1.8, 3.2], proj.root / "media" / "showcase")
    base = _base(proj, source, t0, t1)
    vid = [{"src": str(src), "kind": "video", "start_from": s} for s in (0.4, 1.6, 2.8)]
    img = [{"src": p, "kind": "image"} for p in stills]
    out = []

    def add(tl, eff, **p):
        return ops.add_effect(tl, eff, {"start": p.pop("start", 0.2), "end": p.pop("end", D - 0.05), **p})

    # 1 mixed-font editorial typography (words from this clip's dialogue)
    tl = add(base, "editorial_stack", y=0.68, lines=[
        {"text": "something", "style": "light", "size": 0.075},
        {"text": "that lasts", "style": "hero_serif", "size": 0.15},
        {"spans": [{"text": "a ", "style": "bold_italic", "size": 0.06},
                   {"text": "lifetime", "style": "hero_italic", "size": 0.19, "gradient": "lavender"}]}])
    out.append(("SC01-editorial-typography", "Mixed-font editorial typography", tl, "editorial_stack"))
    # 2 text behind a moving subject
    tl = add(base, "text_behind_subject", text="LIFETIME", style="hero_sans", gradient="lavender", y=0.27, size=0.3,
             front=[{"text": "something that lasts a", "style": "light", "size": 0.05}])
    out.append(("SC02-text-behind-subject", "Text behind a moving subject", tl, "text_behind_subject"))
    # 3 gradient typography + textures
    tl = add(base, "gradient_text", text="lifetime", gradient="teal", texture="shine", y=0.62, size=0.2)
    tl = add(tl, "gradient_text", start=0.6, text="child", gradient="rose", texture="foil", style="display_serif",
             y=0.75, size=0.16)
    out.append(("SC03-gradient-typography", "Gradient typography (shine / foil)", tl, "gradient_text"))
    # 4 neon progress arc behind the subject (centred on the tracked face)
    tl = add(base, "neon_arc", progress=0.9, radius=0.3, layer="behind_subject",
             track={"target": "face", "offset": [0, 0.02], "smoothing": 0.6})
    tl = add(tl, "glow_orb", y=0.33, radius=0.4)
    out.append(("SC04-neon-arc", "Neon progress arc behind subject", tl, "neon_arc"))
    # 5 follower counter (+ arc) - SAMPLE DATA from the owner's reference still
    tl = add(base, "counter_pill", value_to=6000, label="followers", x=0.32, y=0.52)
    tl = add(tl, "neon_arc", progress=0.85, radius=0.3, layer="behind_subject",
             track={"target": "face", "offset": [0, 0.02], "smoothing": 0.6})
    tl = ops.add_graphic(tl, {**SAMPLE, "start": 0, "end": D})
    out.append(("SC05-follower-counter", "Animated follower counter", tl, "counter_pill"))
    # 6 floating video cards (owner footage)
    tl = add(base, "card_stack", srcs=vid)
    out.append(("SC06-floating-cards", "Floating video cards", tl, "card_stack"))
    # 7 perspective + parallax (background layer: presenter stays in front via the mask)
    tl = add(base, "parallax_cards", srcs=img + vid[:1])
    tl = add(tl, "depth_blur", layer="background", focus=0.45, blur=8)
    out.append(("SC07-perspective-parallax", "Perspective and parallax depth", tl, "parallax_cards"))
    # 8 motion-tracked info (point tracks on objects in the shot) under a stronger camera move
    tl = base.model_copy(update={"camera": []})
    tl = Timeline.model_validate({**tl.model_dump(), "camera": [{
        "id": "cam1", "kind": "keyframes", "start": 0, "end": D, "reason": "showcase: pan + zoom to prove tracking alignment",
        "keys": [{"t": 0, "scale": 1.0, "anchor": [0.5, 0.5]}, {"t": D * 0.5, "scale": 1.25, "anchor": [0.62, 0.45],
                  "easing": "ease_in_out"}, {"t": D, "scale": 1.12, "anchor": [0.4, 0.4], "easing": "ease_in_out"}]}]})
    tl = add(tl, "feature_callout", text="Silver ornament", point=[0.45, 0.18], label_at=[0.3, 0.1], target="point:silver")
    tl = add(tl, "feature_callout", start=0.6, text="Gold ornament", point=[0.86, 0.57], label_at=[0.72, 0.45],
             target="point:gold")
    out.append(("SC08-tracked-property-info", "Motion-tracked labels (point tracks + camera move)", tl, "feature_callout"))
    # 9 advanced kinetic typography (her words)
    tl = add(base, "kinetic_words", words=["what if", "you can", "give your", "child"], y=0.6, size=0.085)
    tl = add(tl, "stretch_text", start=2.3, text="lifetime", y=0.82, size=0.12, style="hero_sans")
    out.append(("SC09-kinetic-typography", "Kinetic typography + weight morph", tl, "kinetic_words"))
    # 10 sound-synchronised graphics
    tl = add(base, "underline", start=0.3, end=D - 0.05, x0=0.2, x1=0.8, y=0.66)
    tl = add(tl, "keyword_reveal", start=0.5, end=2.0, text="lifetime", y=0.6, gradient="lavender")
    tl = add(tl, "light_sweep", start=1.0, end=2.0, w=1.0, h=0.25, y=0.6)
    tl = add(tl, "counter_pill", start=2.1, value_to=6000, label="followers", x=0.32, y=0.5)
    gid = {e.effect: e.id for e in tl.graphics}
    tl = ops.update_graphic(tl, gid["underline"], {"sfx": [{"on": "enter", "tag": "click", "gain_db": -12}]})
    tl = ops.update_graphic(tl, gid["keyword_reveal"], {"sfx": [{"on": "enter", "tag": "impact", "gain_db": -12},
                                                               {"on": "exit", "tag": "swipe", "gain_db": -14}]})
    tl = ops.update_graphic(tl, gid["light_sweep"], {"sfx": [{"on": "enter", "tag": "shimmer", "gain_db": -16}]})
    tl = ops.update_graphic(tl, gid["counter_pill"], {"sfx": [{"on": "enter", "tag": "pop", "gain_db": -12},
                                                             {"on": "0.25", "tag": "digital", "gain_db": -18}]})
    tl = ops.add_graphic(tl, {**SAMPLE, "start": 2.1, "end": D})
    out.append(("SC10-sound-synced-graphics", "Sound-synchronised graphics", tl, "keyword_reveal"))
    # --- Premium Reel UI / depth effects (her words; timeline t = source t - t0)
    # 11 neon pill listicle: one pill per phrase, label lands just after the word, group leaves together
    tl = add(base, "neon_pill_list", items=[{"text": "What If", "start": 0.36, "x": 0.27, "y": 0.42},
                                            {"text": "Your Child", "start": 1.3, "x": 0.73, "y": 0.52},
                                            {"text": "A Lifetime", "start": 2.45, "x": 0.3, "y": 0.62}])
    out.append(("SC11-neon-pills", "Neon pill listicle (ring > dot > capsule > label)", tl, "neon_pill_list"))
    # 12 glass notification behind her head (sender name is a demo -> labelled)
    tl = add(base, "glass_notification", start=0.4, end=D - 0.4, name="Phase1Media", avatar=stills[1],
             body="What if you can give your child something that lasts a lifetime?", y=0.2, layer="behind_subject")
    tl = ops.add_graphic(tl, {**SAMPLE, "start": 0, "end": D})
    out.append(("SC12-glass-notification", "Glass iOS notification", tl, "glass_notification"))
    # 13 scan-line hologram ghost of the presenter (owner cut-out) on the back wall
    tl = add(base, "hologram_ghost", start=0.3, end=D - 0.3, src=_ghost_cutout(proj), x=0.8, y=0.2, w=0.36, h=0.3)
    out.append(("SC13-hologram-ghost", "Scan-line hologram ghost (mosaic build)", tl, "hologram_ghost"))
    # 14 countdown pinned to a four-point-tracked quad beside her head (stand-in for a laptop screen)
    tl = add(base, "countdown_screen", start=0.15, seconds=3, hold=0.3, corners=[list(c) for c in TIMER_QUAD],
             targets=[f"point:{k}" for k in TIMER_POINTS], sublabel="00:00")
    tl = ops.add_graphic(tl, {**SAMPLE, "start": 0, "end": D,
                              "props": {"spans": [{**SAMPLE["props"]["spans"][0], "text": "DEMO SCREEN - showcase only"}]}})
    out.append(("SC14-countdown-screen", "Countdown timer on a tracked screen quad", tl, "countdown_screen"))
    return out


# TL, TR, BR, BL (source-normalised): upper tree / window frame, clear of her head and arms (LK: 0-10 lost frames)
TIMER_QUAD = ((0.60, 0.10), (0.82, 0.12), (0.82, 0.27), (0.62, 0.26))
TIMER_POINTS = ("screen_tl", "screen_tr", "screen_br", "screen_bl")


def _ghost_cutout(proj: Project) -> str:
    """Half-body RGBA cut-out of the presenter (owner footage) from the SC02 subject matte, for the hologram demo."""
    import cv2
    import numpy as np
    out = proj.root / "media" / "showcase" / "ghost.png"
    if out.exists():
        return str(out)
    frames = sorted((REMOTION_ROOT / "public" / "jobs" / "showcase_SC02-text-behind-subject" / "subject").glob("*.png"))
    if not frames:
        raise RuntimeError("run `p1m showcase --only SC02` first (the hologram demo uses its subject matte)")
    im = cv2.imread(str(frames[len(frames) // 3]), cv2.IMREAD_UNCHANGED)
    ys, xs = np.nonzero(im[:, :, 3] > 128)
    y0, y1, x0, x1 = ys.min(), ys.max(), xs.min(), xs.max()
    crop = im[y0:y0 + int((y1 - y0) * 0.5), x0:x1 + 1]
    out.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out), crop)
    return str(out)


REEL_TITLES = {
    "SC01-editorial-typography": "Editorial typography", "SC02-text-behind-subject": "Text behind subject",
    "SC03-gradient-typography": "Gradient type", "SC04-neon-arc": "Neon arc behind subject",
    "SC05-follower-counter": "Animated counter", "SC06-floating-cards": "Floating video cards",
    "SC07-perspective-parallax": "Parallax depth", "SC08-tracked-property-info": "Motion-tracked labels",
    "SC09-kinetic-typography": "Kinetic typography", "SC10-sound-synced-graphics": "Sound-synced graphics",
    "SC11-neon-pills": "Neon pill listicle", "SC12-glass-notification": "Glass notification",
    "SC13-hologram-ghost": "Hologram ghost", "SC14-countdown-screen": "Countdown on a screen",
}
LABEL_TOP, LABEL_BOTTOM = 0.145, 0.755  # inside the Reels safe area (y 0.115-0.78), label height 0.06


def _label_slot(sid: str) -> float:
    """Top slot unless the segment's own foreground/overlay text sits there; then the bottom slot."""
    f = SHOW / f"{sid}.json"
    if not f.exists():
        return LABEL_TOP
    gs = json.loads(f.read_text())["timeline"].get("graphics", [])
    busy = any(g.get("layer") in ("foreground", "overlay") and not g.get("track") and g.get("y") is not None
               and abs(g["y"] - LABEL_TOP) < 0.07 for g in gs)
    return LABEL_BOTTOM if busy else LABEL_TOP


def _label_width(num: str, title: str, W: int = 1080) -> float:
    """Pill width (fraction of frame width) from the real font metrics of the label spans + padding."""
    from .captions.fonts import _pil_font, resolve

    def em_w(text, family, weight, size_px, tracking=0.0):
        f = resolve(family, weight, False)
        if not f:
            return len(text) * size_px * 0.62
        pil = _pil_font(f["path"], 200, weight if f["variable"] else None)
        return pil.getlength(text) * size_px / 200 + tracking * size_px * len(text)
    w = em_w(num, "Instrument Serif", 400, 0.05 * W) + em_w("  " + title.upper(), "Inter", 500, 0.024 * W, 0.14)
    return round((w + 2 * 0.035 * W) / W, 4)


def build_reel(project: str, seg: float = 3.0, log=print) -> dict:
    """30 s technique reel: 3 s of each rendered showcase composition, numbered editorial labels, flash + whoosh at
    every cut, composed by the same compositor (so labels/transitions/sound cues are timeline graphics too)."""
    from .render.pipeline import render
    proj = Project.open(project)
    exp = proj.dir("exports") / "showcase"
    titles = {r["id"]: r["title"] for r in json.loads((exp / "showcase_report.json").read_text())}
    # only the showcase compositions themselves (not SC00 reel, 4K tests or other variants)
    parts = sorted(exp / f"{sid}.mp4" for sid in titles if not sid.startswith("SC00") and (exp / f"{sid}.mp4").exists())
    if len(parts) < 2:
        raise RuntimeError("render the showcase first (p1m showcase)")
    src = proj.root / "media" / "showcase" / "reel_source.mp4"
    src.parent.mkdir(parents=True, exist_ok=True)
    inputs, filt = [], []
    for i, p in enumerate(parts):
        inputs += ["-ss", "0.15", "-t", f"{seg:.3f}", "-i", str(p)]
        filt.append(f"[{i}:v]setpts=PTS-STARTPTS,fps=30[v{i}];[{i}:a]asetpts=PTS-STARTPTS,aresample=48000[a{i}]")
    cat = "".join(f"[v{i}][a{i}]" for i in range(len(parts)))
    run(ffmpeg_base() + inputs + ["-filter_complex", ";".join(filt) + f";{cat}concat=n={len(parts)}:v=1:a=1[v][a]",
                                  "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "12", "-preset", "medium",
                                  "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", str(src).replace(".mp4", ".mov")])
    src = Path(str(src).replace(".mp4", ".mov"))
    info = probe(src)
    dur = round(len(parts) * seg, 3)
    tl = Timeline.model_validate({
        "project": proj.root.name, "version": 0, "output": {"width": 1080, "height": 1920, "fps": 30},
        "sources": {"reel": {"path": str(src), "duration": info["duration"], "fps": 30.0}},
        "clips": [{"id": "c1", "source": "reel", "src_in": 0.0, "src_out": min(dur, info["duration"])}],
        "captions": {"enabled": False}, "audio": {"dialogue": {"normalize_lufs": -16, "highpass_hz": None}},
        "export": {"renderer": "remotion"}})
    for i, p in enumerate(parts):
        a, b = i * seg, min(tl.duration, (i + 1) * seg)
        sid = p.stem
        title = REEL_TITLES.get(sid, titles.get(sid, sid))
        dur_lbl = b - 0.05 - (a + 0.1)
        y, pill_w = _label_slot(sid), _label_width(f"{i + 1:02d}", title)
        tl = ops.add_graphic(tl, {
            "id": f"label{i:02d}", "type": "group", "start": a + 0.1, "end": b - 0.05, "layer": "overlay", "x": 0.07,
            "y": y, "anchor": [0, 0.5], "width": 0.86, "height": 0.06,
            "reason": "name the technique on screen (inside the Reels safe area, clear of the segment's own text)",
            "children": [
                {"id": f"label{i:02d}_bg", "type": "shape", "start": 0, "end": dur_lbl, "x": 0, "y": 0.5,
                 "anchor": [0, 0.5], "width": pill_w, "height": 1.0, "reason": "legibility backing",
                 "props": {"kind": "pill"}, "style": {"glass": {"blur": 18, "tint": "rgba(16,14,20,0.55)"}},
                 "enter": {"preset": "wipe_right", "duration": 0.4, "easing": "out_expo"}},
                {"id": f"label{i:02d}_txt", "type": "text", "start": 0.08, "end": dur_lbl, "x": 0.035, "y": 0.5,
                 "anchor": [0, 0.5], "reason": "technique name",
                 "props": {"align": "left", "spans": [
                     {"text": f"{i + 1:02d}", "font": "Instrument Serif", "size": 0.05, "color": "#FFFFFF"},
                     {"text": "  " + title.upper(), "font": "Inter", "weight": 500, "size": 0.024, "tracking": 0.14,
                      "color": "#FFFFFF"}]},
                 "enter": {"preset": "rise", "duration": 0.45, "easing": "silk", "unit": "word", "stagger": 0.05,
                           "blur": 8}}],
            "exit": {"preset": "blur", "duration": 0.25, "easing": "in_cubic"}})
        if i:
            tl = ops.add_graphic(tl, {"id": f"cut{i:02d}", "type": "fx", "start": max(0.0, a - 0.08), "end": a + 0.22,
                                      "layer": "overlay", "x": 0.5, "y": 0.5, "width": 1, "height": 1,
                                      "reason": "subtle light flash on the cut",
                                      "props": {"kind": "flash", "at": 0.06, "duration": 0.2, "peak": 0.3},
                                      "sfx": [{"on": "enter", "tag": "whoosh", "gain_db": -20, "offset": -0.08}]})
    out = exp / "SC00-reel.mp4"
    res = render(tl, out, proj.root, mode="final", log=log)
    return res


def build(project: str, source: str | None = None, t0: float = 0.3, t1: float | None = None, render: bool = True,
          only: list[str] | None = None, log=print) -> list[dict]:
    from .analysis.points import save_point, track_point
    proj = Project.open(project)
    source = source or next(iter(proj.meta["sources"]))
    s = proj.meta["sources"][source]
    t1 = t1 or min(s["duration"] - 0.05, t0 + 30)
    pts_file = proj.dir("analysis") / f"{source}.points.json"
    have = json.loads(pts_file.read_text()) if pts_file.exists() else {}
    want = {"silver": (0.45, 0.18), "gold": (0.86, 0.57), **dict(zip(TIMER_POINTS, TIMER_QUAD))}
    for pid, (x, y) in want.items():
        if pid not in have:
            save_point(proj.dir("analysis"), source, pid, track_point(Path(s["original"]), 1.0, x, y, 0.0, s["duration"]))
    info = {source: probe(Path(s["original"]))}
    resolve = make_resolver(proj.root)
    SHOW.mkdir(parents=True, exist_ok=True)
    exp = proj.dir("exports") / "showcase"
    exp.mkdir(parents=True, exist_ok=True)
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    results = []
    for sid, title, tl, effect in specs(proj, source, t0, t1):
        if only and not any(sid.startswith(o) for o in only):
            continue
        log(f"[showcase] {sid}: {title}")
        prep = prepare_job(tl, proj.root, mode="final", w=1080, h=1920, resolve=resolve, source_info=info,
                           use_proxies=False, job_id=f"showcase_{sid}", log=log)
        props = json.loads(Path(prep["props"]).read_text())
        (SHOW / f"{sid}.json").write_text(json.dumps(props), encoding="utf-8")
        r = {"id": sid, "title": title, "effect": effect, "report": prep["report"]}
        if render:
            silent = prep["job"] / "video.mp4"
            run_remotion(prep["props"], silent, crf=16, composition=sid)
            out = exp / f"{sid}.mp4"
            run(ffmpeg_base() + ["-i", str(silent), "-i", str(prep["audio"]["path"]), "-map", "0:v:0", "-map", "1:a:0",
                                 "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)])
            rep = validate_output(out, tl, 1080, 1920)
            r.update(output=str(out), validation_ok=rep["ok"], checks=rep["checks"])
            # stills: early / middle / late for inspection; the middle one becomes the registry preview
            dur = tl.duration
            for k, frac in enumerate((0.25, 0.55, 0.85)):
                p = exp / f"{sid}_{k}.jpg"
                run(ffmpeg_base() + ["-ss", f"{dur * frac:.3f}", "-i", str(out), "-frames:v", "1", "-q:v", "3", str(p)])
            shutil.copy2(exp / f"{sid}_1.jpg", PREVIEWS / f"{effect}.jpg")
            log(f"  -> {out.name} validation {'PASSED' if rep['ok'] else 'FAILED'}")
        results.append(r)
    # merge: an --only run updates its entries and keeps the others (the reel reads every composition from here)
    rp = exp / "showcase_report.json"
    merged = {e["id"]: e for e in (json.loads(rp.read_text()) if rp.exists() else [])}
    merged.update({e["id"]: e for e in results})
    write_json(rp, [merged[k] for k in sorted(merged)])
    return results
