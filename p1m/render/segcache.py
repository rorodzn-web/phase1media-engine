"""Incremental rendering (integration plan P3): content-hashed plate cache + Remotion segment cache.

A render has three expensive stages: SAM 2 masks (cached in masking/sam2_masks.py), the plate/subject pass
(Python frame pipeline over every frame) and the Remotion compositor (every frame). This module makes the last
two incremental:

* **Plate cache** - the plate video, subject RGBA frames, tracked positions and face positions depend only on the
  picture side of the timeline (sources, clips, camera, colour, output, reframe...), the depth intervals, the
  masks used, the tracked elements and the analysis tracks. Their hash names a reusable folder under
  remotion/public/jobs/plate_<key>, so caption / graphics / sound edits skip the pass entirely.
* **Segment cache** - Remotion renders fixed-grid segments (default 4 s). Each segment's key hashes the global
  render inputs (plate key, output, camera, fonts, caption style, renderer code...) plus only the elements and
  caption pages visible in that segment (+/- a few frames for motion blur). Unchanged segments are reused
  byte-for-byte and stream-copied into the output with the newly rendered ones (ffmpeg concat, no re-encode).

Anything not attributable to a time range goes into the global key (conservative: when unsure, re-render)."""
from __future__ import annotations

import hashlib
import os
import json
import math
import shutil
import subprocess
import time
from pathlib import Path

from ..project import ENGINE_ROOT
from ..util import P1MError, ffmpeg_base, params_key, run

REMOTION_ROOT = ENGINE_ROOT / "remotion"
SEG_SECONDS = 4.0
PAD_FRAMES = 3          # camera motion blur / sub-frame sampling reach into neighbouring frames
_LOCAL_TL_KEYS = ("graphics", "captions")        # per-segment
_IGNORED_TL_KEYS = ("audio", "meta", "version", "project")   # never affect pixels


