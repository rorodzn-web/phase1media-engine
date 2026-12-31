"""Engine releases (docs/RELEASES.md): the manifest, private files by checksum, which jobs a computer refuses, and the
studio PC's separate runtime folder. Small pretend engines in temp folders; no network, no GPU."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from p1m.release import core, pc

ROOT = Path(__file__).resolve().parents[1]
GOOD = {c: [] for c in (*core.BASE, core.MASKS, core.OUTLINE)}


def git(d, *a):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "core.autocrlf=false", *a], cwd=d,
                          capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture()
def eng(tmp_path, monkeypatch):
    """A pretend engine on "GitHub" (tmp/origin) and a developer's copy (tmp/dev)."""
    monkeypatch.setattr(core, "probe", lambda root=None, deep=False: dict(GOOD, **getattr(core, "_test_limits", {})))
    monkeypatch.setattr(core, "_test_limits", {}, raising=False)
    dev = tmp_path / "dev"
    (dev / "library/sfx/owner").mkdir(parents=True)
    (dev / "library/music").mkdir(parents=True)
    (dev / "projects").mkdir()
    (dev / "projects/.gitkeep").write_text("")
    (dev / "library/music/.gitkeep").write_text("")
    (dev / ".gitignore").write_text("library/sfx/owner/\n/jobs/\nmodels/\n.venv/\nremotion/node_modules/\n")
    files = {"catalog/options.json": json.dumps({
        "version": 1, "styles": [{"id": "talking_head", "skill": "s1", "captions_default": "bold_pop"},
                                 {"id": "swiss_split", "skill": "s1", "captions_default": "bold_pop"}],
        "captions": [{"id": "bold_pop"}, {"id": "custom", "cost_note": "may mask"}, {"id": "behind_subject", "cost_note": "Masks your head"}],
        "effects": [{"id": "subtle_zoom"}],
        "caption_system": {"placements": [{"id": "every_word", "mask": True}, {"id": "lower_third", "mask": False}]}}),
        "p1m/recipes/styles/talking_head.py": "A = 1\n", "p1m/recipes/styles/swiss_split.py": "A = 1\n",
        "p1m/recipes/captions.py": "", "p1m/recipes/caption_system.py": "", "p1m/recipes/effects.py": "",
        "p1m/recipes/everyword.py": "RULE = 1\n", "p1m/graphics/everyword.py": "", "p1m/masking/outline.py": "",
        "remotion/src/elements/EveryWord.tsx": "", "remotion/src/elements/WordRays.tsx": "", "library/fonts/everyword/f.ttf": "font", "remotion/package-lock.json": "{}",
        "scripts/constraints.txt": "a==1\n", ".claude/skills/s1/SKILL.md": "rules\n", ".claude/skills/every-word/SKILL.md": "ew\n",
        **{f".claude/skills/{n}/SKILL.md": n for n in ("phase1media-master", "p1m-cloud-job", "phase1media-editor", "p1m-sound",
                                                     "p1m-motion")}}
    for rel, text in files.items():
        (dev / rel).parent.mkdir(parents=True, exist_ok=True)
        (dev / rel).write_text(text, encoding="utf-8", newline="\n")
    snd = dev / "library/sfx/owner/tap.wav"
    snd.write_bytes(b"tap one")
    (dev / "release").mkdir()
    write_lock(dev)
    git(dev, "init", "-q", "-b", "main")
    commit(dev, "first")
    origin = tmp_path / "origin.git"
    git(tmp_path, "clone", "-q", "--bare", str(dev), str(origin))
    git(dev, "remote", "add", "origin", str(origin))
    return dev


def write_lock(dev):
    f = dev / "library/sfx/owner/tap.wav"
    (dev / core.LOCK).write_text(json.dumps({"schema": 1, "models": [], "assets": [
        {"path": "library/sfx/owner/tap.wav", "sha256": core.file_sha(f), "size": f.stat().st_size, "feature": "owner_sounds"}]}),
        encoding="utf-8")


