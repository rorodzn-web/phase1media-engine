"""cloud/modal: the runner that does one client edit on a rented computer, with a fake Claude and a fake HQ (no
network, no GPU, no Modal account). The watcher tests need the `modal` client (cloud/modal/.venv) and are skipped
without it."""
import http.client
import http.server
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "cloud" / "modal"))
import edit_runner as R  # noqa: E402

TOKEN = "a" * 64
PID = "11111111-2222-3333-4444-555555555555"
AID = "99999999-2222-3333-4444-555555555555"
HOST = "https://project--94a04af5-3e33-466b-bb95-435155384f75-dev.lovable.app"


def payload(**kw):
    hdr = {"Authorization": f"Bearer {TOKEN}"}
    return {"job": "video_edit", "project_id": PID, "attempt": {"id": AID, "runner": "cloud"}, "client_edit": True,
            "progress_reporting": {"url": f"{HOST}/api/public/edit-progress", "headers": hdr},
            "video_delivery": {"url": f"{HOST}/api/public/edit-output", "headers": hdr},
            "job_state": {"url": f"{HOST}/api/public/jobstate", "headers": hdr},
            "clips": [{"url": "https://x.supabase.co/a.mov?token=SIGNED"}], **kw}


@pytest.fixture()
def box(tmp_path, monkeypatch):
    """A pretend Modal computer whose `claude` / `p1m` is the Python script in box.script."""
    engine, bin_ = tmp_path / "engine", tmp_path / "bin"
    (engine / "library" / "sfx").mkdir(parents=True)
    bin_.mkdir()
    script = tmp_path / "fake.py"
    for name in ("claude", "p1m"):
        if os.name == "nt":
            (bin_ / f"{name}.cmd").write_text(f'@"{sys.executable}" "{script}" {name} %*\n')
        else:
            (bin_ / name).write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" {name} "$@"\n')
            (bin_ / name).chmod(0o755)
    real = R.child_env
    extra = {k: os.environ[k] for k in ("SYSTEMROOT", "COMSPEC", "PATHEXT") if k in os.environ}
    monkeypatch.setattr(R, "child_env", lambda b, e: {**real(b, e), **extra})
    monkeypatch.setattr(R, "ISOLATE", [])                    # needs Linux and is proven by app.py::check
    monkeypatch.setattr(R, "PROMPT", "run {payload}")        # one line: .cmd files can't take more
    lines = []
    env = {"PATH": str(bin_), "ANTHROPIC_API_KEY": "sk-ant-secret", "MODAL_IDENTITY_TOKEN": "m"}

    def go(body, p=None, **more):
        script.write_text(f"import json, os, pathlib, sys, time\njob = pathlib.Path('jobs/{PID}')\n"
                          "def stage(s): (job / 'last_report.json').write_text(json.dumps({'stage': s}))\n" + body)
        return R.run(p or payload(), engine=engine, assets=tmp_path / "assets", base_env={**env, **more},
                     log=lines.append)
    return SimpleNamespace(go=go, engine=engine, assets=tmp_path / "assets", lines=lines)


@pytest.mark.parametrize("bad", [
    {"job": "other"}, {"project_id": "../../etc"}, {"attempt": None}, {"attempt": {"id": "x"}},
    {"progress_reporting": {"url": "https://evil.example/x", "headers": {"Authorization": f"Bearer {TOKEN}"}}},
    {"progress_reporting": {"url": HOST.replace("https", "http"), "headers": {"Authorization": f"Bearer {TOKEN}"}}},
    {"progress_reporting": {"url": HOST, "headers": {"Authorization": "Bearer short"}}},
    {"video_delivery": {"url": f"{HOST}@evil.example/x"}}, {"job_state": {"url": "https://evil.example"}}])
def test_only_edits_built_by_hq_are_accepted(bad):
    assert R.check_payload(payload())
    with pytest.raises(R.BadPayload):
        R.check_payload(payload(**bad))


def test_logs_never_carry_keys_tokens_or_signed_links():
    out = R.redact(f"sk-ant-api03-abc_D {TOKEN} https://x.supabase.co/a.mov?token=SIGNED done")
    assert out == "[key] [token] https://x.supabase.co/a.mov?[signed] done"


