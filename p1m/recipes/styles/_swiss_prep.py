"""Swiss Split layout preparation (ported from the owner-approved EyeFly v2 build: footage_src/eyefly/make_plate.py,
make_plate_split.py --card-only, projects/eyefly-swiss/make_assets.py, make_base.py, make_base_v2.py, make_masks.py).

The card + head breakout needs pixels a timeline op can't make, so a job runs `prepare()` once per project before
`make_plan`, and `finalize()` after the plan is applied:

    from p1m.recipes import make_plan
    from p1m.recipes.styles.swiss_split import prepare, finalize
    info = prepare("my-project", beats)          # beats: the same beat sheet the plan will use (or None = auto)
    plan = make_plan("my-project", {"style": "swiss_split"}, beats, version=info["base_version"])
    ... apply_batch(base, transcripts, plan) -> TimelineStore.save(...)
    finalize("my-project")                       # masks pinned + true peak -1.5 dBTP (new version)

prepare(project, beats=None, version=None):
1. layout: the beat sheet's scenes (beats.extra.scenes) or the auto layout, on the pacing-cut base `version`
   (one talking-head source, constant speed) -> <project>/swiss_split/schedule.json;
2. assets: <project>/assets/field_<black|grey|cobalt|orange>.png (1080x1920 colour field with a rounded,
   antialiased card-shaped hole) + dots_<white|ink>.png (dotted circles for the stage);
3. card plate: EVERY source frame in the card layout (speaker scaled into the card, x 0.067-0.934 / y 0.735-0.918,
   plus the source rows above the card up to the head top, so the SAM 2 subject layer can let the head break out);
   full plate: the 9:16 full-screen picture (16:9 sources: face-tracked crop with the backdrop extended upward for
   headroom; 9:16 / other sources: the source itself, cover-reframed by the engine). Both keep the original audio
   and timing and are written to <project>/swiss_split/; the original is only read;
4. ingest + subject tracking of the plates (proxies, analysis/<plate>.report.json: SAM 2 prompts);
5. two-source base: the pacing cut, split at every layout change, card scenes from the card plate and full-screen
   lines from the full plate (SAM 2 never tracks across a layout cut: the owner rejected clipped heads at scene
   edges as "a sloppy edit"); auto camera/SFX removed, burn-in captions hidden -> a new timeline version.
Everything is written inside the project folder (Z:), nothing in footage_src or the originals.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np

from ...project import Project
from ...util import P1MError, ffmpeg_base, write_json
from .swiss_split import CARD, FIELDS, auto_layout, _from_beats

OUT_W, OUT_H = 1080, 1920
BREAKOUT_H = 58 / 1920            # head top this far above the card top (EyeFly: 58 px)
REF_SCALE_1080 = 0.64             # EyeFly: 1080p 16:9 source -> card scale 0.64 (head ~0.09 H)
FULL_CROP = 760 / 1080            # EyeFly full plate: 760 px crop of a 1080-row 16:9 source
# the owner-approved card breakout matte (2026-11-30) predates crisp masks; keep its soft look
MASK_REFINE = {"mode": "soft", "temporal": 0.5, "choke": 0.4, "feather": 0.6, "edge": 1.4}
TRUE_PEAK_DB = -1.5


# ------------------------------------------------------------------ static artwork (make_assets.py)
def hole_alpha(width: int = OUT_W, height: int = OUT_H, card: dict = CARD, k: int = 4) -> np.ndarray:
    import cv2
    x0, x1 = round(card["x0"] * width), round(card["x1"] * width)
    y0, y1 = round(card["y0"] * height), round(card["y1"] * height)
    r = round(card["radius_w"] * width)
    big = np.full((height * k, width * k), 255, np.uint8)
    cv2.rectangle(big, ((x0 + r) * k, y0 * k), ((x1 - r) * k, y1 * k), 0, -1)
    cv2.rectangle(big, (x0 * k, (y0 + r) * k), (x1 * k, (y1 - r) * k), 0, -1)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(big, (cx * k, cy * k), r * k, 0, -1, lineType=cv2.LINE_AA)
    return cv2.resize(big, (width, height), interpolation=cv2.INTER_AREA)


def dots_png(color_bgr, n: int = 160, size: int = 1024, dot: float = 4.2) -> np.ndarray:
    import cv2
    k = 4
    im = np.zeros((size * k, size * k, 4), np.uint8)
    R = (size / 2 - 8) * k
    for i in range(n):
        a = 2 * np.pi * i / n
        cx, cy = size * k / 2 + R * np.cos(a), size * k / 2 + R * np.sin(a)
        cv2.circle(im, (int(cx), int(cy)), int(dot * k), (*color_bgr, 255), -1, lineType=cv2.LINE_AA)
    return cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA)


def _bgr(hx: str) -> tuple[int, int, int]:
    return int(hx[5:7], 16), int(hx[3:5], 16), int(hx[1:3], 16)


def make_assets(out_dir: Path, width: int = OUT_W, height: int = OUT_H, card: dict = CARD,
                fields: dict = FIELDS) -> list[Path]:
    """field_<name>.png (colour field with the card-shaped hole) + dots_white/ink.png -> out_dir."""
    import cv2
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    alpha = hole_alpha(width, height, card)
    out = []
    for name, hx in fields.items():
        img = np.dstack([np.full((height, width), c, np.uint8) for c in _bgr(hx)] + [alpha])
        p = out_dir / f"field_{name}.png"
        cv2.imwrite(str(p), img)
        out.append(p)
    for name, col in (("white", (255, 255, 255)), ("ink", (0x19, 0x16, 0x12))):
        p = out_dir / f"dots_{name}.png"
        cv2.imwrite(str(p), dots_png(col))
        out.append(p)
    return out


# ------------------------------------------------------------------ tracks
def face_x_track(track: dict | None, fps: float, n: int, src_w: int, lo: float, hi: float) -> np.ndarray:
    """Per-frame face centre x (source px) from the subject track, heavily smoothed (~1.6 s gaussian) so the crop
    glides; clamped to [lo, hi]. No track -> frame centre."""
    import cv2
    smp = [s for s in (track or {}).get("samples", []) if s.get("face")]
    if not smp:
        return np.full(n, np.clip(src_w / 2, lo, hi))
    t = np.array([s["t"] for s in smp])
    x = np.array([s["face"]["x"] for s in smp]) * src_w
    xi = np.interp(np.arange(n) / fps, t, x)
    k = int(fps * 1.6) | 1
    g = cv2.getGaussianKernel(k, k / 5).ravel()
    xs = np.convolve(np.pad(xi, (k // 2, k // 2), mode="edge"), g, mode="valid")
    return np.clip(xs, lo, hi)


def head_top_px(track: dict | None, src_h: int, default: float = 0.042) -> float:
    """Head top (source rows): median top of the tracked person box (EyeFly: 0.042 H = 45 px)."""
    tops = [s["person"][1] for s in (track or {}).get("samples", []) if s.get("person")]
    return float(np.median(tops) if tops else default) * src_h


def _ffmpeg_writer(out: Path, src: Path, fps_frac: str, dur: float | None = None):
    cmd = ffmpeg_base() + ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OUT_W}x{OUT_H}", "-r", fps_frac, "-i", "-",
                           "-i", str(src), "-map", "0:v", "-map", "1:a?"]
    if dur:
        cmd += ["-t", f"{dur:.3f}"]
    cmd += ["-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
            "-color_trc", "bt709", "-colorspace", "bt709", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart",
            "-shortest", str(out)]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE)


# ------------------------------------------------------------------ card plate (make_plate_split.py --card-only)
def card_geometry(src_w: int, src_h: int, head_top_src: float, scale: float | None = None, card: dict = CARD) -> dict:
    cx0, cx1 = round(card["x0"] * OUT_W), round(card["x1"] * OUT_W)
    cy0, cy1 = round(card["y0"] * OUT_H), round(card["y1"] * OUT_H)
    s = scale or max((cx1 - cx0) / src_w, REF_SCALE_1080 * 1080 / src_h)
    card_src_top = head_top_src + BREAKOUT_H * OUT_H / s        # source row at the card's top edge
    return {"cx0": cx0, "cx1": cx1, "cy0": cy0, "cy1": cy1, "rad": round(card["radius_w"] * OUT_W), "scale": s,
            "src_w": (cx1 - cx0) / s, "src_bottom": card_src_top + (cy1 - cy0) / s,
            "top": int(round(cy0 - card_src_top * s))}


def card_mask(g: dict) -> np.ndarray:
    """Rounded card (antialiased) + the plain rectangle above it up to the head top (covered by the field PNG in
    the engine except where the subject matte puts the head back)."""
    import cv2
    cx0, cx1, cy0, cy1, rad = g["cx0"], g["cx1"], g["cy0"], g["cy1"], g["rad"]
    m = np.zeros((OUT_H, OUT_W), np.uint8)
    k = 4
    big = np.zeros(((cy1 - cy0) * k, (cx1 - cx0) * k), np.uint8)
    cv2.rectangle(big, (rad * k, 0), ((cx1 - cx0 - rad) * k, (cy1 - cy0) * k - 1), 255, -1)
    cv2.rectangle(big, (0, rad * k), ((cx1 - cx0) * k - 1, (cy1 - cy0 - rad) * k), 255, -1)
    for cx, cy in ((rad, rad), (cx1 - cx0 - rad, rad), (rad, cy1 - cy0 - rad), (cx1 - cx0 - rad, cy1 - cy0 - rad)):
        cv2.circle(big, (cx * k, cy * k), rad * k, 255, -1, lineType=cv2.LINE_AA)
    m[cy0:cy1, cx0:cx1] = cv2.resize(big, (cx1 - cx0, cy1 - cy0), interpolation=cv2.INTER_AREA)
    m[max(0, g["top"]):cy0 + rad, cx0:cx1] = 255
    return m.astype(np.float32)[..., None] / 255.0


def render_card_plate(src: Path, out: Path, schedule: dict, track: dict | None, *, scale: float | None = None,
                      log=print) -> dict:
    """Every frame in the card layout; the canvas takes the scene's field colour (only the card's antialiased
    corners show it - the field PNG covers the rest)."""
    import cv2
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    sw, sh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    g = card_geometry(sw, sh, head_top_px(track, sh), scale)
    crop_w = int(round(g["src_w"]))
    xs = face_x_track(track, fps, n, sw, crop_w / 2, sw - crop_w / 2)
    mask = card_mask(g)
    top = max(0, g["top"])
    cx0, cx1, cy1 = g["cx0"], g["cx1"], g["cy1"]
    region_h = cy1 - top
    bottom = int(round(g["src_bottom"]))
    mm = mask[top:cy1, cx0:cx1]
    ff = _ffmpeg_writer(out, src, schedule.get("fps_fraction") or "30000/1001")
    last = "#121619"
    try:
        for i in range(n):
            ok, f = cap.read()
            if not ok:
                break
            t = _tl_of_src(schedule, i / fps)
            sc = _scene_at(schedule, t) if t is not None else None
            if sc and sc.get("color"):
                last = sc["color"]
            canvas = np.empty((OUT_H, OUT_W, 3), np.float32)
            canvas[:] = _bgr(last)
            x0 = int(round(np.clip(xs[i] - crop_w / 2, 0, sw - crop_w)))
            crop = f[0:min(bottom, sh), x0:x0 + crop_w]
            if bottom > sh:                                   # short source: repeat the last rows
                crop = cv2.copyMakeBorder(crop, 0, bottom - sh, 0, 0, cv2.BORDER_REPLICATE)
            img = cv2.resize(crop, (cx1 - cx0, region_h), interpolation=cv2.INTER_AREA).astype(np.float32)
            reg = canvas[top:cy1, cx0:cx1]
            canvas[top:cy1, cx0:cx1] = reg * (1 - mm) + img * mm
            ff.stdin.write(np.clip(canvas, 0, 255).astype(np.uint8).tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
        cap.release()
    log(f"  card plate -> {out} (scale {g['scale']:.3f}, region top {top})")
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in g.items()}


def _tl_of_src(schedule: dict, s: float) -> float | None:
    for a, b, t0 in schedule["clips"]:
        if a - 1e-6 <= s < b:
            return t0 + (s - a)
    return None


def _scene_at(schedule: dict, t: float) -> dict:
    for sc in schedule["scenes"]:
        if sc["start"] - 1e-6 <= t < sc["end"]:
            return sc
    return schedule["scenes"][-1]


# ------------------------------------------------------------------ full plate (make_plate.py, 16:9 sources)
def render_full_plate(src: Path, out: Path, track: dict | None, *, fps_frac: str | None = None, seed: int = 7,
                      log=print) -> Path:
    """9:16 from a 16:9 talking head: face-tracked crop (760/1080 of the height wide) with the backdrop continued
    upward per column (median of 23 frames, smoothed, light grain, per-frame brightness match) for headroom."""
    import cv2
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    sw, sh = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cw = int(round(FULL_CROP * sh))
    s = OUT_W / cw
    ext_rows = int(round(OUT_H / s - sh))
    band = max(12, int(round(sh * 90 / 1080)))
    frames = []
    for t in np.linspace(0, n / fps - 0.5, 23):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, f = cap.read()
        if ok:
            frames.append(f[:band].astype(np.float32))
    med = np.median(np.stack(frames), 0)
    r = band / 90
    v0 = med[:max(1, int(6 * r))].mean(0)
    v1 = med[int(50 * r):int(70 * r)].mean(0)
    slope = cv2.GaussianBlur(np.clip((v1 - v0) / (54.0 * r), 0.0, 0.25), (0, 0), 30)
    k = np.arange(ext_rows, 0, -1, dtype=np.float32)[:, None, None]
    decay = 120.0 * r
    ext = v0[None] - slope[None] * decay * (1 - np.exp(-k / decay))
    ext = cv2.GaussianBlur(np.maximum(ext, v0[None] * 0.42), (0, 0), sigmaX=24, sigmaY=6)
    xs = face_x_track(track, fps, n, sw, cw / 2, sw - cw / 2)
    rng = np.random.default_rng(seed)
    grain = [rng.normal(0, 0.9, (ext_rows, sw, 1)).astype(np.float32) for _ in range(6)]
    blend = np.linspace(0, 1, 18, dtype=np.float32)[:, None, None]
    top_n = max(1, int(6 * r))
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    ff = _ffmpeg_writer(out, src, fps_frac or f"{fps:.6f}", n / fps if fps else None)
    try:
        for i in range(n):
            ok, f = cap.read()
            if not ok:
                break
            f = f.astype(np.float32)
            off = cv2.GaussianBlur(f[:top_n].mean(0, keepdims=True) - v0[None], (0, 0), 40)
            e = ext + off + grain[i % 6]
            e[-18:] = e[-18:] * (1 - blend) + f[:1] * blend
            canvas = np.vstack([e, f])
            x0 = int(round(xs[i] - cw / 2))
            o = cv2.resize(canvas[:, x0:x0 + cw], (OUT_W, OUT_H), interpolation=cv2.INTER_LANCZOS4)
            ff.stdin.write(np.clip(o, 0, 255).astype(np.uint8).tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
        cap.release()
    log(f"  full plate -> {out} (crop {cw}px, extension {ext_rows} rows)")
    return out


# ------------------------------------------------------------------ base + finish
def layout_for(proj: Project, beats: dict | None, version: int | None):
    """(ctx, scenes) for the pacing-cut base: beat-sheet scenes or the auto layout."""
    from ..beats import load_beats
    from ..context import load_ctx
    ctx = load_ctx(proj, version)
    b = load_beats(ctx, beats)
    scenes = _from_beats(ctx, b.extra["scenes"]) if b.extra.get("scenes") else auto_layout(ctx)
    return ctx, scenes


def build_base(proj: Project, tl, schedule: dict, card_sid: str, full_sid: str, card_info: dict,
               full_info: dict | None):
    """make_base.py + make_base_v2.py: clean the pacing cut, register the plates, split the clips at every layout
    change (card scenes -> card plate, full-screen lines -> full plate), timing unchanged."""
    from ...timeline import ops
    from ...timeline.schema import Reframe
    from ...timeline.store import TimelineStore
    tl = ops.set_output(tl, width=OUT_W, height=OUT_H)
    tl = ops.remove_camera_moves(tl, 0.0, tl.duration + 1)
    for s in list(tl.audio.sfx):
        tl, _ = ops.remove_sfx_near(tl, s.at)
    tl = ops.hide_captions(tl, 0.0, tl.duration + 1)
    base_src = tl.sources[schedule["source"]]
    for sid, info in ((card_sid, card_info), (full_sid, full_info)):
        if info is not None:
            tl.sources[sid] = base_src.model_copy(update={"path": info["linked"], "proxy": info.get("proxy"),
                                                          "duration": info["duration"]})
    runs = []
    for sc in schedule["scenes"]:
        if runs and runs[-1][2] == sc["mode"]:
            runs[-1][1] = sc["end"]
        else:
            runs.append([sc["start"], sc["end"], sc["mode"]])
    orig = list(zip(tl.clips, schedule["clips"]))
    clips, k = [], 0
    for a, b, mode in runs:
        for c, (src_in, src_out, t0) in orig:
            t1 = t0 + (src_out - src_in)
            lo, hi = max(a, t0), min(b, t1)
            if hi - lo < 1e-3:
                continue
            k += 1
            sid = card_sid if mode == "split" else full_sid
            upd = {"id": f"c{k:03d}", "source": sid, "src_in": round(src_in + lo - t0, 4),
                   "src_out": round(src_in + hi - t0, 4), "label": f"{mode} {lo:.2f}-{hi:.2f}", "transition": None}
            if sid != schedule["source"]:
                upd["reframe"] = Reframe()                      # plates are already 1080x1920
            clips.append(c.model_copy(update=upd))
    tl.clips = clips
    if abs(sum(c.src_out - c.src_in for c in clips) - schedule["end"]) > 0.01:
        raise P1MError("Swiss Split base: the layout split changed the duration")
    return TimelineStore(proj).save(tl, "Swiss Split base: card scenes from the card plate, full-screen lines from the "
                                        "full plate (two sources, head breaks out on every card frame)")


def prepare(project, beats: dict | None = None, version: int | None = None, *, scale: float | None = None,
            track: bool = True, log=print) -> dict:
    proj = project if isinstance(project, Project) else Project.open(project)
    ctx, scenes = layout_for(proj, beats, version)
    tl = ctx.tl
    srcs = {c.source for c in tl.clips}
    if len(srcs) != 1:
        raise P1MError(f"Swiss Split preparation needs a pacing cut of ONE talking-head source (got {sorted(srcs)})")
    if any(c.speed != 1.0 or c.speed_ramp for c in tl.clips):
        raise P1MError("Swiss Split preparation needs constant-speed clips (no speed changes / ramps)")
    sid = srcs.pop()
    meta = proj.meta["sources"][sid]
    vinfo = (meta.get("probe") or {}).get("video") or {}
    sw, sh = int(vinfo.get("width") or 1920), int(vinfo.get("height") or 1080)
    warnings = []
    if tl.sources[sid].input_lut or tl.sources[sid].input_transform:
        warnings.append("source has an input LUT / HDR transform: the plates carry the same setting, but they are "
                        "8-bit renders of the undecoded picture - check the colour of the first draft")
    work = proj.root / "swiss_split"
    work.mkdir(parents=True, exist_ok=True)
    sched = {"end": ctx.end, "source": sid, "fps_fraction": vinfo.get("fps_fraction"),
             "clips": [[c.src_in, c.src_out, round(s, 4)] for c, s in zip(tl.clips, tl.clip_starts())],
             "card": CARD, "fields": FIELDS,
             "scenes": [{"start": sc.start, "end": sc.end, "mode": sc.mode, "field": sc.field,
                         "color": FIELDS.get(sc.field) if sc.field else None} for sc in scenes]}
    write_json(work / "schedule.json", sched)
    make_assets(proj.root / "assets")
    rep = proj.dir("analysis") / f"{sid}.report.json"
    trk = (json.loads(rep.read_text(encoding="utf-8")) or {}).get("track") if rep.exists() else None
    if not trk:
        warnings.append(f"no subject track for {sid} (run `p1m analyze`): the card is centred, head top assumed "
                        "at 0.042 H")
    original = Path(meta["original"])
    card_path = work / f"{sid}_cardplate.mp4"
    geo = render_card_plate(original, card_path, sched, trk, scale=scale, log=log)
    from ...media.ingest import ingest
    new = [card_path]
    full_path = None
    if sw / sh >= 1.5:                                  # 16:9 -> full plate with extended headroom
        full_path = render_full_plate(original, work / f"{sid}_fullplate.mp4", trk,
                                      fps_frac=vinfo.get("fps_fraction"), log=log)
        new.append(full_path)
    entries = {Path(e["original"]).name: e for e in ingest(proj, new)}
    card_sid = entries[card_path.name]["id"]
    full_sid = entries[full_path.name]["id"] if full_path else sid
    if track:
        from ...cli import analyze
        analyze.callback(str(proj.root), tuple(entries[p.name]["id"] for p in new), False, 16, True)
    base = build_base(proj, tl, sched, card_sid, full_sid, entries[card_path.name],
                      entries[full_path.name] if full_path else None)
    sched.update({"card_source": card_sid, "full_source": full_sid, "base_version": base.version,
                  "pacing_version": tl.version, "geometry": geo})
    write_json(work / "schedule.json", sched)
    log(f"  Swiss Split base saved as v{base.version} ({len(base.clips)} clips)")
    return {"base_version": base.version, "card_source": card_sid, "full_source": full_sid,
            "schedule": str(work / "schedule.json"), "warnings": warnings}


def finalize(project, version: int | None = None) -> int:
    """make_masks.py: pin the automatic subject masks with a slightly choked, tighter edge (no dark fringe on the
    light fields; cached SAM 2 masks are reused) and lower the true-peak target to -1.5 dBTP (the louder key
    clicks + voice touched -0.4 dBTP in AAC). Saves and returns the new version."""
    from ...render.composite import depth_intervals, mask_plan
    from ...timeline.store import TimelineStore
    proj = project if isinstance(project, Project) else Project.open(project)
    st = TimelineStore(proj)
    tl = st.load(version)
    specs = mask_plan(tl, depth_intervals(tl))
    for m in specs:
        for k, v in MASK_REFINE.items():
            setattr(m.refine, k, v)
    tl.masks = specs
    tl.export.true_peak_db = TRUE_PEAK_DB
    return st.save(tl, "Swiss Split finish: masks pinned (soft, choke 0.4, feather 0.6, edge 1.4); true peak -1.5 dBTP").version
