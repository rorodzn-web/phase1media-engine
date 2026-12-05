"""Editor pack (timeline editor, plan R8 / docs/TIMELINE_EDITOR_PLAN.md): everything the app's timeline editor needs
to show and preview one rendered timeline version, with no file path from this machine in it.

    projects/<slug>/editor_pack/v<NNNN>/
      manifest.json            what is in the pack (+ sha256 / bytes per asset), sources, lanes, approximations
      timeline.json            the timeline version; every file path replaced by an asset path inside the pack
      proxies/<source>.mp4     720p H.264 + AAC, 1 s GOP (the ingest proxy when it exists)
      peaks/<id>.json          waveform: 100 peaks per second, 0..255
      thumbs/<source>.jpg      filmstrip: one frame per second, 90 px high, left to right
      audio/<id>.m4a           music tracks and sound effects (AAC)
      media/<file>             images / videos used by graphics
      fonts/<file>             the font files of every family the captions and graphics use (OFL library)

The app uploads it through `editor_pack` in the job payload (per-job token, like progress reports):
    {"op": "upload", "project_id", "timeline_version", "files": [{path, bytes, sha256, content_type}]}  (<= 30)
      -> {"uploads": [{"path", "upload_url"}]}
    {"op": "commit", "project_id", "timeline_version", "manifest": {...}} -> {"ok": true, "missing": [...]}
Nothing here prints a token or a signed URL."""
from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..project import ENGINE_ROOT, Project
from ..timeline.store import TimelineStore
from ..util import P1MError, ffmpeg_base, run

PACK_VERSION = 1
BATCH = 30
MAX_FILE = 200 * 2**20
MAX_TOTAL = 600 * 2**20
PEAKS_PER_S = 100
THUMB_H = 90
ASSET_RE = re.compile(r"^(proxies|peaks|thumbs|audio|media|fonts)/[A-Za-z0-9._-]+$|^(manifest|timeline)\.json$")
CTYPES = {".mp4": "video/mp4", ".m4a": "audio/mp4", ".json": "application/json", ".jpg": "image/jpeg",
          ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp", ".gif": "image/gif", ".webm": "video/webm",
          ".mov": "video/mp4", ".ttf": "font/ttf", ".otf": "font/otf", ".woff2": "font/woff2", ".woff": "font/woff"}
# Things the browser preview can only approximate; the app labels them "exact on render".
APPROXIMATIONS = ["behind_subject depth (needs the PC's masks)", "light rays", "colour grade / LUTs",
                  "caption line metrics (libass)", "graphic sound cues (resolved by tag at render)"]
_ABS = re.compile(r"^([A-Za-z]:[\\/]|\\\\|/)")


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", name)[:80] or "file"