def commit(dev, msg):
    git(dev, "add", "-A")                              # the manifest only counts committed files
    (dev / core.MANIFEST).write_text(core.dump(core.build_manifest(dev)), encoding="utf-8", newline="\n")
    git(dev, "add", "-A")
    git(dev, "commit", "-q", "-m", msg)
    return git(dev, "rev-parse", "HEAD")


def job(dev, placement="every_word", **eng):
    sel = {"style": {"preset": "talking_head"}, "captions": "custom", "caption_options": {"placement": placement},
           "effects": ["subtle_zoom"]}
    return {"job": "video_edit", "selection": sel, "engine": {**core.block_for(sel, core.load_manifest(dev), core.git_sha(dev)), **eng}}


# ---------------------------------------------------------------- the real engine
def test_the_committed_manifest_describes_this_code():
    """Fails when a style, its rules or its fonts changed: run `p1m release manifest --write` and commit the result."""
    assert core.build_manifest(ROOT) == core.load_manifest(ROOT)


def test_every_option_hq_offers_has_a_version_and_every_word_needs_all_its_parts():
    cat, man = json.loads((ROOT / "catalog/options.json").read_text(encoding="utf-8")), core.load_manifest(ROOT)
    for g in ("styles", "captions", "effects"):
        assert {o["id"] for o in cat[g]} == set(man[g])
    assert {p["id"] for p in cat["caption_system"]["placements"]} == set(man["placements"])
    assert {core.MASKS, core.OUTLINE, "owner_sounds"} <= set(man["placements"]["every_word"]["requires"])
    assert core.MASKS not in man["placements"]["lower_third"]["requires"]


def test_private_files_never_reach_the_public_repo():
    paths = [a["path"] for a in core.lock(ROOT)["assets"]]
    assert paths and not git(ROOT, "ls-files", "--", *paths)
    r = subprocess.run(["git", "check-ignore", "--no-index", *paths], cwd=ROOT, capture_output=True, text=True)
    assert len(r.stdout.splitlines()) == len(paths)
    text = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "library/fonts/custom/" in text and "library/sfx/owner/" in text       # not only in one computer's own settings


# ---------------------------------------------------------------- versions
def test_only_the_option_that_changed_gets_a_new_version(eng):
    a = core.build_manifest(eng)
    (eng / "p1m/recipes/everyword.py").write_text("RULE = 2\n")
    b = core.build_manifest(eng)
    assert a["placements"]["every_word"] != b["placements"]["every_word"]
    assert a["placements"]["lower_third"] == b["placements"]["lower_third"] and a["styles"] == b["styles"]


def test_windows_line_endings_are_not_a_change(eng):
    a = core.build_manifest(eng)
    (eng / "p1m/recipes/everyword.py").write_bytes(b"RULE = 1\r\n")
    assert core.build_manifest(eng) == a


def test_a_missing_rule_or_font_is_found(eng):
    shutil.rmtree(eng / "library/fonts/everyword")
    rep = core.check(eng)
    assert not rep["ok"] and rep["supports"] == {} and "library/fonts/everyword" in " ".join(rep["problems"])
    with pytest.raises(core.Incompatible) as e:
        core.check_job({"job": "video_edit", "engine": {"contract": 1, "sha": core.git_sha(eng), "manifest": None}}, eng)
    assert e.value.code in ("wrong_version", "unhealthy")


# ---------------------------------------------------------------- jobs
def test_a_job_runs_on_its_own_version_only(eng):
    p = job(eng)
    assert core.check_job(p, eng)["ok"]
    (eng / "p1m/recipes/everyword.py").write_text("RULE = 2\n")
    commit(eng, "new rule")
    with pytest.raises(core.Incompatible) as e:
        core.check_job(p, eng)
    assert e.value.code == "wrong_version"


def test_a_job_from_before_releases_runs_as_before(eng):
    (eng / "p1m/recipes/everyword.py").write_text("half finished")
    assert core.check_job({"job": "video_edit", "selection": {}}, eng) is None


