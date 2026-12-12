"""`p1m sync`: keep projects in the R2 vault so any machine (the PC, a laptop, a cloud session) can pick one up.

Remote layout (bucket "phase1media" behind the vault Worker):
  projects/<slug>/manifest.json        {format, project, revision, pushed_at, pushed_from, files: {rel: {sha256, size}}}
  projects/<slug>/files/<rel>          one object per project file (JSON stored in portable form, see bundle.py)
  index.json, INDEX.md                 every project: when/where it was last pushed, size, latest timeline/export
The manifest is written last, so a half-finished push never shows. Blobs are only ever added or replaced (the
Worker has no delete); a file removed locally just drops out of the manifest.

Local bookkeeping lives in <project>/cache/sync.json (never synced): a hash cache keyed by size+mtime, and the
manifest of the last successful push/pull ("base"), which is what makes conflict detection possible:
  local != base and remote != base and local != remote  -> conflict (both sides changed it): reported, skipped
Footage is never overwritten locally (golden rule 1) and a symlinked original is read, never written through."""
from __future__ import annotations

import json
import os
import socket
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..bundle import localize_json, portable_fixer, portable_json
from ..project import PROJECTS_ROOT, SUBDIRS, Project
from ..util import P1MError
from .vault import sha256_file

FORMAT = "p1m-sync/1"
# Everything in a project travels except what is rebuilt on demand (masks, frames, cache), the draft renders
# (renders/previews only with --previews) and incoming/ (cloud-job downloads; footage/ links to them). Custom folders
# (audio/, luts/, graphics/, music/, ...) are included: timelines reference them.
EXCLUDE_DIRS = {"frames", "cache", "renders", "incoming", "node_modules", "__pycache__"}
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini"}
MAX_JSON_REWRITE = 32 * 2**20
MEDIA_DIRS = ("footage", "proxies", "exports", "renders")
KEEP_DIRS = MEDIA_DIRS + ("masks",)   # never dropped from a manifest just because this machine lacks them


@dataclass
class Options:
    footage: bool = True
    proxies: bool = True
    exports: bool = True
    previews: bool = False
    masks: bool | None = None   # SAM 2 mask caches: push sends them only when True; pull takes them unless False


@dataclass
class Plan:
    upload: list[str] = field(default_factory=list)
    download: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    local_only_changes: list[str] = field(default_factory=list)   # pull: kept local edits
    remote_only_changes: list[str] = field(default_factory=list)  # push: changed remotely, local unchanged
    same: int = 0


def remote_prefix(slug: str) -> str:
    return f"projects/{slug}/"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _state_path(root: Path) -> Path:
    return root / SUBDIRS["cache"] / "sync.json"


def _load_state(root: Path) -> dict:
    p = _state_path(root)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            pass
    return {"hashes": {}, "base": {}, "revision": None}


def _save_state(root: Path, st: dict) -> None:
    p = _state_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _is_json_rewritten(rel: str) -> bool:
    """JSON travels in portable form (paths rewritten), except inside media folders."""
    return rel.endswith(".json") and not ("/" in rel and rel.split("/")[0] in MEDIA_DIRS)


def _walk_dir(d: Path):
    if not d.exists():
        return
    for dirpath, dirnames, filenames in os.walk(d, followlinks=True):
        dirnames[:] = sorted(n for n in dirnames if not n.startswith(".") and n != "node_modules")
        for n in sorted(filenames):
            if n in SKIP_NAMES or n.startswith(".") or n.endswith((".part", ".tmp")):
                continue
            yield Path(dirpath) / n


def local_files(proj: Project, opt: Options) -> dict[str, Path]:
    """rel -> local path of everything a push sends."""
    root = proj.root
    out: dict[str, Path] = {}

    def add(p: Path):
        if p.is_file():
            out[p.relative_to(root).as_posix()] = p

    wanted = {"footage": opt.footage, "proxies": opt.proxies, "exports": opt.exports, "masks": bool(opt.masks)}
    dirs = []
    for f in sorted(root.iterdir()):
        if f.name.startswith(".") or f.name in SKIP_NAMES:
            continue
        if f.is_file():
            if not f.name.endswith((".part", ".tmp")):
                add(f)
        elif f.is_dir() and f.name not in EXCLUDE_DIRS and wanted.get(f.name, True):
            dirs.append(f)
    if opt.previews:
        dirs.append(root / SUBDIRS["previews"])
    for d in dirs:
        for f in _walk_dir(d):
            add(f)
    if opt.footage:
        # a source whose original was never linked into footage/ (ingested by absolute path) travels too
        for s in proj.meta.get("sources", {}).values():
            src = Path(s.get("linked") or s["original"])
            src = src if src.is_absolute() else root / src
            rel = f"footage/{src.name}"
            if rel not in out and src.is_file():
                out[rel] = src
    return out


