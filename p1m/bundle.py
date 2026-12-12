"""Portable project bundles: move an edit between machines (PC <-> the cloud routine, integration plan P0).

A project directory holds absolute, OS-specific paths (Windows `Z:\\...` footage originals, engine library SFX,
backslash-relative proxies). `export_bundle` copies what an edit needs - project.json, transcripts, analysis
(face tracks), timelines, plan scripts, project-local SFX, proxies and the footage - and rewrites every path to a
portable form:
  footage originals          -> "footage/<file>"           (relative to the project; the resolver handles it)
  inside the engine checkout -> "${P1M_ENGINE}/<rel>"      (library SFX, LUTs, fonts)
  inside the project         -> "<rel>"                    (forward slashes)
`import_bundle` restores it under the local projects root, expands ${P1M_ENGINE}, re-probes and re-fingerprints
footage that was re-encoded for transport. Masks/renders/exports/caches are rebuilt on the target (cached there).
Originals are never modified (golden rule 1): footage is copied or re-encoded into the bundle."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from .project import ENGINE_ROOT, PROJECTS_ROOT, Project
from .util import P1MError, ffmpeg_base, fingerprint, run, write_json

FORMAT = "p1m-bundle/1"
TOKEN = "${P1M_ENGINE}"
COPY_DIRS = ("transcripts", "analysis", "timelines", "proxies", "sfx")
_REL_BACKSLASH = re.compile(r"^[\w.\-]+(\\[\w.\-]+)+$")


def _norm(p: str) -> str:
    return p.replace("\\", "/").rstrip("/").lower()


def _portable(s: str, footage: dict[str, str], proj_root: str, engine_root: str) -> str:
    n = _norm(s)
    if n in footage:
        return footage[n]
    if n.startswith(proj_root + "/"):
        return s.replace("\\", "/")[len(proj_root) + 1:]
    if n.startswith(engine_root + "/"):
        return TOKEN + "/" + s.replace("\\", "/")[len(engine_root) + 1:]
    if _REL_BACKSLASH.match(s):
        return s.replace("\\", "/")
    return s


def _walk(x, fn):
    if isinstance(x, dict):
        return {k: _walk(v, fn) for k, v in x.items()}
    if isinstance(x, list):
        return [_walk(v, fn) for v in x]
    return fn(x) if isinstance(x, str) else x


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def portable_fixer(proj: Project):
    """(fix, footage) for a project: `fix(str)` rewrites one path string to its portable form; `footage` maps each
    source's normalised original/linked path to "footage/<file>". Shared by bundles and `p1m sync`."""
    footage: dict[str, str] = {}
    for s in proj.meta.get("sources", {}).values():
        src = Path(s.get("linked") or s["original"])
        for k in ("original", "linked"):
            if s.get(k):
                footage[_norm(s[k])] = f"footage/{src.name}"
    proj_root, engine_root = _norm(str(proj.root.resolve())), _norm(str(ENGINE_ROOT))
    return (lambda v: _portable(v, footage, proj_root, engine_root)), footage


def portable_json(path: Path, fix) -> bytes:
    return json.dumps(_walk(json.loads(path.read_text(encoding="utf-8-sig")), fix), indent=1).encode("utf-8")


def localize_json(path: Path) -> None:
    """Expand ${P1M_ENGINE} in a JSON file pulled from a bundle / the vault."""
    engine = str(ENGINE_ROOT).replace("\\", "/")
    expand = lambda v: v.replace(TOKEN, engine) if TOKEN in v else v  # noqa: E731
    path.write_text(json.dumps(_walk(json.loads(path.read_text(encoding="utf-8-sig")), expand), indent=1),
                    encoding="utf-8")


