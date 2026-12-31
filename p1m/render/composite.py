"""Remotion compositor pipeline (Phase 2): the engine prepares pixels, Remotion composes the creative layers.

  engine  : audio mix (+ sound cues from graphics) | plate.mp4 (footage: decode, HDR/LUT, camera, NO captions)
            | subject/%06d.png (RGBA presenter, only frames that have background/behind-subject graphics)
            | per-frame screen positions of motion-tracked elements
  Remotion: plate -> background -> behind_subject -> subject -> foreground -> captions -> overlay   (P1MComposite)
  engine  : mux video + audio, QA (validate_output)

Masks and tracked graphics are mapped with the SAME per-frame affine matrix that warped the footage, so they stay
aligned through zooms, pans and reframing. Masks are generated (SAM 2, cached) only for the source ranges that
depth layers need. If a mask is flagged as unreliable, the affected behind-subject elements are moved to the
foreground for that render (spec: foreground-text fallback) and the report says so."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from ..masking.refine import crisp_matte, refine
from ..project import ENGINE_ROOT, LIBRARY_ROOT
from ..timeline.schema import Element, MaskSpec, SfxEvent, Timeline, Track
from ..util import P1MError, ffmpeg_base, fingerprint, read_json, run, write_json

REMOTION_ROOT = ENGINE_ROOT / "remotion"
JOBS_DIR = REMOTION_ROOT / "public" / "jobs"
DEPTH_LAYERS = ("background", "behind_subject")
MIN_BAD_RUN = 3  # consecutive unreliable mask frames that trigger the foreground fallback


def uses_remotion(tl: Timeline) -> bool:
    follow = tl.captions.enabled and tl.captions.style.follow is not None and bool(tl.captions.items)
    return tl.export.renderer == "remotion" or (tl.export.renderer == "auto" and (bool(tl.graphics) or follow))


CAPTIONS_KEY = "__captions__"  # job.tracks key of the caption follow offsets [[frame, dx, dy], ...]


# ------------------------------------------------------------------ element time helpers
def abs_walk(tl: Timeline):
    """(element, absolute start, absolute end, top-level element) for every element in the composition."""
    def rec(e: Element, offset: float, top: Element):
        a, b = offset + e.start, offset + e.end
        yield e, a, b, top
        for c in e.children:
            yield from rec(c, a, top)
    for g in tl.graphics:
        yield from rec(g, 0.0, g)


QUAD_KEY = "{id}#q{i}"  # job.tracks key of quad corner i (TL, TR, BR, BL) - read by remotion ElementView


def track_specs(tl: Timeline) -> dict[str, tuple[Track, float, float, bool]]:
    """Everything the plate pass must resolve per frame: {key: (track, abs start, abs end, required)}.
    Element tracks use the element id; quad corners use QUAD_KEY. Quad corners with static `corners` as a fallback
    are optional (no data -> the static corner is used)."""
    out: dict[str, tuple[Track, float, float, bool]] = {}
    fol = tl.captions.style.follow
    if fol is not None and tl.captions.enabled and tl.captions.items:
        out[CAPTIONS_KEY] = (Track(target=fol.target, smoothing=0.0), 0.0, tl.duration, True)
    for e, a, b, _ in abs_walk(tl):
        if e.track:
            out[e.id] = (e.track, a, b, True)
        if e.quad and e.quad.targets:
            for i, tgt in enumerate(e.quad.targets):
                out[QUAD_KEY.format(id=e.id, i=i)] = (Track(target=tgt, smoothing=e.quad.smoothing), a, b,
                                                      e.quad.corners is None)
    return out


def _merge(iv: list[list[float]], gap: float = 0.0) -> list[list[float]]:
    out: list[list[float]] = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1] + gap:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return out


def depth_intervals(tl: Timeline, pad: float = 0.15) -> list[list[float]]:
    """Timeline intervals that need the isolated subject (top-level layer decides; children inherit it)."""
    iv = [[max(0.0, g.start - pad), min(tl.duration, g.end + pad)] for g in tl.graphics if g.layer in DEPTH_LAYERS]
    return _merge(iv)


def mask_plan(tl: Timeline, intervals: list[list[float]]) -> list[MaskSpec]:
    """Source ranges needing masks -> explicit MaskSpecs that cover them, else automatic ones."""
    need: dict[str, list[list[float]]] = {}
    for c, cs in zip(tl.clips, tl.clip_starts()):
        for a, b in intervals:
            lo, hi = max(a, cs), min(b, cs + c.duration)
            if hi > lo:
                need.setdefault(c.source, []).append([c.src_at(lo - cs), c.src_at(hi - cs)])
    plan: list[MaskSpec] = []
    for sid, ranges in need.items():
        for a, b in _merge(ranges, gap=0.5):
            cover = next((m for m in tl.masks if m.source == sid and m.src_in <= a + 1e-3 and m.src_out >= b - 1e-3),
                         None)
            plan.append(cover or MaskSpec(id=f"auto_{sid}_{a:.2f}", source=sid, src_in=round(a, 3), src_out=round(b, 3)))
    uniq = {m.id: m for m in plan}
    return list(uniq.values())


def _report(base_dir: Path, sid: str) -> dict:
    p = base_dir / "analysis" / f"{sid}.report.json"
    return read_json(p) if p.exists() else {}


def ensure_masks(tl: Timeline, base_dir: Path, resolve, source_info: dict, plan: list[MaskSpec], log=print):
    import torch

    from ..masking import head_pass, hints
    from ..masking.sam2_masks import MaskSequence, default_prompts, generate
    out = []
    for spec in plan:
        src = tl.sources[spec.source]
        path = resolve(src, False)
        fps = ((source_info.get(spec.source) or {}).get("video") or {}).get("fps") or tl.output.fps
        prompts = [p.model_dump() for p in spec.prompts]
        track = _report(base_dir, spec.source).get("track")
        only_picked = False
        if not prompts:
            first = default_prompts(track, spec.src_in, spec.src_out)
            prompts = hints.pick(path, fingerprint(path), fps, first, track, base_dir / "masks" / spec.source,
                                 spec.model, log=log)
            # a mask from before the hints were picked may have lost the cap: only a CPU host (minutes to remake one)
            # still takes it, and only when the tracker's hint was right
            only_picked = prompts != first or torch.cuda.is_available()
        d = generate(path, fingerprint(path), spec.src_in, spec.src_out, fps, prompts,
                     base_dir / "masks" / spec.source, model=spec.model, log=log,
                     allow_superset=not spec.prompts, picked=not spec.prompts, only_picked=only_picked)  # owner-corrected prompts always get an exact run
        seq = MaskSequence(d)
        if spec.refine.mode == "crisp" and head_pass.enabled() and seq.head is None:
            try:
                if head_pass.generate_head(path, seq, model=spec.model, log=log):
                    seq = MaskSequence(d)
            except Exception as e:  # noqa: BLE001 - the main mask still works; crisp mode falls back to it
                log(f"  [mask] head close-up skipped: {type(e).__name__}: {e}")
        seq.unsure = hints.check_head(seq, track)
        if seq.dropped:
            log(f"  [mask] {len(seq.dropped)} close-up frame(s) had lost part of the head: main mask used there")
        for a, b in seq.unsure:
            log(f"  ! [mask] {spec.source} {a:.2f}-{b:.2f}s: the cutout is unsure about the head or hat")
        out.append((spec, seq))
    return out


def apply_mask_fallbacks(tl: Timeline, masks) -> tuple[Timeline, list[str]]:
    """Behind-subject elements overlapping flagged (unreliable) mask frames -> foreground, with a warning."""
    flagged: list[list[float]] = []
    for c, cs in zip(tl.clips, tl.clip_starts()):
        for spec, seq in masks:
            if spec.source != c.source:
                continue
            fps_m = seq.meta["fps"]
            for a, b in seq.meta["flagged_ranges"]:
                if (b - a) * fps_m + 1 < MIN_BAD_RUN:
                    continue  # isolated glitches are softened by the temporal blend; not worth losing the effect
                lo, hi = max(a, c.src_in), min(b + 1 / fps_m, c.src_out)
                if hi > lo:
                    flagged.append([cs + c.tau_at(lo), cs + c.tau_at(hi)])
    warnings = []
    if not flagged:
        return tl, warnings
    d = tl.model_dump()
    for g in d["graphics"]:
        if g["layer"] in DEPTH_LAYERS and any(a < g["end"] and b > g["start"] for a, b in flagged):
            warnings.append(f"mask unreliable during '{g['id']}' ({g['start']:.2f}-{g['end']:.2f}s): "
                            f"moved from {g['layer']} to foreground for this render")
            g["layer"] = "foreground"
    return Timeline.model_validate(d), warnings


# ------------------------------------------------------------------ tracking -> screen
def lowpass(x: np.ndarray, seconds: float, fps: float) -> np.ndarray:
    """Zero-phase Gaussian low-pass (sigma = seconds / 2.5, edge-padded): no lag, no overshoot."""
    sigma = seconds * fps / 2.5
    if sigma < 0.5 or len(x) < 2:
        return x
    r = int(np.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    return np.convolve(np.pad(x, (r, r), mode="edge"), k, mode="valid")[:len(x)]


def lowpass_track(samples: list, seconds: float, fps: float) -> list:
    """[[frame, x, y], ...] low-passed per contiguous run of frames."""
    if seconds <= 0 or len(samples) < 3:
        return samples
    out, run = [], []

    def flush():
        if run:
            a = np.array(run, dtype=np.float64)
            xs, ys = lowpass(a[:, 1], seconds, fps), lowpass(a[:, 2], seconds, fps)
            out.extend([int(f), round(float(x), 5), round(float(y), 5)] for f, x, y in zip(a[:, 0], xs, ys))
    for p in samples:
        if run and p[0] != run[-1][0] + 1:
            flush()
            run = []
        run.append(p)
    flush()
    return out


def caption_follow_offsets(samples: list, follow, fps: float) -> list:
    """Nose screen positions [[frame, x, y], ...] -> caption offsets [[frame, dx, dy], ...]: (nose - ref) x strength,
    on the chosen axes, zero-phase low-passed over `follow.smoothing` seconds."""
    if not samples:
        return []
    arr = np.array(samples, dtype=np.float64)
    dx = (arr[:, 1] - follow.ref[0]) * follow.strength
    dy = (arr[:, 2] - follow.ref[1]) * follow.strength
    if follow.axes == "y":
        dx[:] = 0
    if follow.axes == "x":
        dy[:] = 0
    dx, dy = lowpass(dx, follow.smoothing, fps), lowpass(dy, follow.smoothing, fps)
    return [[int(f), round(float(a), 5), round(float(b), 5)] for f, a, b in zip(arr[:, 0], dx, dy)]


def _track_point(track: dict | None, src_t: float, target: str, points: dict | None = None,
                 lock: dict | None = None):
    from ..analysis.tracking import subject_at
    if target == "nose":
        if lock:
            from ..analysis.facelock import lock_at
            p = lock_at(lock, src_t)
            return None if p is None else (p[0], p[1])
        target = "face"  # no face-lock path: the detector's face centre (6 fps) is the fallback
    if target.startswith("point:"):
        from ..analysis.points import point_at
        return point_at(points or {}, target.split(":", 1)[1], src_t)
    if not track:
        return None
    s = subject_at(track, src_t)
    if not s or not s.get("person"):
        return None
    x0, y0, x1, y1 = s["person"]
    f = s.get("face")
    if target == "face" and f:
        return f["x"], f["y"]
    if target == "face_top" and f:
        return f["x"], f["y"] - f["r"] * 1.1
    if target == "subject_top":
        return (x0 + x1) / 2, y0
    return (x0 + x1) / 2, (y0 + y1) / 2


def safe_zone_issues(tl: Timeline) -> list[str]:
    """Foreground/overlay text whose anchor sits in the platform UI zones (same zones as the caption engine)."""
    from ..captions.ass import safe_rect
    x0, y0, x1, y1 = safe_rect(tl.output, tl.captions.style.platform)
    W, H = tl.output.width, tl.output.height
    out = []
    for g in tl.graphics:
        if g.layer not in ("foreground", "overlay") or g.track:
            continue
        has_text = any(e.type in ("text", "counter") for e in g.walk())
        if has_text and not (y0 / H <= g.y <= y1 / H and x0 / W <= g.x <= x1 / W):
            out.append(f"'{g.id}' at ({g.x:.2f}, {g.y:.2f}) is in the {tl.captions.style.platform} UI zone "
                       f"(safe area y {y0 / H:.2f}-{y1 / H:.2f}, x {x0 / W:.2f}-{x1 / W:.2f})")
    return out


def face_overlaps(tl: Timeline, face_screen: dict[int, tuple[float, float, float]]) -> list[str]:
    """Spec: graphics must not cover faces. Foreground/overlay text whose anchor point falls on the tracked face
    (screen space, through the camera) for more than a few frames is reported."""
    if not face_screen:
        return []
    fps = tl.output.fps
    out = []
    for e, a, b, top in abs_walk(tl):
        if e.type not in ("text", "counter") or top.layer not in ("foreground", "overlay") or e.track or e is not top:
            continue
        hits = 0
        for f, (fx, fy, fr) in face_screen.items():
            if a <= f / fps < b:
                ar = 1920 / 1080 if tl.output.height > tl.output.width else 1.0
                if abs(e.x - fx) < fr * 1.3 and abs(e.y - fy) * ar < fr * 1.1:
                    hits += 1
        if hits >= 3:
            out.append(f"'{e.id}' (y={e.y:.2f}) overlaps the presenter's face for ~{hits * 3 / fps:.1f}s - move it "
                       f"above/below the face or onto the behind_subject layer")
    return out


# ------------------------------------------------------------------ sound cues
def expand_graphics_sfx(tl: Timeline) -> list[SfxEvent]:
    from ..plan import sfx_search
    from ..sound_rules import RULES, resolve_tag
    out, n_rule = [], {}
    for e, a, b, _ in abs_walk(tl):
        for k, cue in enumerate(e.sfx):
            if cue.on == "enter":
                t = a + (e.enter.delay if e.enter else 0.0)
            elif cue.on == "exit":
                t = b - (e.exit.duration if e.exit else 0.0)
            else:
                t = a + float(cue.on)
            t += cue.offset
            path = cue.path
            if not path and cue.tag in RULES:               # owner sound rule ('ui_enter', 'hero_word', ...)
                hit = resolve_tag(cue.tag, n_rule.get(cue.tag, 0))
                n_rule[cue.tag] = n_rule.get(cue.tag, 0) + 1
                if hit:
                    path, t = hit[0], t + hit[1]
                else:
                    continue                                # the rule has no sound on this machine
            if not path and cue.tag:
                hits = sfx_search([cue.tag])
                if not hits:
                    raise P1MError(f"element {e.id}: no SFX tagged '{cue.tag}' in library/sfx")
                path = hits[0]["path"]
            if not path:
                raise P1MError(f"element {e.id}: sound cue needs a tag or a path")
            out.append(SfxEvent(id=f"g_{e.id}_{k}", path=str(path), at=max(0.0, round(t, 3)), gain_db=cue.gain_db,
                                pitch=cue.pitch, fade_in=cue.fade_in, fade_out=cue.fade_out, tag=cue.tag,
                                reason=f"graphic {e.id} {cue.on}"))
    return out


# ------------------------------------------------------------------ exports shared with `p1m remotion-sync`
def export_fonts(pub: Path) -> list[dict]:
    from ..captions.fonts import ascent_ratio, index as font_index, line_em
    fonts_pub = pub / "fonts"
    fonts_pub.mkdir(parents=True, exist_ok=True)
    out = []
    for k, f in enumerate(font_index()):
        src = Path(f["path"])
        safe = f"{k:03d}_" + re.sub(r"[^A-Za-z0-9._-]+", "_", src.name)  # VF names contain [ , ] -> URL-safe
        dst = fonts_pub / safe
        if not dst.exists() or dst.stat().st_size != src.stat().st_size:
            shutil.copy2(src, dst)
        le = line_em(str(src))
        out.append({"family": f["family"], "weight": f["weight"], "italic": f["italic"],
                    "weight_range": f.get("weight_range"), "file": f"fonts/{safe}", "line_em": round(le, 4),
                    # libass line box = win ascent + win descent: the preview overrides the browser's metrics with
                    # these so line boxes (and vertical centring) match libass exactly
                    "ascent_em": round(le * ascent_ratio(str(src)), 4),
                    "descent_em": round(le * (1 - ascent_ratio(str(src))), 4)})
    return out


def export_captions(tl: Timeline, d: dict) -> None:
    """Add the engine's caption layout + resolved typography to a timeline dict (Remotion draws the same thing)."""
    from ..captions.ass import _Layout, _merged_style
    for it_json, it in zip(d["captions"]["items"], tl.captions.items):
        st = _merged_style(tl.captions.style, it)
        lay = _Layout(tl.output, st, it)
        it_json["layout"] = lay.export()
        if st.mode == "word":
            # word mode shows one word at a time and libass lays each word out on its own (ass.item_events):
            # export the same single-word layouts, or the preview shrinks/moves words to fit the whole page
            it_json["word_layouts"] = [
                _Layout(tl.output, st, it.model_copy(update={"words": [w.model_copy(update={"break_before": False})]}))
                .export() for w in it.words]
        it_json["typo"] = [{"text": ty.text, "family": ty.family, "weight": ty.weight, "italic": ty.italic,
                            "color": ty.color, "gradient": ty.gradient, "scale": ty.scale, "outline": ty.outline,
                            "role": ty.role} for ty in lay.typo]