class LocalView:
    """Hashes + bytes of local files in their portable (as-pushed) form."""

    def __init__(self, proj: Project, state: dict):
        self.proj, self.state = proj, state
        self.fix, _ = portable_fixer(proj)
        self._bytes: dict[str, bytes] = {}

    def portable_bytes(self, rel: str, p: Path) -> bytes | None:
        if not _is_json_rewritten(rel) or p.stat().st_size > MAX_JSON_REWRITE:
            return None
        if rel not in self._bytes:
            try:
                self._bytes[rel] = portable_json(p, self.fix)
            except ValueError:   # not valid JSON: send as is
                return None
        return self._bytes[rel]

    def sha(self, rel: str, p: Path) -> tuple[str, int]:
        b = self.portable_bytes(rel, p)
        if b is not None:
            import hashlib
            return hashlib.sha256(b).hexdigest(), len(b)
        st = p.stat()
        key = [st.st_size, st.st_mtime_ns]
        hit = self.state["hashes"].get(rel)
        if hit and hit[:2] == key:
            return hit[2], st.st_size
        h = sha256_file(p)
        self.state["hashes"][rel] = key + [h]
        return h, st.st_size


def _get_manifest(be, slug: str) -> dict | None:
    b = be.get_bytes(remote_prefix(slug) + "manifest.json")
    if b is None:
        return None
    m = json.loads(b)
    if m.get("format") != FORMAT:
        raise P1MError(f"{slug}: remote manifest format {m.get('format')} is not {FORMAT}")
    return m


def _pool(fn, items, workers=4):
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items))


# ---------------------------------------------------------------------------------------------------------- push
def push(proj: Project, be, opt: Options | None = None, force: bool = False, dry_run: bool = False,
         log=print) -> dict:
    opt = opt or Options()
    slug, root = proj.root.name, proj.root
    st = _load_state(root)
    view = LocalView(proj, st)
    files = local_files(proj, opt)
    remote = _get_manifest(be, slug)
    rfiles = (remote or {}).get("files", {})
    base = st.get("base", {})
    plan, entries = Plan(), {}
    log(f"push {slug}: hashing {len(files)} local files")
    for rel, p in files.items():
        sha, size = view.sha(rel, p)
        entries[rel] = {"sha256": sha, "size": size}
        r = rfiles.get(rel, {}).get("sha256")
        b = base.get(rel)
        if r == sha:
            plan.same += 1
        elif r is not None and r != b and not force:
            (plan.conflicts if b is not None and sha != b else plan.remote_only_changes).append(rel)
        else:
            plan.upload.append(rel)
    # remote files this machine never saw (added elsewhere) stay; files deleted here drop out of the manifest
    # (media - footage, proxies, exports, previews - is never dropped: a machine may simply not hold it)
    keep_remote = {rel: e for rel, e in rfiles.items()
                   if rel not in entries and (rel not in base or rel.split("/")[0] in KEEP_DIRS)}
    for rel in plan.conflicts + plan.remote_only_changes:
        entries[rel] = rfiles[rel]     # don't clobber the other machine's version
    up_bytes = sum(entries[r]["size"] for r in plan.upload)
    log(f"  {len(plan.upload)} to upload ({up_bytes / 2**20:.1f} MB), {plan.same} unchanged"
        + (f", {len(plan.remote_only_changes)} newer in the vault (pull first)" if plan.remote_only_changes else "")
        + (f", {len(plan.conflicts)} CONFLICTS" if plan.conflicts else ""))
    for rel in plan.conflicts:
        log(f"  ! conflict {rel}: changed here and in the vault since the last sync (skipped; --force to overwrite)")
    if dry_run:
        _save_state(root, st)
        return {"plan": plan, "uploaded": 0}

    def send(rel):
        p = files[rel]
        b = view.portable_bytes(rel, p)
        key = remote_prefix(slug) + "files/" + rel
        if b is not None:
            be.put_bytes(key, b, entries[rel]["sha256"])
        else:
            if entries[rel]["size"] > 8 * 2**20:
                log(f"  -> {rel} ({entries[rel]['size'] / 2**20:.0f} MB)")
            be.put_file(key, p, entries[rel]["sha256"], log=log)
        return rel

    big = [r for r in plan.upload if entries[r]["size"] > 64 * 2**20]
    small = [r for r in plan.upload if r not in big]
    _pool(send, small)
    for r in big:      # one at a time: each is already a multi-part stream
        send(r)
    manifest = {"format": FORMAT, "project": slug, "revision": uuid.uuid4().hex[:12], "pushed_at": _now(),
                "pushed_from": socket.gethostname(), "parent": (remote or {}).get("revision"),
                "summary": summarize(proj), "files": {**keep_remote, **entries}}
    be.put_bytes(remote_prefix(slug) + "manifest.json", json.dumps(manifest, indent=1).encode())
    # files this push did not reconcile (changed in the vault meanwhile) keep their old base: still pending a pull
    held = set(plan.conflicts + plan.remote_only_changes)
    st["base"] = {rel: (base.get(rel) if rel in held else e["sha256"]) for rel, e in manifest["files"].items()
                  if rel not in held or base.get(rel) is not None}
    st["revision"] = manifest["revision"]
    _save_state(root, st)
    update_index(be, slug, manifest)
    log(f"  pushed revision {manifest['revision']} ({len(manifest['files'])} files)")
    return {"plan": plan, "uploaded": len(plan.upload), "manifest": manifest}