def test_unfinished_changes_never_render_a_versioned_job(eng):
    p = job(eng)
    (eng / "p1m/recipes/everyword.py").write_text("half finished")
    with pytest.raises(core.Incompatible) as e:
        core.check_job(p, eng)
    assert e.value.code == "unhealthy" and "differ" in str(e.value)


def test_a_computer_without_a_graphics_card_refuses_what_it_would_make_worse(eng, monkeypatch):
    monkeypatch.setattr(core, "_test_limits", {core.MASKS: ["no graphics card"], core.OUTLINE: ["no graphics card"]})
    assert core.check_job(job(eng, "lower_third"), eng)["ok"]
    with pytest.raises(core.Incompatible) as e:
        core.check_job(job(eng), eng)
    assert e.value.code == "missing_capability"
    assert "every_word" not in core.check(eng)["supports"]["placements"]


def test_a_style_this_version_does_not_have_is_refused(eng):
    p = job(eng)
    p["selection"]["caption_options"]["placement"] = "brand_new"
    with pytest.raises(core.Incompatible) as e:
        core.check_job(p, eng)
    assert e.value.code == "unknown_style"
    p = job(eng)
    p["selection"]["caption_options"]["animations"] = ["typewriter"]
    with pytest.raises(core.Incompatible):
        core.check_job(p, eng)
    p = job(eng)
    p["engine"]["options"]["placements"]["every_word"] = "0" * 12
    with pytest.raises(core.Incompatible):
        core.check_job(p, eng)


def test_the_runner_tells_hq_why_and_renders_nothing(eng, monkeypatch):
    import p1m.jobs as J
    sent = []
    monkeypatch.setattr(J, "ENGINE_ROOT", eng)
    monkeypatch.setattr(J, "_post", lambda url, auth, body, timeout=30: (sent.append(body), (200, {}))[1])
    p = job(eng, sha="f" * 40) | {"payload_version": 2, "project_id": "11111111-2222-3333-4444-555555555555", "clips": [{"order": 1, "url": "https://x"}],
                                  "progress_reporting": {"url": "https://hq", "headers": {"Authorization": "Bearer " + "a" * 64}}}
    with pytest.raises(J.P1MError, match="wrong_version"):
        J.require_version(J.parse_payload(p))
    assert sent[0]["stage"] == "failed" and sent[0]["engine"]["refused"] == "wrong_version"
    assert "PC" not in sent[0]["message"] and "Modal" not in sent[0]["message"]


# ---------------------------------------------------------------- private files
def test_private_files_come_by_checksum_and_an_older_release_keeps_its_own(eng, tmp_path):
    store = tmp_path / "store"
    assert core.push_assets(store, eng) == {"added": 1, "kept": 0, "missing": []}
    old_lock = (eng / core.LOCK).read_text()
    snd = eng / "library/sfx/owner/tap.wav"
    snd.write_bytes(b"tap two, newer")
    write_lock(eng)
    core.push_assets(store, eng)
    (eng / core.LOCK).write_text(old_lock)
    assert core.install_assets(store, eng)["installed"] == 1 and snd.read_bytes() == b"tap one"
    core.stored(store, core.file_sha(snd)).write_bytes(b"damaged")
    snd.unlink()
    assert core.install_assets(store, eng)["wrong"] == ["library/sfx/owner/tap.wav"] and not snd.exists()


# ---------------------------------------------------------------- the studio PC
@pytest.fixture()
def home(eng, tmp_path, monkeypatch):
    h = tmp_path / "engine-runtime"
    h.mkdir()
    pc.write_json(h / "runtime.json", {"data": str(eng), "repo": str(tmp_path / "origin.git")})
    core.push_assets(h / "assets", eng)
    (eng / "remotion/node_modules").mkdir()
    fake = tmp_path / "fake-env"
    fake.mkdir()
    monkeypatch.setattr(pc, "_python_env", lambda *a: fake)
    monkeypatch.setattr(pc, "health", lambda home, rel, sha, deep=False: core.check(rel, expect=sha))
    return h


def push(eng):
    git(eng, "push", "-q", "origin", "main")
    return git(eng, "rev-parse", "HEAD")


