"""Publish the option catalog + card previews to the Editor app (rework R5, app docs/CATALOG_SYNC.md).

The engine owns `catalog/options.json` and `catalog/previews/` (gitignored: some preview footage is third-party).
The app draws its wizard cards from what this pushes, so a card can never promise something the engine doesn't do.

Auth = the studio PC's render-machine token (`.env.worker`), the same as the worker heartbeat. Flow:
  1. POST /api/public/catalog-sync {op:"upload", files:[{path,size,content_type}]} (<= 30 per call)
     -> signed upload URLs in the app's private `previews` bucket; PUT each file.
  2. POST {op:"commit", options} -> the app stores the catalog and lists any preview it references but doesn't have.
Unchanged files are skipped (sha256 in catalog/previews/.published.json, per app host). Never prints the token or
the signed URLs."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..project import ENGINE_ROOT
from ..util import P1MError
from . import _put, post_retry

CATALOG_DIR = ENGINE_ROOT / "catalog"
PATH_RE = re.compile(r"^previews/(styles|captions|effects)/[a-z0-9_]+\.(jpg|mp4|webm)$|^previews/sounds/[a-z0-9_]+\.m4a$")
CTYPE = {".jpg": "image/jpeg", ".mp4": "video/mp4", ".webm": "video/webm", ".m4a": "audio/mp4"}
MAX_BYTES = 2 * 1024 * 1024
BATCH = 30


def build_sound_previews(options: dict, root: Path = CATALOG_DIR, log=print) -> int:
    """AAC previews of the library sounds the editor offers (CC0 / CC-BY files from library/sfx), ending as softly as in
    a finished video (`smooth_end`)."""
    from ..render.audio import SR, decode, smooth_end
    from ..util import ffmpeg_base, run
    n = 0
    for snd in options.get("sounds", []):
        dest = root / snd["preview"]
        if dest.exists():
            continue
        src = ENGINE_ROOT / "library" / "sfx" / snd["id"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        x = decode(src)
        x = smooth_end(x[: 20 * SR], cut=len(x) > 20 * SR)
        run(ffmpeg_base() + ["-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", "-c:a", "aac", "-b:a", "128k", str(dest)],
            input=x.astype("float32").tobytes())
        n += 1
    if n:
        log(f"  built {n} sound preview(s)")
    return n


def preview_files(options: dict, root: Path = CATALOG_DIR) -> list[dict]:
    """Every preview file the catalog references, checked against the app's path/size/type rules."""
    out, seen = [], set()
    for group in ("styles", "captions", "effects", "sounds"):
        for opt in options.get(group, []):
            prev = opt.get("preview") or {}
            if isinstance(prev, str):
                prev = {"file": prev}
            for key in ("poster", "loop", "loop_webm", "file"):
                rel = prev.get(key)
                if not rel or rel in seen:
                    continue
                seen.add(rel)
                if not PATH_RE.match(rel):
                    raise P1MError(f"{group}/{opt['id']}: preview path {rel!r} doesn't match the app's rule")
                f = root / rel
                if not f.exists():
                    raise P1MError(f"missing preview {rel} (run scripts/build_previews.py)")
                size = f.stat().st_size
                if size > MAX_BYTES:
                    raise P1MError(f"{rel} is {size / 1e6:.2f} MB, over the app's 2 MB limit")
                out.append({"path": rel, "file": f, "size": size, "content_type": CTYPE[f.suffix]})
    return out


def _sha(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


def publish(env: dict, *, force: bool = False, dry_run: bool = False, root: Path = CATALOG_DIR,
            log=print, options: dict | None = None, commit: bool = True) -> dict:
    """`commit=False` only uploads the previews: the list itself then goes to HQ with its engine release."""
    options = options or json.loads((root / "options.json").read_text(encoding="utf-8"))
    if not dry_run:
        build_sound_previews(options, root, log=log)
    files = preview_files(options, root)
    base = env["P1M_APP_URL"].rstrip("/")
    url = f"{base}/api/public/catalog-sync"
    auth = f"Bearer {env['P1M_WORKER_TOKEN']}"
    machine = env["P1M_WORKER_MACHINE"]
    state_file = root / "previews" / ".published.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    done: dict = state.get(base, {})
    todo = [f for f in files if force or done.get(f["path"]) != _sha(f["file"])]
    log(f"  catalog v{options.get('version')}: {len(files)} preview files, {len(todo)} to upload"
        f"{' (dry run)' if dry_run else ''}")
    if dry_run:
        return {"uploaded": 0, "to_upload": [f["path"] for f in todo], "missing": None}

    for i in range(0, len(todo), BATCH):
        chunk = todo[i:i + BATCH]
        code, data = post_retry(url, auth, {"machine_id": machine, "op": "upload",
                                            "files": [{k: f[k] for k in ("path", "size", "content_type")}
                                                      for f in chunk]})
        if code == 401:
            raise P1MError("the app refused the worker token (401): check .env.worker")
        if code != 200:
            raise P1MError(f"catalog-sync upload refused (HTTP {code}): {data.get('error', '')}")
        urls = {u["path"]: u["upload_url"] for u in data.get("uploads", [])}
        for f in chunk:
            if f["path"] not in urls:
                raise P1MError(f"the app returned no upload URL for {f['path']}")
            _put(urls[f["path"]], f["file"], f["content_type"])
            done[f["path"]] = _sha(f["file"])
        state[base] = done
        state_file.write_text(json.dumps(state, indent=1), encoding="utf-8")
        log(f"  uploaded {min(i + BATCH, len(todo))}/{len(todo)}")

    if not commit:
        return {"uploaded": len(todo), "missing": None}
    code, data = post_retry(url, auth, {"machine_id": machine, "op": "commit", "options": options})
    if code != 200:
        raise P1MError(f"catalog-sync commit refused (HTTP {code}): {data.get('error', '')}")
    missing = data.get("missing") or []
    log(f"  committed catalog v{options.get('version')}; "
        + (f"MISSING in the app: {', '.join(missing)}" if missing else "every preview is in the app"))
    return {"uploaded": len(todo), "missing": missing}