# ---------------------------------------------------------------------------------------------------------- pull
def pull(slug: str, be, projects_root: Path | None = None, opt: Options | None = None, force: bool = False,
         dry_run: bool = False, log=print) -> dict:
    opt = opt or Options()
    remote = _get_manifest(be, slug)
    if remote is None:
        raise P1MError(f"{slug}: not in the vault (p1m projects lists what is)")
    root = Path(projects_root or PROJECTS_ROOT) / slug
    fresh = not (root / "project.json").exists()
    if fresh and not dry_run:
        for sub in SUBDIRS.values():
            (root / sub).mkdir(parents=True, exist_ok=True)
    st = _load_state(root) if not fresh else {"hashes": {}, "base": {}, "revision": None}
    base = st.get("base", {})
    proj = Project(root)
    view = LocalView(proj, st) if not fresh else None
    plan, wanted = Plan(), {}
    for rel, e in remote["files"].items():
        top = rel.split("/")[0]
        if (top == "footage" and not opt.footage) or (top == "proxies" and not opt.proxies) \
                or (top == "exports" and not opt.exports) or (top == "masks" and opt.masks is False) or (rel.startswith("renders/previews/") and not opt.previews):
            continue
        wanted[rel] = e
        p = root / rel
        if not (p.exists() or p.is_symlink()):
            plan.download.append(rel)
            continue
        if not p.exists():       # dangling symlink (original not on this machine)
            if top == "footage":
                plan.download.append(rel)
            continue
        sha, _ = view.sha(rel, p) if view else (None, 0)
        b = base.get(rel)
        if sha == e["sha256"]:
            plan.same += 1
        elif top == "footage":
            plan.conflicts.append(rel)        # never replace footage
        elif sha == b or force:
            plan.download.append(rel)
        elif e["sha256"] == b:
            plan.local_only_changes.append(rel)
        else:
            plan.conflicts.append(rel)
    down = sum(wanted[r]["size"] for r in plan.download)
    log(f"pull {slug} (revision {remote['revision']} from {remote.get('pushed_from', '?')}, "
        f"{remote.get('pushed_at', '?')}): {len(plan.download)} to download ({down / 2**20:.1f} MB), "
        f"{plan.same} unchanged" + (f", {len(plan.local_only_changes)} edited here (kept)"
                                    if plan.local_only_changes else "")
        + (f", {len(plan.conflicts)} CONFLICTS" if plan.conflicts else ""))
    for rel in plan.conflicts:
        why = "footage differs - originals are never replaced" if rel.startswith("footage/") else \
            "changed here and in the vault since the last sync (skipped; --force takes the vault's copy)"
        log(f"  ! conflict {rel}: {why}")
    if dry_run:
        return {"plan": plan, "downloaded": 0}

    def fetch(rel):
        dest = root / rel
        if dest.is_symlink():
            dest.unlink()        # replace the link itself, never write through it
        be.get_file(remote_prefix(slug) + "files/" + rel, dest)
        if sha256_file(dest) != wanted[rel]["sha256"]:      # verified before JSON is localized
            dest.unlink()
            raise P1MError(f"{rel}: checksum mismatch after download (try again)")
        return rel

    big = [r for r in plan.download if wanted[r]["size"] > 64 * 2**20]
    _pool(fetch, [r for r in plan.download if r not in big])
    for r in big:
        log(f"  <- {r} ({wanted[r]['size'] / 2**20:.0f} MB)")
        fetch(r)
    for rel in plan.download:
        if _is_json_rewritten(rel) and rel != "project.json":
            try:
                localize_json(root / rel)
            except ValueError:
                pass
    if "project.json" in plan.download:
        _localize_project(root)
    st = _load_state(root)
    st["base"] = {**base, **{rel: e["sha256"] for rel, e in wanted.items()
                             if rel not in plan.conflicts and rel not in plan.local_only_changes}}
    st["revision"] = remote["revision"]
    view = LocalView(Project(root), st)
    for rel in plan.download:          # warm the hash cache so the next push doesn't re-hash big files
        if (root / rel).exists():
            view.sha(rel, root / rel)
    _save_state(root, st)
    log(f"  {root}")
    return {"plan": plan, "downloaded": len(plan.download), "root": root}


