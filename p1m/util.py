"""Shared helpers: subprocess wrappers, file fingerprints, JSON IO, caching."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Sequence


class P1MError(RuntimeError):
    """Raised for user-facing engine errors."""


def require_tool(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise P1MError(f"Required tool '{name}' not found on PATH. Run scripts/setup.sh (or setup.ps1).")
    return path


def run(cmd: Sequence[str], *, capture: bool = True, check: bool = True, input: bytes | None = None,
        timeout: float | None = None) -> subprocess.CompletedProcess:
    proc = subprocess.run(list(map(str, cmd)), capture_output=capture, input=input, timeout=timeout)
    if check and proc.returncode != 0:
        err = proc.stderr.decode(errors="replace")[-3000:] if capture else ""
        raise P1MError(f"Command failed ({proc.returncode}): {' '.join(map(str, cmd))[:400]}\n{err}")
    return proc


def ffmpeg_base() -> list[str]:
    return [require_tool("ffmpeg"), "-hide_banner", "-nostdin", "-loglevel", "error", "-y"]


# FFmpeg >= 7 lets filter-negotiated frame colour properties override the -color_* output flags, so the BT.709
# tags must also be set on the frames themselves (after the final scale/format in the filtergraph).
BT709_FRAME_TAGS = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"


def ffmpeg_filter_path(p: str | Path) -> str:
    """Escape a file path for use as a filter option value inside an FFmpeg filtergraph
    (e.g. ``ass=<here>``, ``lut3d=file=<here>``, ``metadata=file=<here>``).

    FFmpeg parses filtergraphs at two levels: the graph level (``,;[]`` and quoting) and the option level
    (``:`` separates options). Windows drive letters (``C:``) break naive escaping, so: forward slashes,
    escape ``\\`` and ``:`` and ``'`` for the option level, then single-quote the whole value for the graph
    level (protects ``, ; [ ]`` and spaces). A literal ``'`` closes the quote, is graph-escaped, and reopens."""
    s = str(p).replace("\\", "/")
    s = s.replace(":", "\\:")
    return "'" + s.replace("'", "'\\\\\\''") + "'"


def ffprobe_json(path: str | Path) -> dict:
    out = run([require_tool("ffprobe"), "-v", "error", "-print_format", "json",
               "-show_format", "-show_streams", str(path)]).stdout
    return json.loads(out)


def fingerprint(path: str | Path, chunk: int = 1 << 20) -> str:
    """Fast, stable content fingerprint: size + first/last 1 MiB. Good enough to detect changed media
    without hashing multi-GB camera files."""
    p = Path(path)
    size = p.stat().st_size
    h = hashlib.sha256(str(size).encode())
    with p.open("rb") as f:
        h.update(f.read(chunk))
        if size > chunk * 2:
            f.seek(-chunk, os.SEEK_END)
            h.update(f.read(chunk))
    return h.hexdigest()[:20]


def params_key(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text())


def write_json(path: str | Path, data: Any) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, default=str))
    tmp.replace(p)
    return p


def cached_json(cache_file: Path, compute: Callable[[], Any], force: bool = False) -> tuple[Any, bool]:
    """Return (data, was_cached)."""
    if cache_file.exists() and not force:
        return read_json(cache_file), True
    data = compute()
    write_json(cache_file, data)
    return data, False


def parse_rate(rate: str | None) -> float:
    if not rate or rate in ("0/0", "0"):
        return 0.0
    if "/" in rate:
        n, d = rate.split("/")
        return float(n) / float(d) if float(d) else 0.0
    return float(rate)


def fmt_tc(seconds: float) -> str:
    m, s = divmod(max(seconds, 0.0), 60)
    return f"{int(m):02d}:{s:06.3f}"