def export_bundle(proj: Project, out_dir: Path, footage_mode: str = "copy", crf: int = 16,
                  with_masks: bool = False, log=print) -> Path:
    """footage_mode: 'copy' (bit-exact) | 'reencode' (x264 CRF `crf`, audio copied - for size-limited transport)
    | 'none' (target supplies footage/<file> itself)."""
    if footage_mode not in ("copy", "reencode", "none"):
        raise P1MError(f"footage_mode must be copy|reencode|none, not {footage_mode}")
    meta = proj.meta
    dest = Path(out_dir) / proj.root.name
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "footage").mkdir(parents=True)
    footage: dict[str, str] = {}
    manifest = {"format": FORMAT, "project": proj.root.name, "exported": datetime.now(timezone.utc).isoformat(
        timespec="seconds"), "footage_mode": footage_mode, "sources": {}, "warnings": []}
    for sid, s in meta.get("sources", {}).items():
        src = Path(s.get("linked") or s["original"])
        rel = f"footage/{src.name}"
        for k in ("original", "linked"):
            if s.get(k):
                footage[_norm(s[k])] = rel
        entry = {"file": rel, "original_fingerprint": s.get("fingerprint"), "reencoded": footage_mode == "reencode"}
        if footage_mode == "copy":
            shutil.copy2(src, dest / rel)
        elif footage_mode == "reencode":
            run(ffmpeg_base() + ["-i", str(src), "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-crf",
                                 str(crf), "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "copy",
                                 "-movflags", "+faststart", str(dest / rel)])
            entry["crf"] = crf
        if footage_mode != "none":
            entry["sha256"] = _sha256(dest / rel)
            log(f"  footage {rel} ({(dest / rel).stat().st_size / 2**20:.1f} MB, {footage_mode})")
        manifest["sources"][sid] = entry
    proj_root, engine_root = _norm(str(proj.root.resolve())), _norm(str(ENGINE_ROOT))
    fix = lambda v: _portable(v, footage, proj_root, engine_root)  # noqa: E731

    write_json(dest / "project.json", _walk(meta, fix))
    for d in COPY_DIRS + (("masks",) if with_masks else ()):
        src_d = proj.root / d
        if src_d.exists():
            shutil.copytree(src_d, dest / d)
    for f in list((dest / "timelines").glob("*.json")) + list((dest / "analysis").glob("*.json")):
        f.write_text(json.dumps(_walk(json.loads(f.read_text(encoding="utf-8")), fix), indent=1), encoding="utf-8")
    for f in proj.root.iterdir():  # plan scripts + plan JSON at the project root
        if f.is_file() and f.suffix in (".py", ".json") and f.name != "project.json":
            if f.suffix == ".json":
                (dest / f.name).write_text(json.dumps(_walk(json.loads(f.read_text(encoding="utf-8-sig")), fix),
                                                      indent=1), encoding="utf-8")
            else:
                txt = f.read_text(encoding="utf-8")
                if re.search(r"[A-Za-z]:[\\/]", txt):
                    manifest["warnings"].append(f"{f.name} contains an absolute drive path - make it portable")
                shutil.copy2(f, dest / f.name)
    write_json(dest / "bundle.json", manifest)
    for w in manifest["warnings"]:
        log("  ! " + w)
    return dest


def import_bundle(bundle_dir: Path, projects_root: Path | None = None, force: bool = False, log=print) -> Project:
    bundle_dir = Path(bundle_dir)
    man_p = bundle_dir / "bundle.json"
    if not man_p.exists():
        raise P1MError(f"{bundle_dir}: not a p1m bundle (no bundle.json)")
    man = json.loads(man_p.read_text(encoding="utf-8"))
    if man.get("format") != FORMAT:
        raise P1MError(f"unsupported bundle format {man.get('format')}")
    dest = Path(projects_root or PROJECTS_ROOT) / man["project"]
    if dest.exists():
        if not force:
            raise P1MError(f"{dest} exists (use --force to replace it)")
        shutil.rmtree(dest)
    shutil.copytree(bundle_dir, dest)
    for f in [dest / "project.json"] + sorted(dest.glob("*.json")) + sorted((dest / "timelines").glob("*.json")) \
            + sorted((dest / "analysis").glob("*.json")):
        if f.name == "bundle.json" or not f.exists():
            continue
        localize_json(f)
    proj = Project(dest)
    meta = proj.meta
    from .media.probe import probe
    for sid, entry in man["sources"].items():
        fp = dest / entry["file"]
        if not fp.exists():
            raise P1MError(f"footage missing for source {sid}: put it at {fp}")
        if entry.get("sha256") and _sha256(fp) != entry["sha256"]:
            raise P1MError(f"{fp}: checksum mismatch (corrupt transfer)")
        s = meta["sources"][sid]
        s["original"] = s["linked"] = str(fp)
        if entry.get("reencoded") or entry.get("sha256") is None:
            s["fingerprint"] = fingerprint(fp)
            s["probe"] = probe(fp)
        log(f"  source {sid}: {entry['file']}")
    proj.save_meta(meta)
    return proj
