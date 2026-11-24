"""Shot-change detection using FFmpeg's scdet filter (no extra dependency), plus per-shot stats."""
from __future__ import annotations

import re
import tempfile
from pathlib import Path

from ..util import ffmpeg_base, ffmpeg_filter_path, run


def detect_cuts(path: str | Path, threshold: float = 10.0, analysis_width: int = 320) -> list[dict]:
    with tempfile.TemporaryDirectory() as td:
        meta = Path(td) / "scd.txt"
        # metadata filter writes to a file; escape for the filtergraph parser (Windows drive letters!)
        meta_arg = ffmpeg_filter_path(meta)
        run(ffmpeg_base() + ["-i", str(path), "-an", "-vf",
                             f"scale={analysis_width}:-2,scdet=threshold={threshold}:sc_pass=1,"
                             f"metadata=mode=print:file={meta_arg}", "-f", "null", "-"])
        txt = meta.read_text() if meta.exists() else ""
    cuts = []
    for block in re.split(r"(?=frame:\d+)", txt):
        m_t = re.search(r"pts_time:([\d.]+)", block)
        m_s = re.search(r"lavfi\.scd\.score=([\d.]+)", block)
        if m_t:
            cuts.append({"t": round(float(m_t.group(1)), 3), "score": float(m_s.group(1)) if m_s else None})
    return cuts


def shots_from_cuts(cuts: list[dict], duration: float, min_len: float = 0.2) -> list[dict]:
    edges = [0.0] + [c["t"] for c in cuts if 0 < c["t"] < duration] + [duration]
    shots = []
    for a, b in zip(edges, edges[1:]):
        if b - a >= min_len:
            shots.append({"index": len(shots), "start": round(a, 3), "end": round(b, 3),
                          "duration": round(b - a, 3)})
    return shots