# ------------------------------------------------------------------ the render
def condition_card_media(src: Path, cache_dir: Path) -> Path:
    """Owner media for cards gets the same treatment as the plate: HDR (HLG/PQ) -> SDR BT.709, rotation applied,
    H.264 (browser-decodable), long side <= 1080. Cached per (file fingerprint, chain). Images are returned as-is
    unless the browser cannot decode them (HEIC/TIFF -> JPEG)."""
    from ..env.gpu import libplacebo_available
    from ..media.probe import probe
    from ..util import params_key
    from .video import hdr_to_sdr_chain
    ext = src.suffix.lower()
    if ext in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        return src
    info = probe(src)
    v = info.get("video") or {}
    cache_dir.mkdir(parents=True, exist_ok=True)
    if not info.get("duration") or ext in (".heic", ".heif", ".tif", ".tiff"):
        out = cache_dir / f"card_{params_key(fingerprint(src), 'img-v1')}.jpg"
        if not out.exists():
            run(ffmpeg_base() + ["-i", str(src), "-frames:v", "1", "-q:v", "2", str(out)])
        return out
    trc = (v.get("color_transfer") or "").lower()
    hdr = None
    if trc in ("arib-std-b67", "smpte2084"):
        hdr = "libplacebo" if libplacebo_available() else "zscale"
    from ..env.gpu import vulkan_is_software
    key = params_key(fingerprint(src), "card-v1", hdr, *(["sw"] if hdr == "libplacebo" and vulkan_is_software() else []))
    out = cache_dir / f"card_{key}.mp4"
    if out.exists():
        return out
    chain = hdr_to_sdr_chain(v, hdr) if hdr else []
    long = max(v.get("width") or 1080, v.get("height") or 1920)
    scale = "scale='if(gt(iw,ih),min(1080,iw),-2)':'if(gt(iw,ih),-2,min(1080,ih))':flags=bicubic"
    vf = ",".join(chain + [scale, "format=yuv420p", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"])
    pre = ["-init_hw_device", "vulkan"] if hdr == "libplacebo" else []
    run(ffmpeg_base() + pre + ["-i", str(src), "-an", "-vf", vf, "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                               "-g", "15", "-movflags", "+faststart", str(out)])
    _ = long
    return out


def _link_media(tl: Timeline, d: dict, base_dir: Path, job: Path, job_rel: str) -> None:
    """Media cards reference owner footage/images (project-relative or absolute). They are conditioned like the plate
    (condition_card_media) and linked into the job folder so Remotion can serve them; originals are never modified."""
    (job / "media").mkdir(exist_ok=True)

    def fix(e: dict):
        if e["type"] == "media" and e["props"].get("src") and not str(e["props"]["src"]).startswith(("jobs/", "http")):
            src = Path(e["props"]["src"])
            src = src if src.is_absolute() else base_dir / src
            if not src.exists():
                raise P1MError(f"media element {e['id']}: file not found {src}")
            ready = condition_card_media(src, base_dir / "cache" / "cards")
            dst = job / "media" / f"{e['id']}_{ready.name}"
            if not dst.exists():
                try:
                    os.link(ready, dst)
                except OSError:
                    shutil.copy2(ready, dst)
            e["props"]["src"] = f"{job_rel}/media/{dst.name}"
        for ch in e["children"]:
            fix(ch)
    for g in d["graphics"]:
        fix(g)


def prepare_job(tl: Timeline, base_dir: Path, *, mode: str, w: int, h: int, resolve, source_info: dict,
                use_proxies: bool, job_id: str, log=print, with_audio: bool = True) -> dict:
    """Everything Remotion needs: masks, plate, subject frames, tracks, media links, audio mix, props.json.
    Returns {"props": path, "audio": {...} | None, "report": {...}, "job": dir}."""
    from .audio import render_audio
    from .video import FrameRenderer, encode
    fps = tl.output.fps
    job = JOBS_DIR / job_id
    shutil.rmtree(job, ignore_errors=True)
    (job / "subject").mkdir(parents=True)
    report: dict = {"job": job_id, "warnings": []}

    # 1. masks (only where depth layers need them) + fallbacks
    intervals = depth_intervals(tl)
    masks = []
    if intervals:
        log(f"[composite] depth layers in {len(intervals)} interval(s): masks (SAM 2, cached)")
        masks = ensure_masks(tl, base_dir, resolve, source_info, mask_plan(tl, intervals), log)
        tl, warns = apply_mask_fallbacks(tl, masks)
        report["warnings"] += warns
        for wmsg in warns:
            log("  ! " + wmsg)
        intervals = depth_intervals(tl)
    report["masks"] = [{"id": s.id, "source": s.source, "range": [s.src_in, s.src_out],
                        "flagged_ranges": q.meta["flagged_ranges"], "unsure_head": q.unsure, "seconds": q.meta["seconds"]} for s, q in masks]

    # 2. audio (dialogue, music, sfx + graphics sound cues)
    gsfx = expand_graphics_sfx(tl)
    report["graphics_sfx"] = [e.model_dump() for e in gsfx]
    audio = None
    if with_audio:
        log("[composite] mixing audio")
        audio = render_audio(tl, resolve, job / "audio_work", use_proxies, extra_sfx=gsfx)

    # 3. plate + subject frames + tracks (one pass, same transform for everything)
    log("[composite] rendering plate + subject layer")
    tracked = track_specs(tl)
    src_tracks = {sid: _report(base_dir, sid).get("track") for sid in {c.source for c in tl.clips}}
    from ..analysis.facelock import ensure_for_timeline
    locks = ensure_for_timeline(tl, base_dir, resolve, log)
    src_points = {sid: (read_json(base_dir / "analysis" / f"{sid}.points.json")
                        if (base_dir / "analysis" / f"{sid}.points.json").exists() else {})
                  for sid in {c.source for c in tl.clips}}
    tracks_out: dict[str, list] = {k: [] for k in tracked}
    subject_frames: list[int] = []
    total = round(tl.duration * fps)
    face_screen: dict[int, tuple[float, float, float]] = {}  # frame -> face (x, y, r) in output-normalised coords

    # P3 plate cache: the pass below depends only on the picture side of the timeline -> content-hashed folder
    from .segcache import plate_key
    used = sorted({c.source for c in tl.clips})
    blobs = [f.read_bytes() for sid in used for f in (base_dir / "analysis" / f"{sid}.report.json",
                                                      base_dir / "analysis" / f"{sid}.points.json",
                                                      base_dir / "analysis" / f"{sid}.facelock.json")
             if f.exists() and (f.suffixes[-2:] != [".facelock", ".json"] or sid in locks)]
    pkey = plate_key(tl.model_dump(mode="json"), w=w, h=h, mode=mode, use_proxies=use_proxies, intervals=intervals,
                     mask_dirs=[f"{s.model_dump_json()}|{q.dir.name}" + (f"|{q.dropped}" if q.dropped else "")
                                for s, q in masks],
                     tracked={k: [v[0].model_dump(mode="json"), v[1], v[2], v[3]] for k, v in tracked.items()},
                     source_fingerprints={sid: fingerprint(resolve(tl.sources[sid], use_proxies)) for sid in used},
                     analysis_blobs=blobs)
    pdir = JOBS_DIR / f"plate_{pkey}"
    state_f = pdir / "state.json"
    if state_f.exists() and (pdir / "plate.mp4").exists():
        st = read_json(state_f)
        tracks_out, subject_frames = st["tracks"], st["subject_frames"]
        face_screen = {int(k): tuple(v) for k, v in st["face_screen"].items()}
        lock_report = st.get("lock_report", {})
        report["plate_cache"] = "hit"
        os.utime(pdir)  # recently used -> kept by prune_jobs
        log(f"[composite] plate + subject layer reused from cache (plate_{pkey})")
    else:
        report["plate_cache"] = "miss"
        lock_report: dict = {}
        tmp = JOBS_DIR / f"plate_{pkey}.tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        (tmp / "subject").mkdir(parents=True)
        _plate_pass(tl, tmp, resolve=resolve, source_info=source_info, w=w, h=h, mode=mode, use_proxies=use_proxies,
                    fps=fps, total=total, intervals=intervals, masks=masks, tracked=tracked, src_tracks=src_tracks,
                    src_points=src_points, tracks_out=tracks_out, subject_frames=subject_frames,
                    face_screen=face_screen, locks=locks, lock_report=lock_report)
        write_json(tmp / "state.json", {"tracks": tracks_out, "subject_frames": subject_frames,
                                        "face_screen": {str(k): list(v) for k, v in face_screen.items()},
                                        "lock_report": lock_report})
        shutil.rmtree(pdir, ignore_errors=True)
        tmp.rename(pdir)
    if lock_report:
        report["face_lock"] = lock_report
        for mid, r in lock_report.items():
            log(f"[composite] face lock {mid}: zoom needed {r['zoom_needed']:.3f}"
                + ("" if r["auto_zoom"] else " (auto_zoom off: the lock gives way at the frame edges)"))
    for k, (trk, _a, _b, _r) in tracked.items():
        if trk.lowpass > 0 and tracks_out.get(k):
            tracks_out[k] = lowpass_track(tracks_out[k], trk.lowpass, fps)
    if tracks_out.get(CAPTIONS_KEY):
        tracks_out[CAPTIONS_KEY] = caption_follow_offsets(tracks_out[CAPTIONS_KEY], tl.captions.style.follow, fps)
    missing = [k for k, v in tracks_out.items() if not v and tracked[k][3]]
    tracks_out = {k: v for k, v in tracks_out.items() if v}
    if missing:
        raise P1MError(f"tracked elements without subject track data: {missing} (run `p1m analyze` with tracking)")
    for wmsg in face_overlaps(tl, face_screen) + safe_zone_issues(tl):
        report["warnings"].append(wmsg)
        log("  ! " + wmsg)
    report["hidden_words"] = hidden_words(tl, pdir / "subject", subject_frames, fps)
    for x in report["hidden_words"]:
        wmsg = f"'{x['text']}' ({x['t']:.2f}s) is hidden behind the person: up to {x['share']:.0%} of it, for {x['seconds']:.1f}s"
        report["warnings"].append(wmsg)
        log("  ! " + wmsg)

    # 4. props for Remotion
    d = tl.model_dump(mode="json")
    export_captions(tl, d)
    pub = REMOTION_ROOT / "public"
    _link_media(tl, d, base_dir, job, f"jobs/{job_id}")
    fonts = export_fonts(pub)
    d["fonts"] = fonts
    props = {"timeline": d, "job": {
        "id": job_id, "width": w, "height": h, "fps": fps, "frames": total,
        "plate": f"jobs/plate_{pkey}/plate.mp4", "subjectDir": f"jobs/plate_{pkey}/subject",
        "subjectFrames": _frame_ranges(subject_frames), "tracks": tracks_out, "fonts": fonts}}
    props_path = job / "props.json"
    props_path.write_text(json.dumps(props), encoding="utf-8")
    (JOBS_DIR / "latest.json").write_text(json.dumps(props), encoding="utf-8")  # Studio preview of the last job
    report["subject_frames"] = len(subject_frames)
    return {"props": props_path, "audio": audio, "report": report, "job": job, "frames": total, "plate_key": pkey}


def hidden_words(tl: Timeline, subject_dir: Path, subject_frames: list[int], fps: float) -> list[dict]:
    """Every Word captions behind the person, measured on the cutout this render uses (caps, hair, zooms and all):
    white words that are more than 10 % covered for 0.2 s or longer, and big words more than half covered while they
    are up. [{"id", "text", "t", "share", "seconds"}]"""
    from ..graphics.everyword import ink, slide_at
    k = tl.output.width / tl.output.height
    words = []
    for g in tl.graphics:
        s = (g.props or {}).get("everyword") if g.type == "text" else None
        if s and g.layer == "behind_subject":
            w = s.get("fit") or ink(s["text"], int(s.get("weight") or 800), float(s.get("tracking", -0.07)))[1] * s["size"]
            words.append((g, s, w, 0.7 * s["size"] * k, []))
    have = set(subject_frames)
    step = max(1, round(fps / 8))
    for f in range(0, max(have, default=-1) + 1, step):
        t = f / fps
        up = [x for x in words if x[0].start + 0.13 <= t < x[0].end - 0.2]     # not while it flies in or out
        if not up or f not in have:
            continue
        pic = cv2.imread(str(subject_dir / f"{f:06d}.png"), cv2.IMREAD_UNCHANGED)
        if pic is None or pic.shape[2] < 4:
            continue
        H, W = pic.shape[:2]
        for g, s, w, h, seen in up:
            d = 0.0 if s.get("quick") else slide_at(t - g.start, g.end - g.start, s.get("dist") or 0.28)
            dx, dy = {"left": (-d, 0), "right": (d, 0), "top": (0, -d * k)}.get(s.get("from"), (0, d * k))
            x0, x1 = max(0.0, g.x + dx - w / 2), min(1.0, g.x + dx + w / 2)
            y0, y1 = max(0.0, g.y + dy - h / 2), min(1.0, g.y + dy + h / 2)
            box = pic[int(y0 * H):int(y1 * H) + 1, int(x0 * W):int(x1 * W) + 1, 3]
            seen.append(float((box > 127).mean()) if box.size else 0.0)
    out = []
    for g, s, _w, _h, seen in words:
        big = bool(s.get("light"))
        bad = [v for v in seen if v > (0.5 if big else 0.10)]
        secs = len(bad) * step / fps
        if (big and len(bad) > len(seen) / 2) or (not big and secs >= 0.2):
            out.append({"id": g.id, "text": s["text"], "t": round(g.start, 2), "share": round(max(bad), 2),
                        "seconds": round(secs, 2)})
    return out


def _plate_pass(tl: Timeline, pdir: Path, *, resolve, source_info, w, h, mode, use_proxies, fps, total, intervals,
                masks, tracked, src_tracks, src_points, tracks_out, subject_frames, face_screen,
                locks=None, lock_report=None) -> None:
    """One pass over every output frame: plate video, subject RGBA frames (depth ranges), tracked positions and
    face positions (same transform for everything). Fills the passed containers; writes into `pdir`."""
    from .video import FrameRenderer, encode
    fr = FrameRenderer(tl, resolve, source_info, w, h, use_proxies, quality="final" if mode == "final" else "draft",
                       locks=locks)

    def frames():
        smooth: dict[str, tuple[float, float]] = {}
        for gi, frame, info in fr.clip_frames(with_info=True):
            t = gi / fps
            if gi % 3 == 0:
                trk = src_tracks.get(info["source"])
                if trk:
                    from ..analysis.tracking import subject_at
                    s = subject_at(trk, info["src_t"])
                    if s and s.get("face"):
                        M = info["M"]
                        fx, fy = s["face"]["x"] * info["dw"], s["face"]["y"] * info["dh"]
                        face_screen[gi] = ((M[0, 0] * fx + M[0, 1] * fy + M[0, 2]) / w,
                                           (M[1, 0] * fx + M[1, 1] * fy + M[1, 2]) / h,
                                           s["face"]["r"] * info["dw"] * float(np.hypot(M[0, 0], M[1, 0])) / w)
            if intervals and any(a <= t < b for a, b in intervals):
                hit = next(((s, q) for s, q in masks if s.source == info["source"] and q.covers(info["src_t"])), None)
                if hit:
                    spec, seq = hit
                    rf = spec.refine
                    if rf.mode == "crisp":
                        a = crisp_matte(seq, info["src_t"], info["M"], info["dw"], info["dh"], frame,
                                        temporal=rf.temporal, edge=rf.edge, choke=rf.choke, feather=rf.feather)
                    else:
                        p = seq.at(info["src_t"], rf.temporal)
                        mh, mw = p.shape
                        M = info["M"].copy()
                        M[:, :2] = M[:, :2] @ np.diag([info["dw"] / mw, info["dh"] / mh])  # mask px -> decoded px
                        warped = cv2.warpAffine(p, M, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
                        a = refine(warped, frame, edge=rf.edge, choke=rf.choke, feather=rf.feather)
                    rgba = np.dstack([frame, np.clip(a * 255 + 0.5, 0, 255).astype(np.uint8)])
                    cv2.imwrite(str(pdir / "subject" / f"{gi:06d}.png"), rgba, [cv2.IMWRITE_PNG_COMPRESSION, 1])
                    subject_frames.append(gi)
            for eid, (trk, a, b, _req) in tracked.items():
                if a - 0.1 <= t <= b + 0.1:
                    pt = _track_point(src_tracks.get(info["source"]), info["src_t"], trk.target,
                                      src_points.get(info["source"]), (locks or {}).get(info["source"]))
                    if pt is None:
                        continue
                    M = info["M"]
                    ox = M[0, 0] * pt[0] * info["dw"] + M[0, 1] * pt[1] * info["dh"] + M[0, 2]
                    oy = M[1, 0] * pt[0] * info["dw"] + M[1, 1] * pt[1] * info["dh"] + M[1, 2]
                    nx, ny = ox / w + trk.offset[0], oy / h + trk.offset[1]
                    if eid in smooth:  # exponential smoothing (deterministic, frame-order)
                        k = trk.smoothing * 0.85
                        nx, ny = smooth[eid][0] * k + nx * (1 - k), smooth[eid][1] * k + ny * (1 - k)
                    smooth[eid] = (nx, ny)
                    tracks_out[eid].append([gi, round(nx, 5), round(ny, 5)])
            yield gi, frame
    encode(frames(), total, w, h, fps, None, None, pdir / "plate.mp4", crf=12 if mode == "final" else 20,
           preset="medium" if mode == "final" else "veryfast", audio_bitrate="192k", codec="h264")
    if lock_report is not None:
        lock_report.update(fr.lock_report)


def render_composite(tl: Timeline, out_path: Path, base_dir: Path, *, mode: str, w: int, h: int, resolve,
                     source_info: dict, use_proxies: bool, validate: bool = True, log=print,
                     ) -> dict:
    from .validate import format_checks, validate_output
    t_start = time.time()
    job_id = f"{tl.project}_v{tl.version:04d}_{mode}_{w}x{h}"
    prep = prepare_job(tl, base_dir, mode=mode, w=w, h=h, resolve=resolve, source_info=source_info,
                       use_proxies=use_proxies, job_id=job_id, log=log)
    job, audio, report, total = prep["job"], prep["audio"], prep["report"], prep["frames"]
    # 5. Remotion render (video only), then mux the engine's mix
    log(f"[composite] Remotion: {total} frames at {w}x{h}")
    silent = job / "video.mp4"
    t_r = time.time()
    crf = 14 if mode == "final" else 22
    if os.environ.get("P1M_SEGMENT_CACHE", "1") != "0":
        # P3: fixed-grid segments, content-keyed; unchanged ranges are reused byte-for-byte
        from .segcache import prune_dir, render_segments, segment_plan
        props = json.loads(prep["props"].read_text(encoding="utf-8"))
        plan = segment_plan(props, tl.output.fps, total)
        seg_dir = base_dir / "cache" / "segments" / f"{mode}_{w}x{h}"
        report["segments"] = render_segments(prep["props"], plan, seg_dir, silent, crf=crf,
                                             concurrency=max(2, (os.cpu_count() or 4) // 2), log=log)
        prune_dir(seg_dir, int(float(os.environ.get("P1M_SEGMENT_CACHE_GB", "4")) * 2**30))
    else:
        run_remotion(prep["props"], silent, crf=crf)
    report["remotion_seconds"] = round(time.time() - t_r, 1)
    final_path = out_path
    final_path.parent.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-i", str(silent), "-i", str(audio["path"]), "-map", "0:v:0", "-map", "1:a:0",
                         "-c:v", "copy", "-c:a", "aac", "-b:a", tl.export.audio_bitrate, "-movflags", "+faststart",
                         str(final_path)])
    result = {"output": str(final_path), "mode": mode, "width": w, "height": h, "frames": total,
              "renderer": "remotion", "seconds": round(time.time() - t_start, 1), "audio": audio["stats"],
              "timeline_version": tl.version, "composite": report}
    if validate:
        rep = validate_output(final_path, tl, w, h)
        result["validation"] = rep
        log("[render] validation " + ("PASSED" if rep["ok"] else "FAILED") + "\n" + format_checks(rep))
    write_json(final_path.with_suffix(".render.json"), result)
    shutil.rmtree(job / "audio_work", ignore_errors=True)
    prune_jobs(keep=6)  # the latest jobs stay intact so Remotion Studio can preview them (jobs/latest.json)
    return result


def prune_jobs(keep: int = 6, keep_plates: int = 4) -> None:
    """Delete all but the most recent compositor job folders and plate caches (engine-generated, reproducible).
    Plate caches (`plate_<key>`, P3) are counted separately; a reused plate is touched so it stays recent."""
    if not JOBS_DIR.exists():
        return
    dirs = [p for p in JOBS_DIR.iterdir() if p.is_dir() and not p.name.startswith("showcase_")]
    for group, n in (([p for p in dirs if not p.name.startswith("plate_")], keep),
                     ([p for p in dirs if p.name.startswith("plate_")], keep_plates)):
        for p in sorted(group, key=lambda p: p.stat().st_mtime, reverse=True)[n:]:
            shutil.rmtree(p, ignore_errors=True)


def _frame_ranges(frames: list[int]) -> list[list[int]]:
    out: list[list[int]] = []
    for f in sorted(frames):
        if out and f == out[-1][1] + 1:
            out[-1][1] = f
        else:
            out.append([f, f])
    return out


def run_remotion(props_path: Path, out: Path, crf: int = 16, composition: str = "P1MComposite",
                 concurrency: int | None = None) -> None:
    npx = shutil.which("npx") or shutil.which("npx.cmd")
    if not npx:
        raise P1MError("npx not found (Node.js is required for the Remotion compositor)")
    conc = concurrency or int(os.environ.get("P1M_REMOTION_CONCURRENCY") or max(2, (os.cpu_count() or 4) // 2))
    cmd = [npx, "remotion", "render", "src/index.ts", composition, str(out), f"--props={props_path}",
           "--codec=h264", f"--crf={crf}", "--muted", f"--concurrency={conc}", "--color-space=bt709",
           "--jpeg-quality=95", "--log=error"]
    p = subprocess.run(cmd, cwd=REMOTION_ROOT, capture_output=True, text=True)
    if p.returncode != 0 or not out.exists():
        raise P1MError(f"Remotion render failed ({p.returncode}):\n{(p.stderr or p.stdout)[-3000:]}")