def _sha(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _resolve(proj: Project, p: str | None) -> Path | None:
    if not p:
        return None
    pp = Path(p)
    for c in ([pp] if pp.is_absolute() else [proj.root / pp, ENGINE_ROOT / pp]):
        if c.is_file():
            return c
    return None


def _probe_duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def peaks(media: Path) -> list[int]:
    """Mono peak envelope, PEAKS_PER_S values per second scaled to 0..255 (empty when there is no audio)."""
    sr = 8000
    r = subprocess.run(ffmpeg_base() + ["-i", str(media), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
                       capture_output=True)
    if r.returncode != 0 or not r.stdout:
        return []
    x = np.abs(np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32)) / 32768.0
    step = sr // PEAKS_PER_S
    n = len(x) // step
    if n == 0:
        return []
    pk = x[: n * step].reshape(n, step).max(axis=1)
    return [int(v) for v in np.clip(np.sqrt(pk) * 255, 0, 255)]     # sqrt: quiet speech still reads


def filmstrip(video: Path, dest: Path, duration: float) -> dict:
    n = max(1, int(math.ceil(duration)))
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-i", str(video), "-vf", f"fps=1,scale=-2:{THUMB_H},tile={n}x1", "-frames:v", "1",
                         "-q:v", "5", str(dest)])
    from PIL import Image
    with Image.open(dest) as im:
        w, h = im.size
    return {"file": f"thumbs/{dest.name}", "interval": 1.0, "count": n, "tile_width": w // n, "height": h}


def _to_m4a(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    run(ffmpeg_base() + ["-i", str(src), "-vn", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(dest)])


def _proxy(proj: Project, sid: str, src: dict, dest: Path) -> None:
    from ..media.ingest import make_proxy
    have = _resolve(proj, src.get("proxy"))
    dest.parent.mkdir(parents=True, exist_ok=True)
    if have and have.suffix.lower() == ".mp4":
        shutil.copyfile(have, dest)
        return
    orig = _resolve(proj, src.get("path"))
    if not orig:
        raise P1MError(f"source {sid}: neither a proxy nor the original is on this machine")
    make_proxy(orig, dest, height=720, fps=src.get("fps"))


def _font_files(families: set[str]) -> list[dict]:
    from ..captions.fonts import index
    out = []
    want = {f.lower() for f in families if f}
    for e in index():
        if e["family"].lower() in want:
            out.append(e)
    return out


def _families(tl: dict) -> set[str]:
    fams = set()
    cs = tl.get("captions", {}).get("style", {})
    fams.add(cs.get("font_family"))
    fams.add(cs.get("emphasis_font_family"))
    for r in (cs.get("roles") or {}).values():
        fams.add((r or {}).get("font_family"))
    for it in tl.get("captions", {}).get("items", []):
        fams.add((it.get("style") or {}).get("font_family"))

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("font", "font_family") and isinstance(v, str):
                    fams.add(v)
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(tl.get("graphics", []))
    return {f for f in fams if f}


def scrub_paths(x, warnings: list[str], where: str = ""):
    """Last line of defence: no absolute path from this machine leaves in the pack."""
    if isinstance(x, dict):
        return {k: scrub_paths(v, warnings, f"{where}.{k}") for k, v in x.items()}
    if isinstance(x, list):
        return [scrub_paths(v, warnings, f"{where}[{i}]") for i, v in enumerate(x)]
    if isinstance(x, str) and _ABS.match(x) and ("\\" in x or x.count("/") > 1):
        warnings.append(f"dropped a local path at {where}")
        return None
    return x


def build(slug: "str | Project", version: int | None = None, *, log=print) -> Path:
    proj = slug if isinstance(slug, Project) else Project.open(slug)
    slug = proj.root.name
    store = TimelineStore(proj)
    v = version or store.head()
    if v is None:
        raise P1MError(f"{slug} has no timeline yet")
    tl_obj = store.load(v)
    tl = tl_obj.model_dump(mode="json")
    out = proj.root / "editor_pack" / f"v{v:04d}"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    warnings: list[str] = []
    sources: dict = {}

    # main-track sources: proxy + waveform + filmstrip
    used = {c["source"] for c in tl["clips"]}
    for sid, src in tl["sources"].items():
        if sid not in used:                       # not on the timeline: nothing to preview, no path to keep
            src.update(path=None, proxy=None, input_lut=None)
            continue
        fname = f"{_safe(sid)}.mp4"
        log(f"  [pack] proxy {sid}")
        _proxy(proj, sid, src, out / "proxies" / fname)
        dur = src.get("duration") or _probe_duration(out / "proxies" / fname)
        entry = {"proxy": f"proxies/{fname}", "duration": dur, "fps": src.get("fps"), "has_audio": src.get("has_audio")}
        if src.get("has_audio", True):
            pk = peaks(out / "proxies" / fname)
            (out / "peaks").mkdir(exist_ok=True)
            (out / "peaks" / f"{_safe(sid)}.json").write_text(json.dumps({"rate": PEAKS_PER_S, "peaks": pk}))
            entry["peaks"] = f"peaks/{_safe(sid)}.json"
        entry["thumbs"] = filmstrip(out / "proxies" / fname, out / "thumbs" / f"{_safe(sid)}.jpg", dur)
        sources[sid] = entry
        src["path"] = None
        src["proxy"] = entry["proxy"]
        src["input_lut"] = None

    # music + sound effects -> AAC (deduplicated by file)
    done: dict[str, str] = {}

    def audio_asset(kind: str, item: dict) -> None:
        p = _resolve(proj, item.get("path"))
        if not p:
            warnings.append(f"{kind} {item['id']}: file not found, left out of the preview")
            item["path"] = None
            return
        key = str(p.resolve())
        if key not in done:
            name = f"{kind}_{_safe(p.stem)}_{hashlib.sha1(key.encode()).hexdigest()[:6]}.m4a"
            _to_m4a(p, out / "audio" / name)
            pk = peaks(out / "audio" / name)
            (out / "peaks").mkdir(exist_ok=True)
            (out / "peaks" / f"{Path(name).stem}.json").write_text(json.dumps({"rate": PEAKS_PER_S, "peaks": pk}))
            done[key] = name
        item["path"] = f"audio/{done[key]}"
        item["peaks"] = f"peaks/{Path(done[key]).stem}.json"
        item["file_duration"] = round(_probe_duration(out / "audio" / done[key]), 3)
    for m in tl["audio"]["music"]:
        audio_asset("music", m)
    for e in tl["audio"]["sfx"]:
        audio_asset("sfx", e)

    # media used by graphics (images / video cards)
    def media(x):
        if isinstance(x, dict):
            if x.get("type") == "media":
                pr = x.get("props") or {}
                p = _resolve(proj, pr.get("src")) if isinstance(pr.get("src"), str) and not str(
                    pr.get("src")).startswith(("http:", "https:", "data:")) else None
                if p and p.stat().st_size <= MAX_FILE and p.suffix.lower() in CTYPES:
                    name = f"{hashlib.sha1(str(p).encode()).hexdigest()[:8]}_{_safe(p.name)}"
                    (out / "media").mkdir(exist_ok=True)
                    if not (out / "media" / name).exists():
                        shutil.copyfile(p, out / "media" / name)
                    pr["src"] = f"media/{name}"
                elif pr.get("src") and not str(pr["src"]).startswith(("https:", "data:")):
                    warnings.append(f"graphic {x.get('id')}: media not packed, shown as a placeholder")
                    pr["src"] = None
            for v in x.values():
                media(v)
        elif isinstance(x, list):
            for v in x:
                media(v)
    media(tl["graphics"])

    # fonts
    fonts = []
    for e in _font_files(_families(tl)):
        p = Path(e["path"])
        if p.stat().st_size > 8 * 2**20:
            continue
        (out / "fonts").mkdir(exist_ok=True)
        shutil.copyfile(p, out / "fonts" / _safe(p.name))
        fonts.append({"family": e["family"], "file": f"fonts/{_safe(p.name)}", "weight": e["weight"],
                      "weight_range": e.get("weight_range"), "italic": e["italic"], "variable": e["variable"]})

    # the rest is preview-irrelevant or machine-local
    tl.get("color", {}).update({"lut": None})
    tl["masks"] = []
    tl = scrub_paths(tl, warnings, "timeline")
    (out / "timeline.json").write_text(json.dumps(tl, ensure_ascii=False), encoding="utf-8")

    assets = []
    total = 0
    for f in sorted(out.rglob("*")):
        if f.is_file():
            rel = f.relative_to(out).as_posix()
            if not ASSET_RE.match(rel):
                raise P1MError(f"pack file name breaks the asset rule: {rel}")
            b = f.stat().st_size
            if b > MAX_FILE:
                raise P1MError(f"pack file too big ({b / 2**20:.0f} MB): {rel}")
            total += b
            assets.append({"path": rel, "bytes": b, "sha256": _sha(f), "content_type": CTYPES.get(f.suffix.lower(),
                                                                                                    "application/octet-stream")})
    if total > MAX_TOTAL:
        raise P1MError(f"editor pack is {total / 2**20:.0f} MB (limit {MAX_TOTAL // 2**20} MB)")
    manifest = {"pack_version": PACK_VERSION, "project": slug, "timeline_version": v,
                "created": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "output": tl["output"], "duration": round(tl_obj.duration, 3),
                "clip_starts": [round(t, 3) for t in tl_obj.clip_starts()],
                "sources": sources, "fonts": fonts, "assets": assets, "bytes": total,
                "track_colours": {"video": "#2F7BFF", "audio": "#22C55E", "graphics": "#8E4FFF", "captions": "#FF8A1E"},
                "approximations": APPROXIMATIONS, "warnings": warnings}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"  [pack] v{v:04d}: {len(assets)} files, {total / 2**20:.1f} MB, {len(warnings)} warning(s)")
    return out


def publish(job, pack: Path, *, log=print) -> dict:
    """Upload a built pack through the payload's editor_pack endpoint (skips when the app has none yet)."""
    url = (job.raw.get("editor_pack") or {}).get("url")
    if not url:
        log("  [pack] the app has no editor_pack endpoint yet: pack kept locally only")
        return {"uploaded": 0, "skipped": True}
    return upload(url, job.auth, job.project_id, pack, log=log)


def backfill(slug: str, edit_id: str, version: int | None = None, *, env: dict | None = None, log=print) -> dict:
    """Studio PC only: attach a pack to an edit delivered before packs existed (worker token, completed edits)."""
    from .worker import load_env
    if not re.fullmatch(r"[0-9a-f-]{36}", edit_id):
        raise P1MError("edit id must be the app's edit uuid")
    env = env or load_env()
    pack = build(slug, version, log=log)
    return upload(env["P1M_APP_URL"].rstrip("/") + "/api/public/editor-pack", f"Bearer {env['P1M_WORKER_TOKEN']}",
                  edit_id, pack, log=log)


def upload(url: str, auth: str, project_id: str, pack: Path, *, log=print) -> dict:
    """Upload a built pack (batches of 30 signed PUTs, then commit). 401 = superseded / not allowed."""
    from . import SupersededError, _put, post_retry
    manifest = json.loads((pack / "manifest.json").read_text(encoding="utf-8"))
    v = manifest["timeline_version"]
    files = manifest["assets"] + [{"path": "manifest.json", "bytes": (pack / "manifest.json").stat().st_size,
                                   "sha256": _sha(pack / "manifest.json"), "content_type": "application/json"}]
    sent = 0
    for i in range(0, len(files), BATCH):
        chunk = files[i:i + BATCH]
        code, data = post_retry(url, auth, {"op": "upload", "project_id": project_id, "timeline_version": v,
                                            "files": chunk})
        if code == 401:
            raise SupersededError("editor-pack upload refused (401): token replaced or not allowed for this edit")
        if code != 200:
            raise P1MError(f"editor-pack upload links refused (HTTP {code})")
        links = {u["path"]: u["upload_url"] for u in data.get("uploads", [])}
        for f in chunk:
            if f["path"] not in links:
                raise P1MError(f"the app gave no upload link for {f['path']}")
            _put(links[f["path"]], pack / f["path"], f["content_type"])
            sent += 1
    code, data = post_retry(url, auth, {"op": "commit", "project_id": project_id, "timeline_version": v,
                                        "manifest": manifest})
    if code != 200:
        raise P1MError(f"editor-pack commit refused (HTTP {code})")
    log(f"  [pack] uploaded {sent} files; missing after commit: {len(data.get('missing') or [])}")
    return {"uploaded": sent, "missing": data.get("missing") or []}

