"""Render orchestration: preflight -> audio mix -> captions (ASS + SRT/VTT sidecars) -> frames + encode -> QA."""
from __future__ import annotations

import time
from pathlib import Path

from ..captions.ass import build_ass
from ..captions.build import to_srt, to_vtt
from ..media.probe import probe
from ..timeline.schema import SourceRef, Timeline
from ..util import P1MError, write_json
from .audio import render_audio
from .validate import format_checks, preflight, validate_output
from .video import FrameRenderer, encode

DRAFT_LONG_SIDE = 960


def make_resolver(base_dir: Path):
    def resolve(src: SourceRef, use_proxies: bool) -> Path:
        p = src.proxy if (use_proxies and src.proxy) else src.path
        pp = Path(p)
        return pp if pp.is_absolute() else (base_dir / pp)
    return resolve


def absolutize_assets(tl: Timeline, base_dir: Path) -> Timeline:
    """Relative music / SFX / LUT paths -> absolute. A project pulled from the vault (or a bundle) stores its own
    files project-relative ("audio/x.wav", "luts/look.cube") and engine files as "library/..."; resolve them
    against the project folder first, then the engine root, so the render never depends on the working directory."""
    from ..project import ENGINE_ROOT

    def fix(p):
        if not p or Path(p).is_absolute():
            return p
        for root in (base_dir, ENGINE_ROOT):
            if (Path(root) / p).exists():
                return str(Path(root) / p)
        return p

    d = tl.model_dump()
    for m in d["audio"]["music"]:
        m["path"] = fix(m["path"])
    for e in d["audio"]["sfx"]:
        e["path"] = fix(e["path"])
    d["color"]["lut"] = fix(d["color"]["lut"])
    for s in d["sources"].values():
        s["input_lut"] = fix(s.get("input_lut"))

    def walk(es):
        for e in es:
            for cue in e.get("sfx") or []:
                cue["path"] = fix(cue.get("path"))
            walk(e.get("children") or [])
    walk(d["graphics"])
    return Timeline.model_validate(d)


def draft_size(w: int, h: int, long_side: int = DRAFT_LONG_SIDE) -> tuple[int, int]:
    s = min(1.0, long_side / max(w, h))
    return max(2, int(round(w * s / 2)) * 2), max(2, int(round(h * s / 2)) * 2)


def render(tl: Timeline, out_path: Path, base_dir: Path, *, mode: str = "draft", workdir: Path | None = None,
           source_info: dict[str, dict] | None = None, validate: bool = True, log=print) -> dict:
    """mode: 'draft' (proxies, <=960px, fast encode) | 'final' (originals, full res, high quality)."""
    t_start = time.time()
    tl = absolutize_assets(tl, base_dir)
    from .segcache import hdr_engine
    if hdr_engine(tl.model_dump(mode="json")) == "zscale":
        log("WARNING: HDR (HLG/PQ) footage but no Vulkan device for libplacebo: falling back to zscale, which renders "
            "flatter, greyer skin than the PC. Install a Vulkan driver (cloud/CPU: `apt-get install -y "
            "mesa-vulkan-drivers`) and render again.")
    resolve = make_resolver(base_dir)
    use_proxies = mode == "draft" or tl.export.use_proxies
    workdir = workdir or out_path.parent / f".work_{out_path.stem}"
    pre = preflight(tl, resolve, use_proxies)
    bad = [c for c in pre if not c["ok"] and c["severity"] == "error"]
    if bad:
        raise P1MError("Preflight failed:\n" + "\n".join(f"  - {c['name']}: {c['detail']}" for c in bad))

    if source_info is None:
        source_info = {sid: probe(resolve(s, False)) if resolve(s, False).exists() else probe(resolve(s, True))
                       for sid, s in tl.sources.items()}
    if mode == "draft":
        w, h = draft_size(tl.output.width, tl.output.height)
        crf, preset, codec = 26, "veryfast", "h264"
    else:
        w, h = tl.output.width, tl.output.height
        crf, preset, codec = tl.export.crf, tl.export.preset, tl.export.codec
    log(f"[render] {mode} {w}x{h}@{tl.output.fps} duration {tl.duration:.2f}s, {len(tl.clips)} clips")
    from .composite import render_composite, uses_remotion
    if uses_remotion(tl):  # Phase 2: graphics / depth layers -> Remotion compositor (captions drawn there too)
        if codec == "prores":
            raise P1MError("ProRes export is not supported by the Remotion compositor yet (use h264)")
        return render_composite(tl, out_path, base_dir, mode=mode, w=w, h=h, resolve=resolve,
                                source_info=source_info, use_proxies=use_proxies, validate=validate, log=log)

    log("[render] mixing audio")
    audio = render_audio(tl, resolve, workdir, use_proxies)

    ass_path = None
    if tl.captions.enabled and tl.captions.items:
        ass_path = out_path.with_suffix(".ass")
        ass_path.write_text(build_ass(tl), encoding="utf-8")
        out_path.with_suffix(".srt").write_text(to_srt(tl.captions.items), encoding="utf-8")
        out_path.with_suffix(".vtt").write_text(to_vtt(tl.captions.items), encoding="utf-8")

    log("[render] rendering frames")
    total_frames = round(tl.duration * tl.output.fps)
    from ..analysis.facelock import ensure_for_timeline
    locks = ensure_for_timeline(tl, base_dir, resolve, log)
    fr = FrameRenderer(tl, resolve, source_info, w, h, use_proxies, quality="final" if mode == "final" else "draft",
                       locks=locks)
    final_path = out_path.with_suffix(".mov") if codec == "prores" else out_path
    encode(fr.clip_frames(), total_frames, w, h, tl.output.fps, audio["path"], ass_path, final_path,
           crf, preset, tl.export.audio_bitrate, codec)
    result = {"output": str(final_path), "mode": mode, "width": w, "height": h, "frames": total_frames,
              "seconds": round(time.time() - t_start, 1), "audio": audio["stats"], "timeline_version": tl.version}
    if validate:
        rep = validate_output(final_path, tl, w, h)
        result["validation"] = rep
        log("[render] validation " + ("PASSED" if rep["ok"] else "FAILED") + "\n" + format_checks(rep))
    write_json(final_path.with_suffix(".render.json"), result)
    return result