def test_the_edit_sees_no_modal_variables_and_no_api_key(tmp_path):
    lib = tmp_path / ".venv" / "lib" / "python3.12" / "site-packages" / "nvidia" / "cublas" / "lib"
    lib.mkdir(parents=True)
    env = R.child_env({"PATH": "p", "MODAL_IDENTITY_TOKEN": "x", "AWS_SECRET": "x", "P1M_MAX_JOB_MIN": "5",
                       "ANTHROPIC_API_KEY": "sk-ant-secret"}, tmp_path)
    assert not {k for k in env if k.startswith(("MODAL", "AWS", "ANTHROPIC"))} and env["P1M_MAX_JOB_MIN"] == "5"
    assert env["LD_LIBRARY_PATH"] == str(lib)


def test_the_key_is_added_outside_claudes_reach_and_answers_are_streamed():
    seen, go_on = [], threading.Event()

    class Api(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def do_POST(self):
            seen.append((self.path, dict(self.headers), self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(b"first")
            self.wfile.flush()
            go_on.wait(10)
            self.wfile.write(b"last")
    api = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    with R.key_gate("sk-ant-secret", lambda: http.client.HTTPConnection("127.0.0.1", api.server_port)) as door:
        assert "sk-ant" not in json.dumps(door)

        def ask(path, token):
            c = http.client.HTTPConnection("127.0.0.1", int(door["ANTHROPIC_BASE_URL"].rsplit(":", 1)[1]), timeout=10)
            c.request("POST", path, b"{}", {"Authorization": f"Bearer {token}", "anthropic-beta": "x"})
            return c.getresponse()
        token = door["ANTHROPIC_AUTH_TOKEN"]
        assert ask("/v1/messages", "wrong").status == 403 and ask("/v1/files", token).status == 403 and not seen
        res = ask("/v1/messages?beta=true", token)
        assert res.read1(5) == b"first"                  # arrived before the answer was finished
        go_on.set()
        assert res.read() == b"last"
    api.shutdown()
    path, headers, body = seen[0]
    assert path == "/v1/messages?beta=true" and body == b"{}" and headers["anthropic-beta"] == "x"
    assert headers["x-api-key"] == "sk-ant-secret" and token not in str(headers)


def test_claude_runs_with_a_spend_cap_and_manual_edits_without_claude():
    cmd = R.command(Path("p.json"), False, {"P1M_MAX_BUDGET_USD": "4"})
    assert cmd[0] == "claude" and cmd[cmd.index("--max-budget-usd") + 1] == "4.00" and "--model" not in cmd
    assert R.command(Path("p.json"), False, {"P1M_EDIT_MODEL": "m"})[-2:] == ["--model", "m"]
    assert R.command(Path("p.json"), True, {}) == ["p1m", "job", "manual", "p.json"]


def test_a_delivered_edit_is_ok_and_its_cost_is_recorded(box):
    (box.assets / "sfx" / "owner").mkdir(parents=True)
    (box.assets / "sfx" / "owner" / "tap.wav").write_bytes(b"x")
    (box.assets / "fonts" / "custom" / "acme").mkdir(parents=True)
    (box.assets / "fonts" / "custom" / "acme" / "acme.ttf").write_bytes(b"x")
    r = box.go("assert 'sk-ant' not in str(os.environ) and os.environ['ANTHROPIC_BASE_URL'].startswith('http://127')\n"
               "assert json.loads((job / 'payload.json').read_text())['job'] == 'video_edit'\nstage('completed')\n"
               "print(json.dumps({'subtype': 'success', 'total_cost_usd': 2.31}))")
    assert r["ok"] and r["cost_usd"] == 2.31 and r["reason"] == "delivered"
    assert (box.engine / "library" / "sfx" / "owner" / "tap.wav").exists()
    assert (box.engine / "library" / "fonts" / "custom" / "acme" / "acme.ttf").exists()


def test_a_run_that_ends_without_a_video_is_a_failure(box):
    r = box.go("stage('rendering')\nprint(json.dumps({'subtype': 'success', 'result': 'done! %s'}))" % TOKEN)
    assert not r["ok"] and r["message"] == R.BROKE and r["reason"] == "exit_0"
    assert TOKEN not in "".join(box.lines) and "sk-ant" not in "".join(box.lines)


def test_spend_limit_crash_and_own_failure_are_told_apart(box):
    r = box.go("print(json.dumps({'subtype': 'error_max_budget_usd', 'total_cost_usd': 6.02})); sys.exit(1)")
    assert (r["reason"], r["message"], r["cost_usd"]) == ("spend_limit", R.TOO_COSTLY, 6.02)
    assert box.go("sys.exit(7)")["reason"] == "exit_7"
    assert box.go("stage('failed')")["reason"] == "reported_failed"


def test_an_edit_that_runs_too_long_is_stopped(box):
    t0 = time.time()
    r = box.go("time.sleep(30)", P1M_MAX_JOB_MIN="0.03")
    assert r["reason"] == "time_limit" and r["message"] == R.TOO_LONG and time.time() - t0 < 25


def test_no_api_key_means_no_edit_but_a_manual_edit_still_runs(box):
    assert box.go("stage('completed')", ANTHROPIC_API_KEY="")["reason"] == "no_api_key"
    assert box.go("assert sys.argv[1:4] == ['p1m', 'job', 'manual']\nstage('completed')", payload(job="manual_edit"),
                  ANTHROPIC_API_KEY="")["ok"]


# ---------------------------------------------------------------------------------------------- the watcher
@pytest.fixture()
def watcher(monkeypatch):
    modal = pytest.importorskip("modal")
    import app as A
    w = SimpleNamespace(reports=[], spawned=[], cancelled=[], result={"ok": True}, status=200, store={})

    def get(timeout=None):
        if isinstance(w.result, BaseException):
            raise w.result
        return w.result
    call = SimpleNamespace(object_id="fc-1", get=get, cancel=lambda **k: w.cancelled.append(1))
    monkeypatch.setattr(A, "edit", SimpleNamespace(spawn=lambda p: (w.spawned.append(p), call)[1]))
    monkeypatch.setattr(A, "attempts", w.store)
    monkeypatch.setattr(A, "modal", SimpleNamespace(exception=modal.exception,
                                                    FunctionCall=SimpleNamespace(from_id=lambda i: call)))
    monkeypatch.setattr(R, "report", lambda p, stage, msg, pct=None: (w.reports.append((stage, msg)), w.status)[1])
    raw = A.watch.local
    w.run = lambda: raw(payload())
    w.errors = modal.exception
    return w


def test_watcher_tells_hq_at_once_and_stays_quiet_when_the_edit_is_delivered(watcher):
    watcher.run()
    assert [r[0] for r in watcher.reports] == ["footage"] and len(watcher.spawned) == 1


def test_watcher_reports_a_lost_computer_so_hq_can_use_the_pc(watcher):
    watcher.result = RuntimeError("container lost")
    watcher.run()
    assert watcher.reports[-1] == ("failed", R.BROKE)


def test_watcher_stops_paying_when_time_runs_out(watcher):
    for err in (TimeoutError(), watcher.errors.FunctionTimeoutError("x")):
        watcher.store.clear()
        watcher.result = err
        watcher.run()
        assert watcher.reports[-1] == ("failed", R.TOO_LONG)
    assert len(watcher.cancelled) == 2


def test_a_restarted_watcher_never_starts_a_second_edit(watcher):
    watcher.run()
    watcher.run()
    assert len(watcher.spawned) == 1 and len(watcher.reports) == 1


def test_a_replaced_attempt_is_never_started_and_claudes_own_reason_is_kept(watcher):
    watcher.status = 401
    watcher.run()
    assert not watcher.spawned
    watcher.status, watcher.result = 200, {"ok": False, "message": R.BROKE, "reason": "reported_failed"}
    watcher.run()
    assert [r[0] for r in watcher.reports] == ["footage", "footage"]


# ---- the daily batch of hit reels
BATCH = {"base": "https://phase1mediahq.lovable.app", "batch_id": "0a1b2c3d-0000-4000-8000-000000000001", "token": "c" * 64}


@pytest.mark.parametrize("bad", [
    {"base": "https://evil.example"}, {"base": "http://phase1mediahq.lovable.app"},
    {"base": "https://phase1mediahq.lovable.app/other"}, {"batch_id": "x"}, {"token": "short"},
])
def test_only_hqs_own_batches_are_accepted(bad):
    assert R.check_research({**BATCH, "extra": 1}) == BATCH
    with pytest.raises(R.BadPayload):
        R.check_research({**BATCH, **bad})
    with pytest.raises(R.BadPayload):
        R.check_research(None)


def test_the_batch_gets_its_token_by_stdin_and_no_keys(tmp_path, monkeypatch):
    seen = {}

    def fake(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return subprocess.CompletedProcess(cmd, 0, 'noise\n{"measured": 4, "failed": 1}\n', "")
    monkeypatch.setattr(R.subprocess, "run", fake)
    logs = []
    out = R.run_research(BATCH, engine=tmp_path, base_env={"PATH": "", "ANTHROPIC_API_KEY": "sk-ant-x", "MODAL_TOKEN": "t"},
                         log=logs.append)
    assert out == {"ok": True, "measured": 4, "failed": 1}
    assert json.loads(seen["input"]) == BATCH and BATCH["token"] not in " ".join(seen["cmd"])
    assert not {"ANTHROPIC_API_KEY", "MODAL_TOKEN"} & set(seen["env"]) and BATCH["token"] not in "".join(logs)


# ---- releases (docs/RELEASES.md): an app per version, and never a second edit for one try
@pytest.fixture()
def door(monkeypatch):
    pytest.importorskip("modal")
    pytest.importorskip("fastapi")
    import app as A
    d = SimpleNamespace(store={}, started=[], sha="a" * 40, boom=False)

    class Store(dict):
        def put(self, k, v, skip_if_exists=False):
            if skip_if_exists and k in self:
                return False
            self[k] = v
            return True

    def spawn(p):
        if d.boom:
            raise RuntimeError("no computers")
        d.started.append(p)
        return SimpleNamespace(object_id=f"fc-{len(d.started)}")
    d.store = Store()
    monkeypatch.setattr(A, "attempts", d.store)
    monkeypatch.setattr(A, "checks", {d.sha: {"ok": True, "sha": d.sha}})
    monkeypatch.setattr(A, "RELEASE_SHA", d.sha)
    monkeypatch.setenv("P1M_RELEASE_SHA", d.sha)
    monkeypatch.setattr(A, "watch", SimpleNamespace(spawn=spawn))
    monkeypatch.setattr(A, "health", SimpleNamespace(spawn=lambda: SimpleNamespace(object_id="fc-h")))
    d.post = A.start.local if hasattr(A.start, "local") else A.start.get_raw_f()
    return d


def test_the_same_try_sent_twice_starts_and_costs_one_edit(door):
    p = payload(engine={"sha": door.sha})
    assert door.post(p)["call_id"] == "fc-1"
    again = door.post(p)
    assert again["duplicate"] and again["call_id"] == "fc-1" and len(door.started) == 1


def test_a_start_that_failed_can_be_tried_again(door):
    door.boom = True
    with pytest.raises(RuntimeError):
        door.post(payload())
    door.boom = False
    assert door.post(payload())["ok"] and len(door.started) == 1


def test_a_job_for_another_version_is_turned_away_at_the_door(door):
    r = door.post(payload(engine={"sha": "b" * 40}))
    assert r.status_code == 400 and not door.started
    assert door.post(payload(engine="x")).status_code == 400


def test_hq_can_ask_what_this_release_really_runs(door):
    assert door.post({"op": "status"}) == {"ok": True, "sha": door.sha, "check": {"ok": True, "sha": door.sha}, "call_id": None}
    assert door.post({"op": "check"})["call_id"] == "fc-h" and not door.started


def test_a_computer_that_cannot_make_the_look_says_so_without_claude(box, monkeypatch):
    seen = []
    monkeypatch.setattr(R, "release_answer", lambda e, env, *a, **k: (seen.append(a[0]),
                        {"ok": False, "code": "missing_capability", "problems": ["no graphics card"]})[1])
    r = box.go("raise SystemExit('Claude was started')", payload(engine={"sha": "a" * 40}))
    assert seen == ["job"] and (r["reason"], r["refused"], r["cost_usd"]) == ("incompatible", "missing_capability", 0.0)
    assert r["message"] == R.PASSED_ON and r["problems"] == ["no graphics card"]


def test_private_files_come_by_checksum_when_the_version_has_a_list(tmp_path):
    engine, assets = tmp_path / "e", tmp_path / "a"
    (engine / "release").mkdir(parents=True)
    (assets / "by-sha").mkdir(parents=True)
    (assets / "sfx/owner").mkdir(parents=True)
    (assets / "sfx/owner/tap.wav").write_bytes(b"newest, not approved")
    (assets / "by-sha" / ("c" * 64)).write_bytes(b"approved")
    (engine / "release/assets.lock.json").write_text(json.dumps({"assets": [{"path": "library/sfx/owner/tap.wav", "sha256": "c" * 64}]}))
    assert R.install_assets(assets, engine) == 1
    assert (engine / "library/sfx/owner/tap.wav").read_bytes() == b"approved"
