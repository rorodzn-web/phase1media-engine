"""Media inspection: resolution, frame rate, codecs, bit depth, colour metadata, audio, log-profile detection."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from ..util import ffmpeg_base, ffprobe_json, parse_rate, run



def _bit_depth(pix_fmt: str, raw: str | None) -> int:
    if raw and str(raw).isdigit():
        return int(raw)
    m = re.search(r"(10|12|16)(le|be)$", pix_fmt or "")
    return int(m.group(1)) if m else 8


def probe(path: str | Path) -> dict:
    """Return a normalised summary of a media file (ffprobe based)."""
    data = ffprobe_json(path)
    fmt = data.get("format", {})
    video = next((s for s in data["streams"] if s["codec_type"] == "video"
                  and not s.get("disposition", {}).get("attached_pic")), None)
    audios = [s for s in data["streams"] if s["codec_type"] == "audio"]
    info: dict = {
        "path": str(Path(path).resolve()),
        "container": fmt.get("format_name"),
        "duration": float(fmt.get("duration") or 0.0),
        "size_bytes": int(fmt.get("size") or 0),
        "timecode": (fmt.get("tags") or {}).get("timecode"),
        "video": None,
        "audio": [],
    }
    if video:
        rotation = 0
        for sd in video.get("side_data_list", []) or []:
            if "rotation" in sd:
                rotation = int(sd["rotation"])
        w, h = int(video["width"]), int(video["height"])
        if abs(rotation) in (90, 270):
            w, h = h, w
        fps = parse_rate(video.get("avg_frame_rate")) or parse_rate(video.get("r_frame_rate"))
        info["video"] = {
            "codec": video.get("codec_name"), "profile": video.get("profile"),
            "width": w, "height": h, "rotation": rotation,
            "fps": round(fps, 4), "fps_fraction": video.get("avg_frame_rate"),
            "variable_frame_rate": video.get("avg_frame_rate") != video.get("r_frame_rate"),
            "pix_fmt": video.get("pix_fmt"),
            "bit_depth": _bit_depth(video.get("pix_fmt", ""), video.get("bits_per_raw_sample")),
            "color_space": video.get("color_space"), "color_transfer": video.get("color_transfer"),
            "color_primaries": video.get("color_primaries"), "color_range": video.get("color_range"),
            "frames": int(video["nb_frames"]) if str(video.get("nb_frames", "")).isdigit() else None,
            "bitrate": int(video["bit_rate"]) if str(video.get("bit_rate", "")).isdigit() else None,
        }
    for a in audios:
        info["audio"].append({"index": a["index"], "codec": a.get("codec_name"),
                              "sample_rate": int(a.get("sample_rate") or 0), "channels": a.get("channels"),
                              "layout": a.get("channel_layout")})
    return info


# ---------------------------------------------------------------- log / HDR profile detection
# Sony NRT XML: <Item name="CaptureGammaEquation" value="s-log3-cine"/> (also accept the attribute-less form)
_SONY_GAMMA = re.compile(rb'CaptureGammaEquation"?\s+value="([^"]+)"')
_SONY_GAMUT = re.compile(rb'CaptureColorPrimaries"?\s+value="([^"]+)"')


def _sony_sidecar(path: Path) -> Path | None:
    # Sony writes C0001.MP4 + C0001M01.XML next to it.
    for cand in (path.with_name(path.stem + "M01.XML"), path.with_name(path.stem + "M01.xml")):
        if cand.exists():
            return cand
    return None


def _scan_bytes(path: Path, window: int = 4 << 20) -> bytes:
    size = path.stat().st_size
    with path.open("rb") as f:
        head = f.read(window)
        if size > window * 2:
            f.seek(-window, 2)
            return head + f.read(window)
    return head


def detect_color_profile(path: str | Path, info: dict | None = None, sample_luma: bool = True) -> dict:
    """Identify log/HDR encodings. Never auto-applies a transform: returns evidence + confidence.

    Order of evidence: Sony sidecar XML -> embedded Sony XML in the MP4 -> stream transfer tags
    -> luma heuristic (low confidence, only a hint)."""
    p = Path(path)
    info = info or probe(p)
    v = info.get("video") or {}
    result = {"profile": "rec709", "gamut": None, "source": "default", "confidence": 0.5, "evidence": []}

    blobs: list[tuple[str, bytes]] = []
    side = _sony_sidecar(p)
    if side:
        blobs.append(("sidecar-xml", side.read_bytes()))
    try:
        blobs.append(("embedded-xml", _scan_bytes(p)))
    except OSError:
        pass
    for src, blob in blobs:
        m = _SONY_GAMMA.search(blob)
        if m:
            gamma = m.group(1).decode(errors="replace").lower()
            g = _SONY_GAMUT.search(blob)
            result.update(profile=gamma, gamut=g.group(1).decode(errors="replace") if g else None,
                          source=src, confidence=0.98)
            result["evidence"].append(f"Sony metadata CaptureGammaEquation={gamma}")
            return result

    trc = (v.get("color_transfer") or "").lower()
    if trc == "arib-std-b67":
        result.update(profile="hlg", source="stream-tags", confidence=0.95)
        result["evidence"].append("color_transfer=arib-std-b67 (HLG)")
        return result
    if trc == "smpte2084":
        result.update(profile="pq", source="stream-tags", confidence=0.95)
        result["evidence"].append("color_transfer=smpte2084 (PQ/HDR10)")
        return result
    if trc in ("bt709", "smpte170m", "bt470bg", "iec61966-2-1"):
        result.update(source="stream-tags", confidence=0.7)
        result["evidence"].append(f"color_transfer={trc}")

    if sample_luma and v:
        stats = luma_stats(p, info["duration"])
        result["luma"] = stats
        # S-Log3 footage: blacks sit ~ 9-10% (code ~95/1023), whites rarely exceed ~ 60-70%, low contrast.
        if stats and stats["p01"] > 0.07 and stats["p99"] < 0.72 and (stats["p99"] - stats["p01"]) < 0.55 \
                and (v.get("bit_depth") or 8) >= 10:
            result.update(profile="possible-log", source="luma-heuristic", confidence=0.4)
            result["evidence"].append("Raised blacks + compressed highlights on 10-bit footage; confirm manually")
    return result


def luma_stats(path: Path, duration: float, samples: int = 5) -> dict | None:
    vals = []
    for i in range(samples):
        t = duration * (i + 0.5) / samples
        proc = run(ffmpeg_base() + ["-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                                    "-vf", "scale=160:-2,format=gray", "-f", "rawvideo", "-"], check=False)
        if proc.returncode == 0 and proc.stdout:
            vals.append(np.frombuffer(proc.stdout, dtype=np.uint8))
    if not vals:
        return None
    a = np.concatenate(vals).astype(np.float32) / 255.0
    return {"p01": float(np.percentile(a, 1)), "p50": float(np.percentile(a, 50)),
            "p99": float(np.percentile(a, 99)), "mean": float(a.mean())}
