"""Put one engine release on Modal, prove it works there, and tell HQ about it. It never changes what clients use: a release
gets an app of its own, and the owner makes it active in HQ (Editor > Settings > Engine).

    python cloud/modal/release.py stage    [--clip <private test clip>]   deploy + check + test videos
    python cloud/modal/release.py check                                   check again (about a cent)
    python cloud/modal/release.py register [--previews <catalog folder>]  hand the results to HQ (engine Python, not the Modal one)

Uses the commit that is checked out here; it must be clean and on GitHub. Needs the Modal tool (deploy.ps1 installs it) signed
in, or MODAL_TOKEN_ID / MODAL_TOKEN_SECRET in the environment (GitHub Actions)."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from p1m.release import core  # noqa: E402 - standard library only

OUT = Path(os.environ.get("P1M_TMP") or ROOT / ".tmp") / "releases"


def git(*a: str) -> str:
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def modal(*a: str, sha: str = "") -> str:
    env = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "MSYS_NO_PATHCONV": "1"}
    if sha:
        env["P1M_RELEASE_SHA"] = sha
    r = subprocess.run([sys.executable, "-m", "modal", *a], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode:
        raise SystemExit(f"modal {a[0]} failed:\n{(r.stdout + r.stderr)[-2500:]}")
    return r.stdout


def ready_commit() -> str:
    """The commit here, if it is something that can be released."""
    sha = git("rev-parse", "HEAD")
    if core.git_changes(ROOT):
        raise SystemExit("Commit your changes first: a release is exactly one commit.")
    git("fetch", "-q", "origin")
    if not git("branch", "-r", "--contains", sha):
        raise SystemExit("This commit isn't on GitHub yet. Push it first.")
    if core.build_manifest(ROOT) != core.load_manifest(ROOT):
        raise SystemExit("release/manifest.json is out of date: run `p1m release manifest --write` and commit it.")
    return sha


def names(listing: str) -> set[str]:
    """File names in Modal's own list. Its tool has written both `Filename` and `filename`."""
    return {Path({k.lower(): v for k, v in x.items()}["filename"]).name for x in json.loads(listing)}


def push_private_files() -> None:
    """New private files only, each under its checksum: what an older release uses is never replaced."""
    try:
        have = names(modal("volume", "ls", "p1m-assets", "/by-sha", "--json"))
    except SystemExit:
        have = set()
    for a in core.lock(ROOT)["assets"]:
        if a["sha256"] in have:
            continue
        f = ROOT / a["path"]
        if not f.is_file() or core.file_sha(f) != a["sha256"]:
            raise SystemExit(f"{a['path']} is needed on Modal but isn't here: run this once on the studio PC.")
        modal("volume", "put", "p1m-assets", str(f), f"/by-sha/{a['sha256']}")
        print(f"  private file added: {a['path']}")


def call(sha: str, name: str, *args):
    import modal as m
    return m.Function.from_name(f"phase1media-edits-{sha[:7]}", name).remote(*args)


def record(sha: str, **kw) -> dict:
    f = OUT / sha[:12] / "release.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    d = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    d.update(sha=sha, release=core.release_id(ROOT), **kw)
    f.write_text(json.dumps(d, indent=1), encoding="utf-8")
    return d


def check(sha: str) -> dict:
    rep = call(sha, "health")
    record(sha, check=rep)
    print(f"  Modal runs {str(rep.get('sha'))[:7]}: {'ok' if rep.get('ok') else 'NOT ok'}", *rep.get("problems", []), sep="\n    ")
    d = record(sha)
    if not d.get("smoke"):                               # made by GitHub Actions: Modal kept the results
        import modal as m
        smoke = m.Dict.from_name("p1m-release-checks", create_if_missing=True).get(f"smoke:{sha}")
        if smoke:
            record(sha, smoke=smoke)
            print("  test videos made earlier:", "ok" if smoke.get("ok") else "NOT ok")
    if not rep.get("ok") or rep.get("sha") != sha:
        raise SystemExit("The release did not pass its check on Modal. Nothing changed for clients.")
    return rep


def stage(clip: Path | None, only: str) -> None:
    sha = ready_commit()
    print(f"  {sha[:7]}: private files, then the app phase1media-edits-{sha[:7]}")
    push_private_files()
    t = time.time()
    out = modal("deploy", "cloud/modal/app.py", sha=sha)
    urls = [w.rstrip(".") for w in out.replace("\n", " ").split() if "p1m-start-edit" in w and w.startswith("https://")]
    record(sha, app=f"phase1media-edits-{sha[:7]}", url=urls[0] if urls else None, deployed_at=int(time.time()),
           deploy_seconds=round(time.time() - t))
    check(sha)
    if clip is None:
        print("  no test clip given: the release stays 'not tested' and HQ won't offer it")
        return
    res = call(sha, "smoke", None if str(clip) == "volume" else clip.read_bytes(), only)
    d = OUT / sha[:12]
    for name, data in res["files"].items():
        (d / name).write_bytes(data)
    print(res["log"].strip()[-1500:])
    smoke = json.loads(res["files"].get("smoke.json") or b"{}")
    record(sha, smoke=smoke)
    print(f"  test videos: {d}")
    if not smoke.get("ok"):
        raise SystemExit("The test videos did not pass. Nothing changed for clients.")
    if only:
        print("  only some test videos were made: HQ takes a release with all of them")


def register(previews: Path) -> None:
    """HQ stores it as 'tested', never as active. Its style list goes along and is only shown once the release is active."""
    from p1m.jobs import catalog_sync
    sha = git("rev-parse", "HEAD")
    d = json.loads((OUT / sha[:12] / "release.json").read_text(encoding="utf-8"))
    base, token = os.environ["P1M_APP_URL"].rstrip("/"), os.environ["P1M_WORKER_TOKEN"]
    machine = os.environ.get("P1M_WORKER_MACHINE", "studio-pc")
    options = json.loads((ROOT / "catalog" / "options.json").read_text(encoding="utf-8"))
    catalog_sync.publish({"P1M_APP_URL": base, "P1M_WORKER_TOKEN": token, "P1M_WORKER_MACHINE": machine}, root=previews,
                         options=options, commit=False)
    body = {"machine_id": machine, "sha": sha, "release": d.get("release"), "catalog": options, "manifest": core.load_manifest(ROOT),
            "manifest_digest": core.manifest_digest(core.load_manifest(ROOT)), "check": d["check"], "smoke": d.get("smoke"),
            "summary": git("log", "-1", "--format=%s")[:300]}
    req = urllib.request.Request(f"{base}/api/public/engine-release", data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json",
                                          "User-Agent": "p1m-engine/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print("  HQ:", r.read().decode()[:300])
    except urllib.error.HTTPError as e:
        raise SystemExit(f"HQ refused the release (HTTP {e.code}): {e.read().decode()[:300]}") from None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["stage", "check", "register"])
    ap.add_argument("--clip", type=Path, help='a private clip, or "volume" for the one kept on Modal (/smoke/clip.mp4)')
    ap.add_argument("--only", default="")
    ap.add_argument("--previews", type=Path, default=ROOT / "catalog", help="folder that holds previews/ (not in git)")
    o = ap.parse_args()
    if o.cmd == "stage":
        stage(o.clip, o.only)
    elif o.cmd == "check":
        check(git("rev-parse", "HEAD"))
    else:
        register(o.previews)
