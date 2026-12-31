from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = 1
CONTRACT = 1                    # the payload's `engine` block (docs/RELEASES.md §4)
MANIFEST, LOCK = "release/manifest.json", "release/assets.lock.json"

# What a computer must have. Every edit needs BASE; the rest depends on the look.
BASE = ["ffmpeg", "libraries", "remotion", "speech_model", "owner_sounds"]
MASKS, OUTLINE = "gpu_masks", "person_outline"

SKILL_OF_PLACEMENT = {"every_word": "every-word", "glass": "glass"}
STYLE_SKILL_FALLBACK = "premium-reel"
MASKED_STYLES = {"swiss_split", "gold_dusk"}      # cut the person out whatever the captions are
CAPTION_CODE = ["p1m/recipes/captions.py", "p1m/recipes/caption_system.py"]
EVERY_WORD_CODE = ["p1m/recipes/everyword.py", "p1m/graphics/everyword.py", "p1m/masking/outline.py",
                   "remotion/src/elements/EveryWord.tsx", "remotion/src/elements/WordRays.tsx", "library/fonts/everyword"]
GLASS_CODE = [*EVERY_WORD_CODE, "p1m/recipes/glass.py", "p1m/graphics/glass.py", "p1m/graphics/hologram.py",
              "remotion/src/elements/Hologram.tsx", "remotion/src/holo"]
CODE_OF_PLACEMENT = {"every_word": EVERY_WORD_CODE, "glass": GLASS_CODE}


class Incompatible(RuntimeError):
    """This computer must not make this job. `code` is one word HQ can act on."""

    def __init__(self, code: str, problems: list[str]):
        super().__init__("; ".join(problems))
        self.code, self.problems = code, problems


# ------------------------------------------------------------------------------------------------ fingerprints
def file_sha(f: Path, text: bool = False) -> str:
    """`text`: line endings don't count, so Windows and Linux agree about source files."""
    if text:
        data = f.read_bytes()
        if b"\0" not in data[:8192]:
            data = data.replace(b"\r\n", b"\n")
        return hashlib.sha256(data).hexdigest()
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _version(root: Path, entry: dict, paths: list[str]) -> str:
    """Changes when the option's settings, its code, its rules (skill) or its own files change."""
    h = hashlib.sha256(json.dumps({k: v for k, v in entry.items() if k != "preview"}, sort_keys=True).encode())
    for rel in paths:
        p = root / rel
        if not p.exists():
            raise FileNotFoundError(f"{rel} is missing (needed by '{entry.get('id')}')")
        files = sorted(x for x in p.rglob("*") if x.is_file() and "__pycache__" not in x.parts) if p.is_dir() else [p]
        for f in files:
            h.update(f"{f.relative_to(root).as_posix()}:{file_sha(f, text=True)}\n".encode())
    return h.hexdigest()[:12]


def _tracked_only(root: Path, paths: list[str]) -> list[str]:
    """Skill folders can hold files that never go to GitHub (reference builds): only committed ones count."""
    out = []
    for rel in paths:
        if not (root / rel).is_dir():
            out.append(rel)
            continue
        r = _git(root, "ls-files", "--", rel)
        out += r.splitlines() if r else [rel]
    return out