def _hash_files(paths: list[Path]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(str(p.relative_to(ENGINE_ROOT)).replace("\\", "/").encode())
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


def plate_code_hash() -> str:
    """Python side of the picture (frame pipeline, camera, colour, masks refine, tracking)."""
    root = ENGINE_ROOT / "p1m"
    files = [p for d in ("render", "masking", "media") for p in (root / d).glob("*.py")]
    files += [root / "analysis" / "tracking.py", root / "timeline" / "schema.py"]
    return _hash_files([f for f in files if f.exists() and f.name != "segcache.py"])


def remotion_code_hash() -> str:
    src = REMOTION_ROOT / "src"
    files = [p for p in src.rglob("*") if p.is_file()]
    for extra in ("package-lock.json", "package.json", "remotion.config.ts"):
        if (REMOTION_ROOT / extra).exists():
            files.append(REMOTION_ROOT / extra)
    return _hash_files(files)


def plate_key(tl_dump: dict, *, w: int, h: int, mode: str, use_proxies: bool, intervals: list, mask_dirs: list[str],
              tracked: dict, source_fingerprints: dict, analysis_blobs: list[bytes]) -> str:
    d = {k: v for k, v in tl_dump.items() if k not in _LOCAL_TL_KEYS + _IGNORED_TL_KEYS}
    d = strip_editor_only(d)
    d["export"] = {k: v for k, v in (d.get("export") or {}).items()
                   if not any(a in k for a in ("loudness", "peak", "audio"))}
    extra = [hdr_engine(tl_dump)] if hdr_engine(tl_dump) else []   # only HDR edits: other caches stay valid
    return params_key("plate-v1", plate_code_hash(), d, w, h, mode, use_proxies, intervals, sorted(mask_dirs),
                      tracked, source_fingerprints, [hashlib.sha256(b).hexdigest() for b in analysis_blobs],
                      lut_hashes(tl_dump), *extra)


def hdr_engine(tl_dump: dict) -> str | None:
    """Which HDR->SDR converter this host uses for the edit's HLG/PQ sources ('libplacebo' on a GPU or Mesa's
    software Vulkan, else the 'zscale' fallback). They look different (zscale/mobius is flatter and greyer), so a
    plate made with one must never be reused by a host that has the other."""
    from ..env import gpu
    color = tl_dump.get("color") or {}
    if not color.get("apply_input_transforms", True):
        return None
    if not any((s or {}).get("input_transform") == "hdr_to_sdr" and not (s or {}).get("input_lut")
               for s in (tl_dump.get("sources") or {}).values()):
        return None
    if not gpu.libplacebo_available():
        return "zscale"
    return "libplacebo-sw" if gpu.vulkan_is_software() else "libplacebo"


# Fields that never change the picture: per-clip dialogue level / mute (manual-edit faders) and the editor's track
# row. Dropped from the plate key so a fader move reuses the plate, and so old caches stay valid.
_CLIP_AUDIO_KEYS = ("gain_db", "muted")


def strip_editor_only(x):
    if isinstance(x, dict):
        out = {k: strip_editor_only(v) for k, v in x.items() if k != "lane"}
        if isinstance(out.get("clips"), list):
            out["clips"] = [{k: v for k, v in c.items() if k not in _CLIP_AUDIO_KEYS} if isinstance(c, dict) else c
                            for c in out["clips"]]
        return out
    if isinstance(x, list):
        return [strip_editor_only(v) for v in x]
    return x


def lut_hashes(tl_dump: dict) -> dict:
    """Content hashes of the look LUT and the sources' input LUTs: the timeline only stores their PATHS, so a LUT
    edited in place (a re-tuned grade) must still invalidate the plate."""
    paths = [(tl_dump.get("color") or {}).get("lut")]
    paths += [(s or {}).get("input_lut") for s in (tl_dump.get("sources") or {}).values()]
    out = {}
    for p in paths:
        if p and Path(p).is_file():
            out[str(p)] = hashlib.sha256(Path(p).read_bytes()).hexdigest()
    return out


def _norm(obj, job_id: str):
    """JSON with the per-render job id folded out (media links live under jobs/<job_id>/)."""
    return json.loads(json.dumps(obj, sort_keys=True).replace(f"jobs/{job_id}/", "jobs/@/"))


def segment_plan(props: dict, fps: float, total: int, seg_frames: int | None = None,
                 pad: int = PAD_FRAMES) -> list[dict]:
    """-> [{"a": first frame, "b": last frame (inclusive), "key": hash}], a fixed grid so unchanged ranges keep
    their keys across timeline versions."""
    seg = seg_frames or max(1, round(SEG_SECONDS * fps))
    job = props["job"]
    tl = strip_editor_only(props["timeline"])
    jid = job["id"]
    glob_tl = {k: v for k, v in tl.items() if k not in _LOCAL_TL_KEYS + _IGNORED_TL_KEYS}
    glob_tl["captions"] = {k: v for k, v in tl.get("captions", {}).items() if k != "items"}
    glob_job = {k: v for k, v in job.items() if k not in ("id",)}
    gkey = params_key("seg-v1", remotion_code_hash(), _norm(glob_tl, jid), _norm(glob_job, jid))

    def frames_of(start: float, end: float) -> tuple[int, int]:
        return math.floor(start * fps) - pad, math.ceil(end * fps) + pad

    graphics = [(frames_of(g["start"], g["end"]), _norm(g, jid)) for g in tl.get("graphics", [])]
    caps = [(frames_of(c["start"], c["end"]), _norm(c, jid)) for c in tl.get("captions", {}).get("items", [])]
    out = []
    for a in range(0, total, seg):
        b = min(total, a + seg) - 1
        vis_g = [g for (f0, f1), g in graphics if f0 <= b and f1 >= a]
        vis_c = [c for (f0, f1), c in caps if f0 <= b and f1 >= a]
        out.append({"a": a, "b": b, "key": params_key(gkey, a, b, vis_g, vis_c)})
    return out


def render_segments(props_path: Path, plan: list[dict], cache_dir: Path, out: Path, *, crf: int,
                    concurrency: int, composition: str = "P1MComposite", log=print) -> dict:
    """Render the segments whose key is not cached (one Node process, one bundle, one browser), then stream-copy
    all segments into `out`. Returns stats."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    todo = [s for s in plan if not (cache_dir / f"{s['key']}.mp4").exists()]
    t0 = time.time()
    if todo:
        log(f"[segments] rendering {len(todo)}/{len(plan)} segment(s) "
            f"({sum(s['b'] - s['a'] + 1 for s in todo)} frames); {len(plan) - len(todo)} reused")
        # P1M_REMOTION_CONCURRENCY overrides; heavy compositions (3D rigs + motion blur + light rays) can exhaust
        # Chrome's memory at one tab per two cores, so an out-of-memory failure retries at half the tabs (min 2)
        conc = int(os.environ.get("P1M_REMOTION_CONCURRENCY", concurrency))
        node = shutil.which("node") or shutil.which("node.exe")
        if not node:
            raise P1MError("node not found (Node.js is required for the Remotion compositor)")
        spec = props_path.parent / "segments.json"
        while True:
            job = {"composition": composition, "crf": crf, "concurrency": conc,
                   "segments": [{"from": s["a"], "to": s["b"],
                                 "out": str(cache_dir / f"{s['key']}.part.mp4")} for s in todo]}
            spec.write_text(json.dumps(job), encoding="utf-8")
            p = subprocess.run([node, "scripts/render-segments.mjs", str(props_path), str(spec)], cwd=REMOTION_ROOT,
                               capture_output=True, text=True)
            if p.returncode == 0:
                break
            err = p.stderr or p.stdout or ""
            if "ran out of memory" in err and conc > 2:
                conc = max(2, conc // 2)
                log(f"[segments] Chrome ran out of memory - retrying at concurrency {conc}")
                continue
            raise P1MError(f"Remotion segment render failed ({p.returncode}):\n{err[-3000:]}")
        for s in todo:
            part = cache_dir / f"{s['key']}.part.mp4"
            if not part.exists():
                raise P1MError(f"segment {s['a']}-{s['b']} was not written")
            part.replace(cache_dir / f"{s['key']}.mp4")
    else:
        log(f"[segments] all {len(plan)} segment(s) reused from cache")
    rendered_s = round(time.time() - t0, 1)
    lst = props_path.parent / "concat.txt"
    lst.write_text("".join(f"file '{(cache_dir / (s['key'] + '.mp4')).as_posix()}'\n" for s in plan),
                   encoding="utf-8")
    run(ffmpeg_base() + ["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", "-movflags", "+faststart",
                         str(out)])
    for s in plan:  # touch: keeps recently used segments at the front for pruning
        (cache_dir / f"{s['key']}.mp4").touch()
    return {"segments": len(plan), "rendered": len(todo), "reused": len(plan) - len(todo),
            "frames_rendered": sum(s["b"] - s["a"] + 1 for s in todo), "render_seconds": rendered_s}


def prune_dir(cache_dir: Path, max_bytes: int, pattern: str = "*.mp4") -> int:
    """Least-recently-used pruning to `max_bytes`; returns files removed."""
    if not cache_dir.exists():
        return 0
    files = sorted(cache_dir.glob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
    total, removed = 0, 0
    for f in files:
        total += f.stat().st_size
        if total > max_bytes:
            f.unlink(missing_ok=True)
            removed += 1
    return removed
