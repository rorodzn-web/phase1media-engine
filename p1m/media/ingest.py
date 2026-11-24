"""Ingest original footage into a project: register (read-only link), probe, detect colour profile, build proxy."""
from __future__ import annotations

import os
import re
import shutil
from pathlib import Path

from ..project import Project
from ..util import P1MError, ffmpeg_base, fingerprint, run, write_json
from .probe import detect_color_profile, probe

MEDIA_EXT = {".mp4", ".mov", ".mxf", ".mts", ".m4v", ".mkv", ".avi", ".wav", ".mp3", ".m4a", ".aac", ".flac"}


def _source_id(path: Path, existing: dict) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", path.stem.lower()).strip("_") or "src"
    sid, i = base, 2
    while sid in existing and existing[sid]["original"] != str(path.resolve()):
        sid, i = f"{base}_{i}", i + 1
    return sid


def link_original(src: Path, dest_dir: Path, copy: bool = False) -> Path:
    """Place original media in footage/ without ever modifying it (symlink by default)."""
    dest = dest_dir / src.name
    if dest.exists() or dest.is_symlink():
        return dest
    if copy:
        shutil.copy2(src, dest)
    else:
        try:
            os.symlink(src.resolve(), dest)
        except OSError:  # e.g. Windows without dev mode -> fall back to recording the absolute path only
            return src.resolve()
    return dest


def make_proxy(src: Path, dst: Path, height: int = 720, fps: float | None = None) -> Path:
    """Lightweight H.264 8-bit proxy. Same duration, frame rate and timing as the original so that
    timeline times are interchangeable between proxy and original. GOP = 1 s for fast scrubbing."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    gop = max(1, round(fps or 30))
    cmd = ffmpeg_base() + ["-i", str(src), "-map", "0:v:0", "-map", "0:a:0?",
                           "-vf", f"scale=-2:{height}:flags=bicubic,format=yuv420p",
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-g", str(gop),
                           "-fps_mode", "passthrough", "-c:a", "aac", "-b:a", "128k",
                           "-movflags", "+faststart", str(dst)]
    run(cmd)
    return dst


def ingest(project: Project, files: list[str | Path], copy: bool = False, proxy_height: int = 720,
           make_proxies: bool = True, kind: str = "footage") -> list[dict]:
    meta = project.meta  # NB: project.meta re-reads project.json; keep ONE copy and save it once at the end
    registry_key = "sources" if kind == "footage" else "references"
    registry = meta.setdefault(registry_key, {})
    results = []
    expanded: list[Path] = []
    for f in files:  # folders -> their media files (flat; a recursive ingest() would save a stale registry)
        src = Path(f).expanduser()
        if src.is_dir():
            expanded += sorted(p for p in src.iterdir() if p.is_file() and p.suffix.lower() in MEDIA_EXT)
        else:
            expanded.append(src)
    for src in expanded:
        if not src.exists():
            raise P1MError(f"File not found: {src}")
        sid = _source_id(src, registry)
        fp = fingerprint(src)
        if sid in registry and registry[sid].get("fingerprint") == fp and (
                not make_proxies or not registry[sid].get("has_video") or registry[sid].get("proxy")):
            results.append(registry[sid])
            continue
        info = probe(src)
        color = detect_color_profile(src, info) if info["video"] else None
        linked = link_original(src, project.dir("footage" if kind == "footage" else "references"), copy)
        entry = {
            "id": sid, "original": str(src.resolve()), "linked": str(linked), "fingerprint": fp,
            "has_video": info["video"] is not None, "has_audio": bool(info["audio"]),
            "duration": info["duration"], "probe": info, "color": color, "proxy": None,
        }
        if make_proxies and info["video"]:
            proxy = project.dir("proxies") / f"{sid}_{proxy_height}p.mp4"
            if not proxy.exists():
                make_proxy(src, proxy, proxy_height, info["video"]["fps"])
            entry["proxy"] = str(proxy.relative_to(project.root))
        write_json(project.dir("analysis") / f"{sid}.probe.json", {"probe": info, "color": color})
        registry[sid] = entry
        results.append(entry)
    project.save_meta(meta)
    return results