# ------------------------------------------------------------------------------------------------ git
def _git(root: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-c", f"safe.directory={root.as_posix()}", *args], cwd=root, capture_output=True,
                           text=True, encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


def git_sha(root: Path = ROOT) -> str:
    """The commit this folder holds, read from the folder itself (never from a setting)."""
    return _git(root, "rev-parse", "HEAD") or "unknown"


def git_changes(root: Path = ROOT) -> list[str]:
    """Committed files that were changed here. Extra files (jobs, renders) don't matter."""
    return [ln[3:] for ln in _git(root, "status", "--porcelain", "--untracked-files=no").splitlines()]


def release_id(root: Path = ROOT) -> str | None:
    return _git(root, "describe", "--tags", "--exact-match", "--match", "engine-*", "HEAD") or None


# ------------------------------------------------------------------------------------------------ manifest
def _read(root: Path, rel: str) -> dict:
    return json.loads((root / rel).read_text(encoding="utf-8"))


def build_manifest(root: Path = ROOT) -> dict:
    cat = _read(root, "catalog/options.json")
    skills = root / ".claude" / "skills"

    def skill(name: str | None) -> list[str]:
        return [f".claude/skills/{name}"] if name and (skills / name).is_dir() else []

    def item(entry: dict, paths: list[str], requires: list[str]) -> dict:
        return {"version": _version(root, entry, _tracked_only(root, paths)), "requires": sorted({*BASE, *requires})}

    cs = cat.get("caption_system") or {}
    masks = {p["id"]: bool(p.get("mask")) for p in cs.get("placements", [])}
    masked_captions = {c["id"] for c in cat["captions"] if "mask" in (c.get("cost_note") or "").lower() and c["id"] != "custom"}
    placements = {}
    for p in cs.get("placements", []):
        own = CODE_OF_PLACEMENT.get(p["id"], [])             # its own words, laid out around the person's outline
        placements[p["id"]] = item(p, [*CAPTION_CODE, *own,
                                       *skill(SKILL_OF_PLACEMENT.get(p["id"]))],
                                   [*([MASKS] if masks[p["id"]] else []), *([OUTLINE] if own else [])])
    out = {
        "schema": SCHEMA, "contract": CONTRACT, "catalog_version": cat.get("version"),
        # a style's own look; its default captions add their needs through `captions`
        "styles": {s["id"]: item(s, [f"p1m/recipes/styles/{s['id']}.py", *skill(s.get("skill") or STYLE_SKILL_FALLBACK)],
                                   [MASKS] if s["id"] in MASKED_STYLES else [])
                   for s in cat["styles"]},
        "captions": {c["id"]: item(c, CAPTION_CODE, [MASKS] if c["id"] in masked_captions else []) for c in cat["captions"]},
        "placements": placements,
        "effects": {e["id"]: item(e, ["p1m/recipes/effects.py"], []) for e in cat["effects"]},
        "text_animations": sorted((cs.get("animations") or {}).get("ids") or []),
        "captions_default": {s["id"]: s.get("captions_default") for s in cat["styles"]},
        "assets": hashlib.sha256((root / LOCK).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12],
        "libraries": file_sha(root / "scripts/constraints.txt", text=True)[:12],
        "remotion": file_sha(root / "remotion/package-lock.json", text=True)[:12],
        "rules": {n: _version(root, {"id": n}, _tracked_only(root, [f".claude/skills/{n}"]))
                  for n in ("phase1media-master", "p1m-cloud-job", "phase1media-editor", "p1m-sound", "p1m-motion")},
    }
    return out


def dump(d: dict) -> str:
    return json.dumps(d, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def load_manifest(root: Path = ROOT) -> dict:
    return _read(root, MANIFEST)


def manifest_digest(manifest: dict) -> str:
    return hashlib.sha256(dump(manifest).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ private files
def lock(root: Path = ROOT) -> dict:
    return _read(root, LOCK)


def stored(store: Path, sha: str) -> Path:
    """Private files are kept under their checksum, so a newer file never replaces the one a release was tested with."""
    return store / "by-sha" / sha


def install_assets(store: Path, root: Path = ROOT) -> dict:
    """Private store -> this copy's library, each file checked. Returns {installed, missing, wrong}."""
    res: dict = {"installed": 0, "missing": [], "wrong": []}
    for a in lock(root)["assets"]:
        dest, src = root / a["path"], stored(store, a["sha256"])
        if dest.is_file() and file_sha(dest) == a["sha256"]:
            res["installed"] += 1
            continue
        if not src.is_file():
            res["missing"].append(a["path"])
            continue
        if file_sha(src) != a["sha256"]:
            res["wrong"].append(a["path"])
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
        res["installed"] += 1
    return res


def push_assets(store: Path, root: Path = ROOT, files: Path | None = None) -> dict:
    """The library here (or in the folder `files`) -> the private store. Never overwrites: a name is the file's own checksum."""
    res: dict = {"added": 0, "kept": 0, "missing": []}
    for a in lock(root)["assets"]:
        src, dest = (files or root) / a["path"], stored(store, a["sha256"])
        if dest.is_file():
            res["kept"] += 1
        elif not src.is_file() or file_sha(src) != a["sha256"]:
            res["missing"].append(a["path"])
        else:
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_name(dest.name + ".part")
            shutil.copyfile(src, tmp)
            os.replace(tmp, dest)
            res["added"] += 1
    return res


# ------------------------------------------------------------------------------------------------ what works here
def _files_ok(root: Path, entries: list[dict], deep: bool) -> list[str]:
    bad = []
    for e in entries:
        f = root / e["path"]
        if not f.is_file():
            bad.append(f"{e['path']} is missing")
        elif f.stat().st_size != e["size"] or (deep and file_sha(f) != e["sha256"]):
            bad.append(f"{e['path']} is not the approved file")
    return bad


def _cuda() -> int:
    from ..env.gpu import cuda_device_count
    return cuda_device_count()


def _pins(root: Path) -> list[str]:
    r = subprocess.run([sys.executable, str(root / "scripts" / "pin_versions.py"), "--check"], cwd=root,
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [] if r.returncode == 0 else (r.stdout or r.stderr).strip().splitlines()


def private_sounds_missing(root: Path = ROOT) -> list[str]:
    return _files_ok(root, [a for a in lock(root)["assets"] if a["feature"] == "owner_sounds"], True)


def _remotion_loads(root: Path) -> list[str]:
    """The right version number is not enough: the renderer has to load from this folder (about a second)."""
    try:
        r = subprocess.run(["node", "--input-type=module", "-e",
                            "await import('@remotion/bundler'); await import('@remotion/renderer'); process.exit(0)"],
                           cwd=root / "remotion", capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return [f"the renderer does not load: {type(e).__name__}"]
    return [f"the renderer does not load: {why(r.stderr, 160)}"] if r.returncode else []


def why(text: str, size: int = 400) -> str:
    """The line that says what went wrong, not the end of a stack trace."""
    rows = [x.strip() for x in text.splitlines()]
    lines = [x for x in rows if re.match(r"\w*(Error|Exception)\b", x)] or \
            [x for x in rows if re.search(r"error|cannot find|not found|failed", x, re.I) and not x.startswith("at ")]
    return (lines[0] if lines else text.strip()[-size:])[:size]


def probe(root: Path = ROOT, deep: bool = False) -> dict[str, list[str]]:
    """capability -> why it does NOT work here ([] = it works)."""
    lk = lock(root)
    models = {f: [m for m in lk["models"] if m["feature"] == f] for f in ("speech_model", MASKS, OUTLINE)}
    pins = _pins(root)
    want = _read(root, "remotion/package-lock.json")["packages"]["node_modules/remotion"]["version"]
    try:
        have = _read(root, "remotion/node_modules/remotion/package.json")["version"]
    except (OSError, ValueError):
        have = None
    gpu = [] if _cuda() else ["no graphics card for the masks: they would be made with the small model"]
    return {
        "ffmpeg": [p for p in pins if p.startswith("ffmpeg")],
        "libraries": [p for p in pins if not p.startswith("ffmpeg")],
        "remotion": _remotion_loads(root) if have == want else
                    [f"remotion {want} is needed, here: {have or 'not installed'}"],
        # sounds are small and are what drifted before: always checked in full
        "owner_sounds": private_sounds_missing(root),
        "speech_model": _files_ok(root, models["speech_model"], deep),
        MASKS: gpu + _files_ok(root, models[MASKS], deep),
        OUTLINE: gpu + _files_ok(root, models[OUTLINE], deep),
    }


def check(root: Path = ROOT, *, deep: bool = False, expect: str | None = None) -> dict:
    """What this copy is and what it can make: the version report every computer sends to HQ."""
    sha, problems = git_sha(root), []
    if expect and sha != expect:
        problems.append(f"runs {sha[:7]}, but {expect[:7]} was asked for")
    if changed := git_changes(root):
        problems.append(f"{len(changed)} file(s) differ from the commit: {', '.join(changed[:5])}")
    try:
        man = load_manifest(root)
        if build_manifest(root) != man:
            problems.append("release/manifest.json does not describe this code")
    except (OSError, ValueError, KeyError) as e:
        return {"sha": sha, "ok": False, "problems": [*problems, f"no usable manifest: {e}"], "supports": {}, "at": _now()}
    caps = probe(root, deep)
    problems += [p for c in BASE for p in caps[c]]
    good = {c for c, bad in caps.items() if not bad}
    supports = {g: {k: v["version"] for k, v in man[g].items() if set(v["requires"]) <= good}
                for g in ("styles", "captions", "placements", "effects")}
    return {"contract": CONTRACT, "sha": sha, "release": release_id(root), "manifest": manifest_digest(man),
            "ok": not problems, "problems": problems, "capabilities": sorted(good),
            "limits": {c: bad for c, bad in caps.items() if bad}, "supports": supports,
            "text_animations": len(man["text_animations"]), "deep": deep, "host": platform.system().lower(),
            "runner": os.environ.get("P1M_RUNNER") or ("pc" if os.name == "nt" else "cloud"), "at": _now()}


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ------------------------------------------------------------------------------------------------ jobs
def _picks(selection: dict, manifest: dict) -> dict[str, list[str]]:
    style = selection.get("style")
    if isinstance(style, dict):
        style = style.get("preset") or style.get("id")
    captions = selection.get("captions") or manifest["captions_default"].get(style)
    opts = selection.get("caption_options") or {}
    placement = opts.get("placement") if captions == "custom" else None
    out = {"styles": [style] if style else [], "captions": [captions] if captions else [],
           "placements": [placement] if placement else [], "effects": list(selection.get("effects") or [])}
    return out


def block_for(selection: dict, manifest: dict, sha: str, release: str | None = None) -> dict:
    """The payload's `engine` block, as HQ builds it (used by tests and the smoke test)."""
    picks = _picks(selection, manifest)
    styles = {g: {i: manifest[g][i]["version"] for i in ids} for g, ids in picks.items()}
    needs = {r for g, ids in picks.items() for i in ids for r in manifest[g][i]["requires"]}
    return {"contract": CONTRACT, "sha": sha, "release": release, "manifest": manifest_digest(manifest),
            "options": styles, "requires": sorted(needs)}


def check_job(payload: dict, root: Path = ROOT, report: dict | None = None) -> dict | None:
    """Raise Incompatible unless this copy is exactly the version the job was sent for and can make its look here.
    Jobs from before releases (no `engine` block) return None and run as they always did."""
    eng = payload.get("engine")
    if eng is None:
        return None
    sha = str(eng.get("sha") or "") if isinstance(eng, dict) else ""
    if not re.fullmatch(r"[0-9a-f]{40}", sha) or eng.get("contract") != CONTRACT:
        raise Incompatible("bad_contract", ["the job's engine version can't be read by this engine"])
    rep = report or check(root)
    if rep["sha"] != sha:
        raise Incompatible("wrong_version", [f"this computer runs {rep['sha'][:7]}, the job was sent for {sha[:7]}"])
    if rep.get("manifest") != eng.get("manifest"):
        raise Incompatible("wrong_version", ["the list of styles is not the one the job was sent for"])
    if not rep["ok"]:
        raise Incompatible("unhealthy", rep["problems"])
    if payload.get("job") == "manual_edit":        # replays saved steps: no look to pick
        return rep
    man = load_manifest(root)
    picks, bad = _picks(payload.get("selection") or {}, man), []
    for g, ids in picks.items():
        for i in ids:
            if i not in man[g]:
                bad.append(f"{g[:-1]} '{i}' is not in this version")
            elif (eng.get("options") or {}).get(g, {}).get(i, man[g][i]["version"]) != man[g][i]["version"]:
                bad.append(f"{g[:-1]} '{i}' has another version here")
    moves = (payload.get("selection") or {}).get("caption_options") or {}
    bad += [f"text animation '{a}' is not in this version" for a in moves.get("animations") or []
            if a not in man["text_animations"]]
    if bad:
        raise Incompatible("unknown_style", bad)
    for g, ids in picks.items():
        bad += [f"{g[:-1]} '{i}' can't be made on this computer" for i in ids if i not in rep["supports"][g]]
    if bad:
        why = [w for ws in rep["limits"].values() for w in ws]
        raise Incompatible("missing_capability", [*bad, *why])
    return rep
