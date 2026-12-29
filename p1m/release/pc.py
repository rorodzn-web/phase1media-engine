"""The studio PC's copy that renders jobs: apart from the folder where the engine is being developed.

    engine-runtime/
      repo.git/              its own clone of GitHub
      assets/by-sha/         private sounds and fonts, by checksum
      envs/<key>/            Python libraries, one folder per pinned list      node/<key>/node_modules/  same for Remotion
      releases/<sha12>/      one folder per release; never changed once `.ready` is written
      current.json           which release new jobs use; replaced in one step, only after the new one passed its check
      runtime.json           {"data": <folder with projects/, jobs/, models/>, "repo": <url>}

The development folder is only read (projects, jobs and models are shared data in it). Nothing there is reset, stashed or
overwritten, and a running edit keeps the release it started with."""
from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import core

SHARED = ("projects", "jobs", "models", "library/music")      # data, not code


class SyncError(RuntimeError):
    pass


def home_dir(given: Path | None = None) -> Path:
    if given or os.environ.get("P1M_RUNTIME_HOME"):
        return Path(given or os.environ["P1M_RUNTIME_HOME"])
    return core.ROOT.parent / "engine-runtime"


def _run(*cmd: str, cwd: Path | None = None, env: dict | None = None, ok: tuple[int, ...] = (0,)) -> str:
    r = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode not in ok:
        raise SyncError(f"{Path(str(cmd[0])).name} {cmd[1] if len(cmd) > 1 else ''}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout.strip()


def read_json(f: Path) -> dict:
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_json(f: Path, d: dict) -> None:
    """Whole or not at all: a reader never sees half a file."""
    tmp = f.with_name(f.name + ".part")
    tmp.write_text(json.dumps(d, indent=1), encoding="utf-8")
    os.replace(tmp, f)


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def current(home: Path) -> dict:
    return read_json(home / "current.json")


def release_dir(home: Path, sha: str) -> Path | None:
    """The folder of an installed release that passed its check, else None."""
    d = home / "releases" / sha[:12]
    return d if read_json(d / ".ready").get("sha") == sha else None


def python_of(rel: Path) -> Path:
    return rel / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def env_of(home: Path, rel: Path, base: dict[str, str] | None = None) -> dict[str, str]:
    """PYTHONPATH makes every `p1m` command started from a job use this release's code, whatever else is installed."""
    base = dict(os.environ if base is None else base)
    scripts = python_of(rel).parent
    base.update({"PYTHONPATH": str(rel), "VIRTUAL_ENV": str(rel / ".venv"), "P1M_RUNTIME_HOME": str(home),
                 "PATH": f"{scripts}{os.pathsep}{base.get('PATH', '')}", "P1M_TMP": str(home / ".tmp"),
                 "P1M_WORKER_ENV": str(Path(read_json(home / "runtime.json").get("data", rel)) / ".env.worker")})
    return base


def link(dest: Path, target: Path) -> None:
    """A folder link (a junction on Windows: no admin rights needed)."""
    if dest.exists() or dest.is_symlink():
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        _run("cmd", "/c", "mklink", "/J", str(dest), str(target))
    else:
        dest.symlink_to(target, target_is_directory=True)


def copy_tree(src: Path, dest: Path) -> None:
    """Copy next to the final name first, so a copy that was cut off is never used."""
    part = dest.with_name(dest.name + ".part")
    part.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        _run("robocopy", str(src), str(part), "/MIR", "/MT:8", "/NFL", "/NDL", "/NJH", "/NJS", "/NP", "/XD", "__pycache__",
             "/R:2", "/W:2", ok=tuple(range(8)))
    else:
        shutil.copytree(src, part, dirs_exist_ok=True, symlinks=True)
    os.replace(part, dest)


COMMANDS = """import sys, importlib.metadata as m
from pathlib import Path
from pip._vendor.distlib.scripts import ScriptMaker
bin = Path(sys.executable).parent
s = ScriptMaker(None, str(bin)); s.executable = sys.executable; s.variants = {''}; s.clobber = True
for e in {(e.name, e.value) for e in m.entry_points(group='console_scripts') if e.name != 'p1m'}: s.make(f'{e[0]} = {e[1]}')
s.make('p1m = p1m.cli:run')
"""


def _python_env(home: Path, rel: Path, data: Path, log) -> Path:
    key = core.file_sha(rel / "scripts/constraints.txt", text=True)[:12]
    env = home / "envs" / key
    if env.is_dir():
        return env
    src = data / ".venv"
    py = src / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    r = subprocess.run([str(py), str(rel / "scripts/pin_versions.py"), "--check"], capture_output=True, text=True)
    if r.returncode:
        raise SyncError("this release needs other library versions than this PC has: " + r.stdout.strip()[:300])
    log("  copying the Python libraries (once per library list)")
    env.parent.mkdir(parents=True, exist_ok=True)
    copy_tree(src, env)
    site = next(p for p in (env / "Lib" / "site-packages", *env.glob("lib/python3*/site-packages")) if p.is_dir())
    for f in site.glob("*phase1media*"):          # the copy must not point back at the development folder
        if "editable" in f.name or f.name.endswith(".dist-info"):
            shutil.rmtree(f) if f.is_dir() else f.unlink()
    new = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    _run(new, "-c", COMMANDS)
    return env


def _node_env(home: Path, rel: Path, data: Path, log) -> Path:
    key = core.file_sha(rel / "remotion/package-lock.json", text=True)[:12]
    node = home / "node" / key / "node_modules"       # packages only find each other in a folder with this name
    if node.is_dir():
        return node
    if core.file_sha(data / "remotion/package-lock.json", text=True)[:12] != key:
        raise SyncError("this release needs other Remotion packages than this PC has")
    log("  copying the Remotion packages (once per package list)")
    node.parent.mkdir(parents=True, exist_ok=True)
    copy_tree(data / "remotion/node_modules", node)
    return node


def _checkout(home: Path, repo_url: str, sha: str) -> Path:
    repo = home / "repo.git"
    if not (repo / "HEAD").exists():
        _run("git", "init", "-q", "--bare", str(repo))
        _run("git", "remote", "add", "origin", repo_url, cwd=repo)
        _run("git", "config", "core.autocrlf", "false", cwd=repo)
        _run("git", "config", "core.longpaths", "true", cwd=repo)
    _run("git", "fetch", "-q", "--tags", "origin", "+refs/heads/*:refs/remotes/origin/*", cwd=repo)
    try:
        _run("git", "cat-file", "-e", f"{sha}^{{commit}}", cwd=repo)
    except SyncError:
        raise SyncError(f"{sha[:7]} is not on GitHub") from None
    d = home / "releases" / sha[:12]
    if not (d / ".git").exists():
        if d.exists() and any(d.iterdir()):
            raise SyncError(f"{d} is in the way: it isn't a release folder")
        d.parent.mkdir(parents=True, exist_ok=True)
        _run("git", "worktree", "prune", cwd=repo)
        _run("git", "worktree", "add", "-q", "--detach", str(d), sha, cwd=repo)
    return d


def _share(rel: Path, data: Path) -> None:
    for name in SHARED:
        dest = rel / name
        (data / name).mkdir(parents=True, exist_ok=True)
        keep = dest / ".gitkeep"
        if dest.is_dir() and not dest.is_symlink() and [p.name for p in dest.iterdir()] == [".gitkeep"] \
                and Path(os.path.realpath(dest)) == dest.resolve() and not _is_link(dest):
            _run("git", "update-index", "--skip-worktree", f"{name}/.gitkeep", cwd=rel)
            keep.unlink()
            dest.rmdir()
        link(dest, data / name)


def _is_link(p: Path) -> bool:
    return p.is_symlink() or (os.name == "nt" and p.exists() and os.path.normcase(os.path.realpath(p)) !=
                              os.path.normcase(os.path.abspath(p)))


def sync(sha: str, home: Path | None = None, log=print, activate: bool = True) -> Path:
    """Install a release beside the running one, check it, and only then make it the one new jobs use."""
    home = home_dir(home)
    conf = read_json(home / "runtime.json")
    if not conf.get("data") or not conf.get("repo"):
        raise SyncError(f"{home} is not set up (scripts/setup_runtime.ps1)")
    if len(sha) != 40:
        raise SyncError("the full 40-character commit is needed")
    data = Path(conf["data"])
    rel = release_dir(home, sha)
    if rel is None:
        rel = _checkout(home, conf["repo"], sha)
        _share(rel, data)
        link(rel / ".venv", _python_env(home, rel, data, log))
        link(rel / "remotion" / "node_modules", _node_env(home, rel, data, log))
        core.push_assets(home / "assets", rel, files=data)       # a file this release added, if it is the approved one
        got = core.install_assets(home / "assets", rel)
        if got["missing"] or got["wrong"]:
            raise SyncError("private files are not in this PC's store: " + ", ".join(got["missing"] + got["wrong"]))
    rep = health(home, rel, sha, deep=True)
    if not rep.get("ok"):
        raise SyncError("the release did not pass its check here: " + "; ".join(rep.get("problems") or ["no answer"])[:400])
    write_json(rel / ".ready", {"sha": sha, "at": _now(), "check": rep})
    if activate:
        now = current(home)
        if now.get("sha") != sha:
            write_json(home / "current.json", {"sha": sha, "at": _now(), "previous": now.get("sha")})
    return rel


def health(home: Path, rel: Path, sha: str, deep: bool = False) -> dict:
    r = subprocess.run([str(python_of(rel)), "-m", "p1m.release", "check", "--json", "--expect", sha,
                        *(["--deep"] if deep else [])], cwd=rel, env=env_of(home, rel), capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (IndexError, ValueError):
        return {"ok": False, "problems": [(r.stderr or "the check did not run").strip()[-300:]]}


def installed(home: Path) -> list[str]:
    return [r["sha"] for d in sorted((home / "releases").glob("*")) if (r := read_json(d / ".ready")).get("sha")]


# ------------------------------------------------------------------------------------------------ launcher
UPDATE = 75           # the worker's exit code for "a new release is active: start me again"


def launch(home: Path, *, start=subprocess.call, sleep=None, log=print, rounds: int | None = None) -> None:
    """Keeps the worker of the active release running. A new release whose worker can't start is taken back."""
    import time
    sleep = sleep or time.sleep
    quick = 0
    while rounds is None or rounds > 0:
        rounds = None if rounds is None else rounds - 1
        cur = current(home)
        rel = release_dir(home, cur.get("sha") or "x" * 12)
        if rel is None:
            log("[runtime] no checked release is installed: run scripts/setup_runtime.ps1")
            sleep(60)
            continue
        t0 = time.monotonic()
        code = start([str(python_of(rel)), "-m", "p1m.cli", "worker"], cwd=rel, env=env_of(home, rel))
        if code == UPDATE:
            quick = 0
            continue
        quick = quick + 1 if time.monotonic() - t0 < 60 else 0
        log(f"[runtime] worker of {cur['sha'][:7]} ended with code {code}")
        if quick >= 3 and cur.get("previous") and release_dir(home, cur["previous"]):
            write_json(home / "current.json", {"sha": cur["previous"], "at": _now(), "failed": cur["sha"]})
            log(f"[runtime] back to {cur['previous'][:7]}: {cur['sha'][:7]} doesn't start")
            quick = 0
        sleep(10)


if __name__ == "__main__":
    launch(home_dir(Path(sys.argv[1]) if len(sys.argv) > 1 else None))