def _localize_project(root: Path) -> None:
    """project.json arrives portable: footage paths -> this machine's footage/ folder, ${P1M_ENGINE} expanded."""
    localize_json(root / "project.json")
    meta = json.loads((root / "project.json").read_text(encoding="utf-8"))
    for s in meta.get("sources", {}).values():
        for k in ("original", "linked", "proxy"):
            v = s.get(k)
            if isinstance(v, str) and v and not Path(v).is_absolute() and not v.startswith("$"):
                s[k] = str((root / v).resolve()) if k != "proxy" else v
    (root / "project.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


# -------------------------------------------------------------------------------------------------------- status
def status(proj_or_slug, be, projects_root: Path | None = None, opt: Options | None = None) -> dict:
    """Compare local and vault without transferring anything."""
    opt = opt or Options()
    slug = proj_or_slug.root.name if isinstance(proj_or_slug, Project) else str(proj_or_slug)
    root = proj_or_slug.root if isinstance(proj_or_slug, Project) else Path(projects_root or PROJECTS_ROOT) / slug
    remote = _get_manifest(be, slug)
    rfiles = (remote or {}).get("files", {})
    out = {"project": slug, "local": (root / "project.json").exists(), "remote": remote is not None,
           "revision": (remote or {}).get("revision"), "pushed_at": (remote or {}).get("pushed_at"),
           "pushed_from": (remote or {}).get("pushed_from"), "files": {}}
    if not out["local"]:
        out["files"] = {rel: "remote-only" for rel in rfiles}
        return out
    proj = Project(root)
    st = _load_state(root)
    base = st.get("base", {})
    view = LocalView(proj, st)
    files = local_files(proj, opt)
    for rel, p in files.items():
        sha, _ = view.sha(rel, p)
        r, b = rfiles.get(rel, {}).get("sha256"), base.get(rel)
        if r is None:
            out["files"][rel] = "local-only"
        elif r == sha:
            continue
        elif sha == b:
            out["files"][rel] = "vault-newer"
        elif r == b:
            out["files"][rel] = "local-newer"
        else:
            out["files"][rel] = "conflict"
    for rel in rfiles:
        if rel not in files:
            out["files"][rel] = "remote-only" if rel not in base or rel.split("/")[0] in KEEP_DIRS \
                else "deleted-here"
    _save_state(root, st)
    return out


# --------------------------------------------------------------------------------------------------------- index
def summarize(proj: Project) -> dict:
    meta = proj.meta
    tl = sorted((proj.root / "timelines").glob("v*.json"))
    ex = sorted((proj.root / SUBDIRS["exports"]).glob("*.mp4"), key=lambda p: p.stat().st_mtime)
    dur = 0.0
    for s in meta.get("sources", {}).values():
        try:
            dur += float((s.get("probe") or {}).get("duration") or 0)
        except (TypeError, ValueError):
            pass
    return {"name": meta.get("name", proj.root.name), "created": meta.get("created"),
            "sources": len(meta.get("sources", {})), "footage_seconds": round(dur, 1),
            "latest_timeline": tl[-1].stem if tl else None, "latest_export": ex[-1].name if ex else None,
            "client": meta.get("client"), "tags": meta.get("tags"),
            "jobs": [j.get("project_id") for j in meta.get("jobs", [])] or None}


def tag_project(proj: Project, job: str | None = None, kind: str = "new", client: str | None = None,
                tags: list[str] | None = None) -> dict:
    """Record who/what a project is for in project.json (shows in the vault index): the client, free tags, and the
    Lovable Editor job ids that produced it (a revision job is appended to its parent's project)."""
    meta = proj.meta
    if client:
        meta["client"] = client
    if tags:
        meta["tags"] = sorted(set(meta.get("tags") or []) | set(tags))
    if job and job not in [j.get("project_id") for j in meta.get("jobs", [])]:
        meta.setdefault("jobs", []).append({"project_id": job, "kind": kind, "at": _now()})
    proj.save_meta(meta)
    return meta


def find_projects(idx: dict, job: str | None = None, text: str | None = None) -> list[str]:
    """Vault projects that hold a Lovable job id, or whose slug/name/client/tags contain `text`."""
    out = []
    for slug, p in idx.get("projects", {}).items():
        if job and job in (p.get("jobs") or []):
            out.append(slug)
        elif text and not job:
            hay = " ".join(str(x) for x in [slug, p.get("name"), p.get("client"), *(p.get("tags") or [])]).lower()
            if text.lower() in hay:
                out.append(slug)
    return sorted(out, key=lambda s: idx["projects"][s].get("pushed_at") or "", reverse=True)


def update_index(be, slug: str, manifest: dict) -> dict:
    b = be.get_bytes("index.json")
    idx = json.loads(b) if b else {"format": "p1m-index/1", "projects": {}}
    idx["projects"][slug] = {"revision": manifest["revision"], "pushed_at": manifest["pushed_at"],
                             "pushed_from": manifest.get("pushed_from"), "files": len(manifest["files"]),
                             "bytes": sum(e["size"] for e in manifest["files"].values()),
                             **manifest.get("summary", {})}
    idx["updated"] = _now()
    be.put_bytes("index.json", json.dumps(idx, indent=1).encode())
    be.put_bytes("INDEX.md", index_markdown(idx).encode())
    return idx


def index_markdown(idx: dict) -> str:
    rows = ["# Phase1Media projects", "", f"Updated {idx.get('updated', '?')}. Pull one with "
            "`p1m sync pull <project>`.", "",
            "| Project | Name | Sources | Footage | Latest timeline | Latest export | Size | Pushed | From |",
            "|---|---|---|---|---|---|---|---|---|"]
    for slug, p in sorted(idx["projects"].items(), key=lambda kv: kv[1].get("pushed_at") or "", reverse=True):
        rows.append(f"| {slug} | {p.get('name') or ''} | {p.get('sources', '')} | "
                    f"{p.get('footage_seconds') or 0:.0f} s | {p.get('latest_timeline') or ''} | "
                    f"{p.get('latest_export') or ''} | {p.get('bytes', 0) / 2**20:.0f} MB | "
                    f"{(p.get('pushed_at') or '')[:16]} | {p.get('pushed_from') or ''} |")
    return "\n".join(rows) + "\n"


def read_index(be) -> dict:
    b = be.get_bytes("index.json")
    return json.loads(b) if b else {"format": "p1m-index/1", "projects": {}}


def local_projects(projects_root: Path | None = None) -> list[Path]:
    base = Path(projects_root or PROJECTS_ROOT)
    if not base.exists():
        return []
    return sorted(p for p in base.iterdir() if (p / "project.json").exists() and not p.name.startswith(("_", ".")))


def local_sync_info(root: Path) -> dict:
    st = _load_state(root)
    return {"revision": st.get("revision")}


__all__ = ["Options", "push", "pull", "status", "read_index", "update_index", "local_projects", "local_sync_info",
           "summarize"]
