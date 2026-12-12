"""p1m sync: projects round-trip through the vault between two machines (two project roots), portable paths,
conflict detection, footage safety, the index, and the real Worker (miniflare) incl. multipart uploads."""
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from p1m.project import ENGINE_ROOT, Project
from p1m.storage import sync as S
from p1m.storage import vault as V
from p1m.storage.vault import DirBackend, VaultBackend


def _make_project(tmp: Path) -> tuple[Project, Path]:
    """Machine A: a project whose footage is a symlink to an original elsewhere (as `p1m ingest` makes it)."""
    orig_dir = tmp / "camera_card"
    orig_dir.mkdir()
    original = orig_dir / "IMG_1.MOV"
    original.write_bytes(os.urandom(300_000))
    proj = Project.create("2026-12_acme_holiday", root=tmp / "A")
    link = proj.root / "footage" / "IMG_1.MOV"
    link.symlink_to(original)
    meta = proj.meta
    meta["sources"] = {"img1": {"original": str(original), "linked": str(link), "proxy": "proxies/img1.mp4",
                                "fingerprint": "x", "probe": {"duration": 12.5}}}
    proj.save_meta(meta)
    (proj.root / "proxies" / "img1.mp4").write_bytes(os.urandom(50_000))
    tl = {"project": proj.root.name, "version": 1,
          "sources": {"img1": {"path": str(link), "proxy": str(proj.root / "proxies" / "img1.mp4")}},
          "sfx": [{"path": str(ENGINE_ROOT / "library" / "sfx" / "tap.wav")}]}
    (proj.root / "timelines" / "v0001.json").write_text(json.dumps(tl), encoding="utf-8")
    (proj.root / "analysis" / "img1.report.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    (proj.root / "make_plan.py").write_text("print('plan')\n", encoding="utf-8")
    (proj.root / "exports" / "final.mp4").write_bytes(os.urandom(80_000))
    (proj.root / "masks" / "m.npz").write_bytes(b"mask")          # never synced
    (proj.root / "frames" / "f.jpg").write_bytes(b"frame")         # never synced
    return proj, original


def _q(*a, **k):
    return S.push(*a, log=lambda m: None, **k)


def _p(*a, **k):
    return S.pull(*a, log=lambda m: None, **k)


def test_push_pull_roundtrip_is_portable_and_in_sync(tmp_path):
    be = DirBackend(tmp_path / "vault")
    proj, original = _make_project(tmp_path)
    res = _q(proj, be)
    man = res["manifest"]
    assert "footage/IMG_1.MOV" in man["files"] and "timelines/v0001.json" in man["files"]
    assert not any(k.startswith(("masks/", "frames/", "cache/")) for k in man["files"])
    # portable JSON in the vault: no machine paths
    blob = (tmp_path / "vault" / "projects" / proj.root.name / "files" / "timelines" / "v0001.json").read_text()
    assert str(tmp_path) not in blob and "${P1M_ENGINE}/library/sfx/tap.wav" in blob and '"footage/IMG_1.MOV"' in blob
    idx = json.loads((tmp_path / "vault" / "index.json").read_bytes())
    assert idx["projects"][proj.root.name]["sources"] == 1
    assert idx["projects"][proj.root.name]["latest_export"] == "final.mp4"
    assert "2026-12_acme_holiday" in (tmp_path / "vault" / "INDEX.md").read_text()

    # machine B pulls it
    r = _p(proj.root.name, be, tmp_path / "B")
    b = Project(r["root"])
    src = b.meta["sources"]["img1"]
    assert Path(src["original"]) == (b.root / "footage" / "IMG_1.MOV").resolve()
    assert Path(src["original"]).read_bytes() == original.read_bytes()
    tl = json.loads((b.root / "timelines" / "v0001.json").read_text())
    assert tl["sources"]["img1"]["path"] == "footage/IMG_1.MOV"
    assert tl["sfx"][0]["path"] == str(ENGINE_ROOT / "library" / "sfx" / "tap.wav").replace("\\", "/")
    assert (b.root / "make_plan.py").read_text() == "print('plan')\n"
    assert not (b.root / "masks" / "m.npz").exists()
    # both sides report in sync, and pushing again uploads nothing
    assert S.status(proj, be)["files"] == {}
    assert S.status(b, be)["files"] == {}
    assert _q(b, be)["uploaded"] == 0
    assert _q(proj, be)["uploaded"] == 0


def test_edits_flow_both_ways_and_conflicts_are_caught(tmp_path):
    be = DirBackend(tmp_path / "vault")
    a, original = _make_project(tmp_path)
    _q(a, be)
    b = Project(_p(a.root.name, be, tmp_path / "B")["root"])
    # B makes a new version and pushes; A pulls it
    (b.root / "timelines" / "v0002.json").write_text(json.dumps({"project": "x", "version": 2}), encoding="utf-8")
    assert _q(b, be)["uploaded"] == 1
    assert S.status(a, be)["files"] == {"timelines/v0002.json": "remote-only"}
    assert _p(a.root.name, be, tmp_path / "A")["downloaded"] == 1
    assert (a.root / "timelines" / "v0002.json").exists()
    # a local-only edit survives a pull
    (a.root / "make_plan.py").write_text("print('A')\n", encoding="utf-8")
    assert S.status(a, be)["files"] == {"make_plan.py": "local-newer"}
    r = _p(a.root.name, be, tmp_path / "A")
    assert r["plan"].local_only_changes == ["make_plan.py"]
    assert (a.root / "make_plan.py").read_text() == "print('A')\n"
    # both sides change the same file -> conflict on push and pull, nothing clobbered
    (b.root / "make_plan.py").write_text("print('B')\n", encoding="utf-8")
    _q(b, be)
    assert S.status(a, be)["files"]["make_plan.py"] == "conflict"
    res = _q(a, be)
    assert res["plan"].conflicts == ["make_plan.py"]
    blob = tmp_path / "vault" / "projects" / a.root.name / "files" / "make_plan.py"
    assert blob.read_text() == "print('B')\n"
    assert _p(a.root.name, be, tmp_path / "A")["plan"].conflicts == ["make_plan.py"]
    assert (a.root / "make_plan.py").read_text() == "print('A')\n"
    _p(a.root.name, be, tmp_path / "A", force=True)
    assert (a.root / "make_plan.py").read_text() == "print('B')\n"
    # the original footage was never touched, and A's footage is still the symlink
    assert (a.root / "footage" / "IMG_1.MOV").is_symlink()
    assert original.read_bytes() == (b.root / "footage" / "IMG_1.MOV").read_bytes()


def test_footage_is_never_replaced_and_media_is_never_dropped(tmp_path):
    be = DirBackend(tmp_path / "vault")
    a, original = _make_project(tmp_path)
    _q(a, be)
    # B pulls without footage, then pushes: the vault keeps the footage entry
    b = Project(_p(a.root.name, be, tmp_path / "B", opt=S.Options(footage=False))["root"])
    assert not (b.root / "footage" / "IMG_1.MOV").exists()
    man = _q(b, be)["manifest"]
    assert "footage/IMG_1.MOV" in man["files"]
    # a different file under the same footage name on B is a conflict, never an overwrite
    (b.root / "footage" / "IMG_1.MOV").write_bytes(b"other camera")
    r = _p(a.root.name, be, tmp_path / "B", force=True)
    assert r["plan"].conflicts == ["footage/IMG_1.MOV"]
    assert (b.root / "footage" / "IMG_1.MOV").read_bytes() == b"other camera"
    before = original.read_bytes()
    _p(a.root.name, be, tmp_path / "A", force=True)
    assert original.read_bytes() == before


def test_hash_cache_skips_rehashing_big_files(tmp_path, monkeypatch):
    be = DirBackend(tmp_path / "vault")
    a, _ = _make_project(tmp_path)
    _q(a, be)
    calls = []
    real = S.sha256_file
    monkeypatch.setattr(S, "sha256_file", lambda p: calls.append(p) or real(p))
    assert _q(a, be)["uploaded"] == 0
    assert calls == []


def test_dry_run_sends_nothing(tmp_path):
    be = DirBackend(tmp_path / "vault")
    a, _ = _make_project(tmp_path)
    res = _q(a, be, dry_run=True)
    assert res["plan"].upload and not (tmp_path / "vault" / "projects").exists()


# --------------------------------------------------------------------------- the real Worker, emulated by miniflare
VAULT_DIR = ENGINE_ROOT / "cloud" / "vault"


@pytest.fixture(scope="module")
def worker():
    if not shutil.which("node") or not (VAULT_DIR / "node_modules" / "miniflare").exists():
        pytest.skip("miniflare not installed (cd cloud/vault && npm install)")
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    env = {k: v for k, v in os.environ.items() if "proxy" not in k.lower()}
    proc = subprocess.Popen(["node", "dev_server.mjs", str(port), "test-token"], cwd=VAULT_DIR, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    t0 = time.time()
    url = None
    while time.time() - t0 < 60:
        line = proc.stdout.readline()
        if line.startswith("READY"):
            url = line.split()[1]
            break
        if proc.poll() is not None:
            break
    if not url:
        proc.kill()
        pytest.skip("miniflare did not start")
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.lower() in ("http_proxy", "https_proxy")}
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
    try:
        yield url
    finally:
        os.environ.update(saved)
        proc.terminate()
        proc.wait(10)


def test_worker_auth_and_multipart(worker, tmp_path, monkeypatch):
    bad = VaultBackend(worker, "wrong", retries=1)
    with pytest.raises(Exception, match="refused"):
        bad.list("")
    be = VaultBackend(worker, "test-token")
    monkeypatch.setattr(V, "PART", 5 * 2**20)
    monkeypatch.setattr(V, "SINGLE_MAX", 6 * 2**20)
    big = tmp_path / "big.bin"
    big.write_bytes(os.urandom(12 * 2**20 + 123))
    sha = V.sha256_file(big)
    be.put_file("t/big.bin", big, sha)
    out = tmp_path / "out.bin"
    be.get_file("t/big.bin", out)
    assert V.sha256_file(out) == sha
    assert be.get_bytes("t/missing") is None
    assert [o["key"] for o in be.list("t/")] == ["t/big.bin"]


def test_sync_through_the_worker(worker, tmp_path):
    be = VaultBackend(worker, "test-token")
    a, original = _make_project(tmp_path)
    _q(a, be)
    b = Project(_p(a.root.name, be, tmp_path / "B")["root"])
    assert (b.root / "footage" / "IMG_1.MOV").read_bytes() == original.read_bytes()
    assert S.status(b, be)["files"] == {}
    assert a.root.name in S.read_index(be)["projects"]


def test_lovable_jobs_are_findable_and_revisions_share_the_project(tmp_path):
    be = DirBackend(tmp_path / "vault")
    a, _ = _make_project(tmp_path)
    S.tag_project(a, job="11111111-aaaa", client="Smith Realty", tags=["holiday"])
    _q(a, be)
    idx = S.read_index(be)
    assert S.find_projects(idx, job="11111111-aaaa") == [a.root.name]
    assert S.find_projects(idx, text="smith") == [a.root.name]
    assert S.find_projects(idx, job="nope") == []
    # a revision job pulls the parent's project, records itself, pushes back to the same project
    b = Project(_p(a.root.name, be, tmp_path / "B")["root"])
    S.tag_project(b, job="22222222-bbbb", kind="revision")
    S.tag_project(b, job="22222222-bbbb", kind="revision")     # idempotent
    _q(b, be)
    idx = S.read_index(be)
    assert S.find_projects(idx, job="22222222-bbbb") == [a.root.name]
    assert idx["projects"][a.root.name]["jobs"] == ["11111111-aaaa", "22222222-bbbb"]
    assert idx["projects"][a.root.name]["client"] == "Smith Realty"


def test_vault_client_identifies_itself_and_explains_refusals(monkeypatch):
    """Cloudflare answers 403 (error 1010) to Python's default User-Agent; the client sends its own, and every
    refusal names its real cause instead of retrying."""
    import http.server
    import threading
    seen, replies = [], {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.headers.get("User-Agent"))
            code, body = replies["r"]
            self.send_response(code)
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k in [k for k in os.environ if k.lower() in ("http_proxy", "https_proxy")]:
        monkeypatch.delenv(k)
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    be = VaultBackend(f"http://127.0.0.1:{srv.server_address[1]}", "t", retries=2)
    try:
        replies["r"] = (500, '{"error":"VAULT_TOKEN secret is not set on the Worker"}')
        with pytest.raises(Exception, match="no password yet"):
            be.list("")
        replies["r"] = (401, '{"error":"unauthorized"}')
        with pytest.raises(Exception, match="refused the password"):
            be.list("")
        replies["r"] = (403, "error code: 1010")
        with pytest.raises(Exception, match="Cloudflare blocked.*1010"):
            be.list("")
        assert len(seen) == 3 and all(ua == V.USER_AGENT for ua in seen)
    finally:
        srv.shutdown()


def test_custom_project_folders_travel(tmp_path):
    """Timelines reference project folders beyond the standard ones (audio/, luts/, graphics/, music/): all of
    them sync; only rebuildable folders (masks, frames, cache), draft renders and incoming/ stay behind."""
    be = DirBackend(tmp_path / "vault")
    a, _ = _make_project(tmp_path)
    for rel, data in {"audio/jingle.wav": b"wav", "luts/look.cube": b"LUT", "graphics/snow.png": b"png",
                      "music/track.mp3": b"mp3", "incoming/IMG_1.MOV": b"dup", "renders/previews/d.mp4": b"d",
                      "cache/x.bin": b"c", "notes.txt": b"hi"}.items():
        (a.root / rel).parent.mkdir(parents=True, exist_ok=True)
        (a.root / rel).write_bytes(data)
    (a.root / "graphics" / "layout.json").write_text(json.dumps({"img": str(a.root / "graphics" / "snow.png")}))
    files = _q(a, be)["manifest"]["files"]
    for rel in ("audio/jingle.wav", "luts/look.cube", "graphics/snow.png", "music/track.mp3", "notes.txt",
                "graphics/layout.json"):
        assert rel in files, rel
    assert not any(k.startswith(("incoming/", "renders/", "cache/", "masks/", "frames/")) for k in files)
    b = Project(_p(a.root.name, be, tmp_path / "B")["root"])
    assert (b.root / "luts" / "look.cube").read_bytes() == b"LUT"
    assert json.loads((b.root / "graphics" / "layout.json").read_text())["img"] == "graphics/snow.png"
    assert S.status(b, be)["files"] == {} and S.status(a, be)["files"] == {}


def test_masks_travel_only_when_asked_and_are_kept(tmp_path):
    """SAM 2 masks cost minutes per range on a CPU: `push --masks` sends the PC's, a later plain push keeps them in
    the vault, and pull takes them unless --no-masks."""
    be = DirBackend(tmp_path / "vault")
    a, _ = _make_project(tmp_path)
    m = a.root / "masks" / "img_1" / "abc123"
    m.mkdir(parents=True)
    (m / "00000.png").write_bytes(b"png")
    (m / "meta.json").write_text(json.dumps({"source": str(a.root / "footage" / "IMG_1.MOV"), "fingerprint": "f"}))
    assert not any(k.startswith("masks/") for k in _q(a, be)["manifest"]["files"])
    files = _q(a, be, opt=S.Options(masks=True))["manifest"]["files"]
    assert "masks/img_1/abc123/00000.png" in files
    assert "masks/img_1/abc123/00000.png" in _q(a, be)["manifest"]["files"]        # plain push keeps them
    b_root = _p(a.root.name, be, tmp_path / "B")["root"]
    assert (b_root / "masks" / "img_1" / "abc123" / "00000.png").read_bytes() == b"png"
    assert json.loads((b_root / "masks" / "img_1" / "abc123" / "meta.json").read_text())["fingerprint"] == "f"
    c_root = _p(a.root.name, be, tmp_path / "C", opt=S.Options(masks=False))["root"]
    assert not (c_root / "masks" / "img_1").exists()
