"""Audio-only revisions without a re-render (integration plan P3 precursor).

When a timeline version differs from an already-rendered export only in sound (audio.* - SFX, music, dialogue
gains - graphics `sfx` cues, export loudness/bitrate), the picture is identical: remix the audio with the
engine's mixer and mux it onto the existing video stream (stream copy). A 30 s Premium Reel goes from minutes of
compositing to seconds. Anything that touches the picture is refused with the differing keys listed."""
from __future__ import annotations

import time
from pathlib import Path

from ..timeline.schema import Timeline
from ..util import P1MError, ffmpeg_base, read_json, run, write_json

_EXPORT_AUDIO_KEYS = ("loudness", "peak", "audio")


def _strip_sfx(x):
    if isinstance(x, dict):
        return {k: _strip_sfx(v) for k, v in x.items() if k != "sfx"}
    if isinstance(x, list):
        return [_strip_sfx(v) for v in x]
    return x


def picture_key(tl: Timeline) -> dict:
    from .segcache import strip_editor_only
    d = strip_editor_only(tl.model_dump(mode="json"))
    for k in ("audio", "version", "meta"):
        d.pop(k, None)
    d["graphics"] = _strip_sfx(d.get("graphics"))
    d["layers"] = _strip_sfx(d.get("layers"))
    d["export"] = {k: v for k, v in (d.get("export") or {}).items()
                   if not any(a in k for a in _EXPORT_AUDIO_KEYS)}
    return d


def picture_diff(a: Timeline, b: Timeline) -> list[str]:
    ka, kb = picture_key(a), picture_key(b)
    return sorted(k for k in set(ka) | set(kb) if ka.get(k) != kb.get(k))


def remux_audio(tl: Timeline, base_tl: Timeline, base_video: Path, out_path: Path, base_dir: Path,
                log=print) -> dict:
    """Mix `tl`'s audio and put it on `base_video` (rendered from `base_tl`). Refuses picture changes."""
    from .audio import render_audio
    from .composite import expand_graphics_sfx
    from .pipeline import make_resolver
    from .validate import format_checks, validate_output
    diff = picture_diff(base_tl, tl)
    if diff:
        raise P1MError(f"v{tl.version} changes the picture vs v{base_tl.version} ({', '.join(diff)}): "
                       "needs a full render, not an audio remux")
    if not base_video.exists():
        raise P1MError(f"base export not found: {base_video}")
    t0 = time.time()
    work = out_path.parent / f".work_{out_path.stem}"
    gsfx = expand_graphics_sfx(tl)
    audio = render_audio(tl, make_resolver(base_dir), work, use_proxies=False, extra_sfx=gsfx)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-i", str(base_video), "-i", str(audio["path"]), "-map", "0:v:0", "-map", "1:a:0",
                         "-c:v", "copy", "-c:a", "aac", "-b:a", tl.export.audio_bitrate, "-movflags", "+faststart",
                         str(out_path)])
    base_rep = base_video.with_suffix(".render.json")
    prev = read_json(base_rep) if base_rep.exists() else {}
    result = {**{k: prev.get(k) for k in ("mode", "width", "height", "frames")},
              "output": str(out_path), "renderer": "audio-remux", "seconds": round(time.time() - t0, 1),
              "audio": audio["stats"], "timeline_version": tl.version, "picture_from": str(base_video),
              "picture_timeline_version": base_tl.version}
    rep = validate_output(out_path, tl, prev.get("width") or tl.output.width, prev.get("height") or tl.output.height)
    result["validation"] = rep
    log("[remux] validation " + ("PASSED" if rep["ok"] else "FAILED") + "\n" + format_checks(rep))
    write_json(out_path.with_suffix(".render.json"), result)
    import shutil
    shutil.rmtree(work, ignore_errors=True)
    return result
