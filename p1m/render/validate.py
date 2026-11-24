"""Automatic QA of rendered outputs and of timelines before rendering."""
from __future__ import annotations

import re
from pathlib import Path

from ..analysis.audio import loudness
from ..media.probe import probe
from ..timeline.schema import Timeline
from ..util import require_tool, run


def _check(name: str, ok: bool, detail: str, severity: str = "error") -> dict:
    return {"name": name, "ok": bool(ok), "severity": severity, "detail": detail}


def preflight(tl: Timeline, resolve, use_proxies: bool) -> list[dict]:
    """Missing assets and timeline sanity before spending time on a render."""
    from ..captions.fonts import resolve as font_resolve
    checks = []
    missing = []
    for sid, s in tl.sources.items():
        p = resolve(s, use_proxies)
        if not Path(p).exists():
            missing.append(f"source {sid}: {p}")
        if s.input_lut and not Path(s.input_lut).exists():
            missing.append(f"input LUT for {sid}: {s.input_lut}")
    for m in tl.audio.music:
        if not Path(m.path).exists():
            missing.append(f"music {m.id}: {m.path}")
    for e in tl.audio.sfx:
        if not Path(e.path).exists():
            missing.append(f"sfx {e.id}: {e.path}")
    if tl.color.lut and not Path(tl.color.lut).exists():
        missing.append(f"look LUT: {tl.color.lut}")
    checks.append(_check("assets_present", not missing, "; ".join(missing) or "all assets found"))
    st = tl.captions.style
    if tl.captions.enabled and tl.captions.items:
        f = font_resolve(st.font_family, st.font_weight)
        checks.append(_check("caption_font", f is not None,
                             f"{st.font_family} {st.font_weight} -> {f['path'] if f else 'NOT FOUND in library/fonts'}",
                             "error"))
    checks += caption_checks(tl)
    for e in tl.audio.sfx:
        if e.at > tl.duration:
            checks.append(_check("sfx_in_range", False, f"{e.id} at {e.at:.2f}s is after the end", "warn"))
    return checks


def caption_checks(tl: Timeline) -> list[dict]:
    items = sorted(tl.captions.items, key=lambda i: i.start)
    problems = []
    for a, b in zip(items, items[1:]):
        if b.start < a.end - 1e-3:
            problems.append(f"{a.id}/{b.id} overlap")
    for it in items:
        for w in it.words:
            if w.start < it.start - 0.05 or w.start > it.end + 0.05:
                problems.append(f"{it.id}: word '{w.text}' at {w.start:.2f}s outside item")
        if it.end > tl.duration + 0.05:
            problems.append(f"{it.id} ends after timeline")
    return [_check("caption_timing", not problems, "; ".join(problems[:8]) or f"{len(items)} items ok")]


def validate_output(path: str | Path, tl: Timeline, width: int, height: int,
                    check_loudness: bool = True) -> dict:
    path = Path(path)
    checks = []
    if not path.exists() or path.stat().st_size == 0:
        return {"ok": False, "checks": [_check("file_exists", False, str(path))]}
    info = probe(path)
    fps = tl.output.fps
    frame = 1.0 / fps
    v = info["video"]
    checks.append(_check("video_stream", v is not None, v["codec"] if v else "missing"))
    checks.append(_check("audio_stream", bool(info["audio"]), info["audio"][0]["codec"] if info["audio"] else "missing"))
    if v:
        checks.append(_check("resolution", (v["width"], v["height"]) == (width, height),
                             f"{v['width']}x{v['height']} (expected {width}x{height})"))
        checks.append(_check("frame_rate", abs(v["fps"] - fps) < 0.01, f"{v['fps']} (expected {fps})"))
        checks.append(_check("pixel_format", v["pix_fmt"] in ("yuv420p", "yuv422p10le"), v["pix_fmt"], "warn"))
    expected = round(tl.duration * fps) / fps
    # per-stream durations
    streams = run([require_tool("ffprobe"), "-v", "error", "-show_entries", "stream=codec_type,duration",
                   "-of", "csv=p=0", str(path)]).stdout.decode().split()
    durs = {}
    for line in streams:
        kind, _, d = line.partition(",")
        try:
            durs[kind] = float(d)
        except ValueError:
            pass
    vd, ad = durs.get("video", info["duration"]), durs.get("audio")
    checks.append(_check("duration", abs(vd - expected) <= 1.5 * frame,
                         f"video {vd:.3f}s, expected {expected:.3f}s"))
    if ad is not None:
        checks.append(_check("av_sync_duration", abs(vd - ad) <= max(2 * frame, 0.05),
                             f"video {vd:.3f}s vs audio {ad:.3f}s (diff {abs(vd - ad) * 1000:.0f} ms)"))
    dec = run([require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-v", "error", "-i", str(path), "-f", "null", "-"],
              check=False)
    errs = dec.stderr.decode(errors="replace").strip()
    checks.append(_check("decode_clean", dec.returncode == 0 and not errs, errs[:300] or "no decode errors"))
    bd = run([require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-i", str(path), "-an", "-vf",
              "blackdetect=d=0.2:pix_th=0.08", "-f", "null", "-"], check=False).stderr.decode(errors="replace")
    blacks = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", bd)]
    checks.append(_check("no_blank_frames", not blacks,
                         ", ".join(f"{a:.2f}-{b:.2f}s" for a, b in blacks) or "none", "warn"))
    if check_loudness and info["audio"]:
        L = loudness(path)
        exp = tl.export
        lufs, tp = L["integrated_lufs"], L["true_peak_dbtp"]
        checks.append(_check("loudness", lufs is not None and abs(lufs - exp.loudness_lufs) <= 1.5,
                             f"{lufs} LUFS (target {exp.loudness_lufs})", "warn"))
        checks.append(_check("no_clipping", tp is not None and tp <= exp.true_peak_db + 0.5,
                             f"true peak {tp} dBTP (ceiling {exp.true_peak_db})"))
    checks += caption_checks(tl)
    ok = all(c["ok"] for c in checks if c["severity"] == "error")
    return {"ok": ok, "file": str(path), "checks": checks}


def format_checks(rep: dict) -> str:
    lines = []
    for c in rep["checks"]:
        mark = "PASS" if c["ok"] else ("FAIL" if c["severity"] == "error" else "WARN")
        lines.append(f"  [{mark}] {c['name']}: {c['detail']}")
    return "\n".join(lines)