def test_the_pc_gets_a_release_beside_the_old_one_and_the_dev_folder_is_left_alone(eng, home):
    one = push(eng)
    pc.sync(one, home, log=lambda *_: None)
    (eng / "p1m/recipes/everyword.py").write_text("RULE = 2\n")
    commit(eng, "two")
    two = push(eng)
    (eng / "p1m/recipes/everyword.py").write_text("not finished, not committed\n")
    (eng / "projects/client").mkdir()
    rel = pc.sync(two, home, log=lambda *_: None)
    assert pc.current(home)["sha"] == two and pc.current(home)["previous"] == one
    assert (rel / "p1m/recipes/everyword.py").read_text() == "RULE = 2\n"
    assert (eng / "p1m/recipes/everyword.py").read_text() == "not finished, not committed\n"
    assert (rel / "projects/client").is_dir() and (rel / "library/sfx/owner/tap.wav").read_bytes() == b"tap one"
    assert not core.git_changes(rel) and set(pc.installed(home)) == {one, two}
    assert (eng / "projects/.gitkeep").exists()


def test_a_release_that_fails_its_check_is_never_switched_to(eng, home, monkeypatch):
    one = push(eng)
    pc.sync(one, home, log=lambda *_: None)
    (eng / "p1m/recipes/captions.py").write_text("x = 1\n")
    git(eng, "commit", "-qam", "manifest forgotten")
    two = push(eng)
    with pytest.raises(pc.SyncError, match="manifest"):
        pc.sync(two, home, log=lambda *_: None)
    assert pc.current(home)["sha"] == one and pc.installed(home) == [one]
    with pytest.raises(pc.SyncError, match="not on GitHub"):
        pc.sync("e" * 40, home, log=lambda *_: None)


def test_a_missing_private_sound_stops_the_switch(eng, home):
    shutil.rmtree(home / "assets")
    sha, tap = push(eng), eng / "library/sfx/owner/tap.wav"
    approved = tap.read_bytes()
    tap.write_bytes(b"another sound")            # the development folder has a newer, not released one
    with pytest.raises(pc.SyncError, match="tap.wav"):
        pc.sync(sha, home, log=lambda *_: None)
    assert pc.current(home) == {}
    tap.write_bytes(approved)
    pc.sync(sha, home, log=lambda *_: None)      # the approved file is taken from there by itself
    assert pc.current(home)["sha"] == sha


def test_the_launcher_restarts_for_an_update_and_goes_back_from_a_release_that_does_not_start(eng, home):
    one = push(eng)
    pc.sync(one, home, log=lambda *_: None)
    (eng / "p1m/recipes/everyword.py").write_text("RULE = 2\n")
    commit(eng, "two")
    two = push(eng)
    started = []

    def start(cmd, cwd, env):
        started.append(Path(cwd).name)
        assert env["PYTHONPATH"] == str(cwd) and env["P1M_WORKER_ENV"].endswith(".env.worker")
        if len(started) == 1:
            pc.sync(two, home, log=lambda *_: None)
            return pc.UPDATE
        return 1
    pc.launch(home, start=start, sleep=lambda s: None, log=lambda *_: None, rounds=5)
    assert started == [one[:12], two[:12], two[:12], two[:12], one[:12]]
    assert pc.current(home) | {"at": 0} == {"sha": one, "failed": two, "at": 0}


# ---------------------------------------------------------------- the worker
@pytest.fixture()
def worker(eng, home, monkeypatch):
    from p1m.jobs import worker as W
    one = push(eng)
    rel = pc.sync(one, home, log=lambda *_: None)
    monkeypatch.setenv("P1M_RUNTIME_HOME", str(home))
    monkeypatch.setattr(W, "release_check", lambda: core.check(rel))
    monkeypatch.setattr(W, "ENGINE_ROOT", rel)
    sent = []
    monkeypatch.setattr(W, "_post", lambda url, auth, body, timeout=30: (sent.append((url.rsplit("/", 1)[1], body)), (200, {}))[1])
    w = W.Worker({"P1M_WORKER_TOKEN": "a" * 64, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": "https://hq"}, dry_run=True,
                 log=lambda *_: None)
    w.sent = sent
    return w


def test_the_worker_reports_what_it_runs_and_updates_only_between_jobs(eng, worker, home, monkeypatch):
    worker.heartbeat("busy")
    e = worker.sent[0][1]["engine"]
    assert e["ok"] and e["sha"] == core.git_sha(eng) and "every_word" in e["supports"]["placements"] and e["managed"]
    assert len(json.dumps(worker.sent[0][1])) < 6000
    (eng / "p1m/recipes/everyword.py").write_text("RULE = 2\n")
    commit(eng, "two")
    two = push(eng)
    worker.update_if_needed(worker.engine["sha"])                       # already there
    with pytest.raises(SystemExit) as x:
        worker.update_if_needed(two)
    assert x.value.code == pc.UPDATE and pc.current(home)["sha"] == two


def test_a_failed_update_is_reported_and_the_old_version_keeps_working(worker, home):
    worker.update_if_needed("e" * 40)
    worker.heartbeat("idle")
    e = worker.sent[-1][1]["engine"]
    assert "not on GitHub" in e["sync_error"] and e["ok"]
    n = len(worker.sent)
    worker.update_if_needed("e" * 40)                                   # not again every 30 seconds
    assert len(worker.sent) == n


def test_a_job_for_an_older_installed_release_runs_there_and_others_are_handed_back(eng, worker, home, monkeypatch):
    from types import SimpleNamespace

    from p1m.jobs import worker as W
    back = []
    monkeypatch.setattr(W, "report", lambda job, stage, msg, engine=None: back.append((stage, engine["refused"])))
    old = worker.engine["sha"]
    worker.engine = {**worker.engine, "sha": "b" * 40}
    root, env = worker.release_for(SimpleNamespace(raw={"engine": {"sha": old}}, slug="x"))
    assert root.name == old[:12] and env["PYTHONPATH"] == str(root)
    assert worker.release_for(SimpleNamespace(raw={}, slug="x"))[1] == {}
    assert worker.release_for(SimpleNamespace(raw={"engine": {"sha": "c" * 40}}, slug="x"))[0] is None
    assert back == [("failed", "wrong_version")]


def test_a_failed_check_says_what_went_wrong_not_where_in_the_stack():
    node = """node:internal/modules/run_main:107
    const err = new Error(message);
          ^

Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'react' imported from Z:/x/index.js
    at packageResolve (node:internal/modules/esm/resolve:859:18)
  code: 'ERR_MODULE_NOT_FOUND'"""
    assert core.why(node).startswith("Error [ERR_MODULE_NOT_FOUND]: Cannot find package 'react'")
    assert core.why("all fine until it stopped") == "all fine until it stopped"


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_right_version_number_is_not_enough_the_renderer_has_to_load(tmp_path):
    pkg = tmp_path / "remotion/node_modules/@remotion/bundler"
    pkg.mkdir(parents=True)
    (pkg / "package.json").write_text('{"name":"@remotion/bundler","type":"module","main":"i.js"}')
    (pkg / "i.js").write_text("import 'something-that-is-not-there';")
    assert "something-that-is-not-there" in core._remotion_loads(tmp_path)[0]


def test_the_list_of_styles_is_not_rebuilt_without_the_owners_sounds(monkeypatch):
    from click.testing import CliRunner
    from p1m import cli
    monkeypatch.setattr(core, "private_sounds_missing", lambda *a: ["library/sfx/owner/tap.wav is missing"])
    for flag in ("--write", "--publish"):
        r = CliRunner().invoke(cli.main, ["catalog", flag])
        assert r.exit_code and "would lose the owner's sounds" in r.output


def test_private_files_already_on_modal_are_recognised_whatever_its_tool_calls_the_field():
    import importlib.util
    spec = importlib.util.spec_from_file_location("modal_release", core.ROOT / "cloud/modal/release.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.names('[{"filename": "by-sha/abc", "type": "file"}]') == m.names('[{"Filename": "by-sha/abc"}]') == {"abc"}
    assert m.names("[]") == set()
