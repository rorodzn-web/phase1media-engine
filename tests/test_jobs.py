"""Editor rework R3/R4: job contract v2 parsing, progress/percent reports, superseded attempts, delivery, job state
and the PC worker - against a local fake of the app's endpoints (no network, no Claude, no GPU)."""
import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from p1m import jobs
from p1m.jobs import worker as W
from p1m.util import P1MError

TOKEN = "a" * 64
WTOKEN = "b" * 64
PID = "11111111-2222-3333-4444-555555555555"


class App:
    """Records every call; tokens/attempts behave like the real app (a replaced token gets 401)."""

    def __init__(self):
        self.calls, self.uploads, self.current_token, self.queue = [], {}, TOKEN, []
        self.filters = False             # True = the app routes jobs by the worker's capabilities

    def handler(app):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, data):
                b = json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
                auth = self.headers.get("Authorization", "")
                app.calls.append((self.path, body))
                base = f"http://127.0.0.1:{self.server.server_port}"
                if self.path.startswith("/api/public/worker-"):
                    if auth != f"Bearer {WTOKEN}":
                        return self._send(401, {"error": "Unauthorized"})
                    if self.path.endswith("heartbeat"):
                        return self._send(200, {"ok": True, "paused": False,
                                                **({"capabilities_supported": True} if app.filters else {})})
                    caps = body.get("capabilities") or ["video_edit", "manual_edit"]
                    if app.filters:
                        for k, j in enumerate(app.queue):
                            if j.get("job", "video_edit") in caps:
                                return self._send(200, {"job": app.queue.pop(k)})
                        return self._send(200, {"job": None})
                    return self._send(200, {"job": app.queue.pop(0) if app.queue else None})
                if auth != f"Bearer {app.current_token}":
                    return self._send(401, {"error": "Unauthorized"})
                if self.path.endswith("edit-progress"):
                    return self._send(200, {"accepted": True})
                if self.path.endswith("edit-output"):
                    return self._send(200, {"upload_url": f"{base}/upload/video", "method": "PUT"})
                if self.path.endswith("jobstate"):
                    if body["op"] == "upload":
                        return self._send(200, {"upload_url": f"{base}/upload/state"})
                    return self._send(404, {"error": "none"})
                return self._send(404, {})

            def do_PUT(self):
                app.uploads[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
                self._send(200, {})
        return H


@pytest.fixture()
def app(tmp_path, monkeypatch):
    a = App()
    srv = HTTPServer(("127.0.0.1", 0), a.handler())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    a.base = f"http://127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(jobs, "JOBS_ROOT", tmp_path / "jobs")
    monkeypatch.setattr(W, "JOBS_ROOT", tmp_path / "jobs")
    monkeypatch.setattr(jobs.time, "sleep", lambda s: None)
    yield a
    srv.shutdown()


def payload(base, v=2, **kw):
    hdr = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    p = {"job": "video_edit", "project_id": PID, "project_name": "Spring Promo!",
         "progress_reporting": {"url": f"{base}/api/public/edit-progress", "headers": hdr},
         "video_delivery": {"url": f"{base}/api/public/edit-output", "headers": hdr},
         "editing_style": "Talking Head", "settings": {"aspect": ["9:16"]}, "creative_direction": "keep it calm",
         "footage": [{"name": "b.mov", "url": f"{base}/f/b", "size": 3}, {"name": "a.mov", "url": f"{base}/f/a"}]}
    if v == 2:
        p.update(payload_version=2, attempt={"id": "att-1", "runner": "pc"}, upload_mode="sequence",
                 clips=[{"order": 2, "name": "Outro", "kind": "footage", "url": f"{base}/f/2"},
                        {"order": 1, "name": "Intro", "kind": "footage", "url": f"{base}/f/1"},
                        {"order": 1, "name": "ref", "kind": "reference", "url": f"{base}/f/r"}],
                 selection={"style": "page_cuts", "captions": None, "effects": ["whip_pan"], "intensity": "light"},
                 output={"aspect": "9:16", "resolution": "1080p", "music": "none"}, notes="end on the logo",
                 job_state={"url": f"{base}/api/public/jobstate", "headers": hdr})
    p.update(kw)
    return p


def test_v2_payload_orders_clips_and_keeps_secrets_out_of_public_view(app):
    job = jobs.parse_payload(payload(app.base))
    assert [c["name"] for c in job.clips] == ["Intro", "Outro"] and len(job.references) == 1
    assert job.selection["style"] == "page_cuts" and job.runner == "pc" and job.notes == "end on the logo"
    assert job.slug == f"spring-promo-{PID[:8]}"
    pub = json.dumps(job.public())
    assert TOKEN not in pub and "/f/" not in pub                       # no token, no signed URLs


def test_v2_style_object_is_read_as_its_preset_id(app):
    p = payload(app.base)
    p["selection"] = {**p["selection"], "style": {"preset": "page_cuts"}}     # the app's current shape
    assert jobs.parse_payload(p).selection["style"] == "page_cuts"


def test_v1_payload_maps_the_old_create_page(app):
    job = jobs.parse_payload(payload(app.base, v=1))
    assert job.version == 1 and [c["order"] for c in job.clips] == [1, 2]
    assert job.selection == {"style": "talking_head", "captions": None, "effects": None, "intensity": "balanced"}
    assert job.output["aspect"] == "9:16" and job.notes == "keep it calm" and job.endpoints["jobstate"] is None


@pytest.mark.parametrize("bad", [{"job": "other"}, {"project_id": "x"},
                                 {"progress_reporting": {"url": "u", "headers": {"Authorization": "Bearer short"}}},
                                 {"footage": [], "clips": []}])
def test_invalid_payloads_are_refused(app, bad):
    with pytest.raises(P1MError):
        jobs.parse_payload(payload(app.base, **bad))


def test_report_maps_stage_fractions_to_the_overall_bar(app):
    job = jobs.parse_payload(payload(app.base))
    assert jobs.overall("footage", 0.5) == 8 and jobs.overall("rendering", 1.0) == 98
    assert jobs.overall("completed", None) == 100 and jobs.overall("failed", 0.3) is None
    assert jobs.report(job, "editing", "Building the edit", jobs.overall("editing", 0.5))
    assert app.calls[-1] == ("/api/public/edit-progress",
                             {"project_id": PID, "stage": "editing", "message": "Building the edit", "percent": 38})


def test_replaced_token_means_superseded_and_nothing_is_uploaded(app, tmp_path):
    job = jobs.parse_payload(payload(app.base))
    jobs.save_job(job)
    app.current_token = "c" * 64                                     # the app moved the job to the cloud
    with pytest.raises(jobs.SupersededError):
        jobs.report(job, "rendering", "x")
    video = tmp_path / "v.mp4"
    video.write_bytes(b"mp4")
    with pytest.raises(jobs.SupersededError):
        jobs.deliver(PID, video, "done")
    assert not app.uploads


def test_deliver_uploads_then_reports_completed(app, tmp_path):
    jobs.save_job(jobs.parse_payload(payload(app.base)))
    video = tmp_path / "v.mp4"
    video.write_bytes(b"\x00mp4data")
    jobs.deliver(PID, video, "Your 30 s Page Cuts edit is ready.")
    assert app.uploads["/upload/video"] == b"\x00mp4data"
    paths = [c[0] for c in app.calls]
    assert paths.index("/api/public/edit-output") < len(paths) - 1
    assert app.calls[-1][1]["stage"] == "completed" and app.calls[-1][1]["percent"] == 100


def test_a_large_video_goes_up_in_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "SINGLE_PUT_MAX", 10)
    monkeypatch.setattr(jobs.time, "sleep", lambda s: None)
    calls, parts, fail = [], {}, [True]

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def go(self):
            q = dict(p.split("=", 1) for p in self.path.split("?")[1].split("&"))
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            calls.append((self.command, q.get("action"), q["pass"]))
            code, out = 200, {}
            if q.get("action") == "create":
                out = {"uploadId": "id/+="}
            elif self.command == "PUT":
                assert q["uploadId"] == "id%2F%2B%3D"
                if q["part"] == "2" and fail:
                    code = 503
                    fail.clear()
                parts[int(q["part"])] = body
                out = {"partNumber": int(q["part"]), "etag": "e" + q["part"]}
            else:
                assert json.loads(body)["parts"] == [{"partNumber": n, "etag": f"e{n}"} for n in (1, 2, 3)]
                out = {"size": sum(map(len, parts.values()))}
            b = json.dumps(out).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        do_PUT = do_POST = go

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_port}"
    video = tmp_path / "v.mp4"
    video.write_bytes(bytes(range(25)))
    reports = []
    monkeypatch.setattr(jobs, "load_job", lambda pid: jobs.parse_payload(payload(base)))
    monkeypatch.setattr(jobs, "report", lambda job, *a: reports.append(a))
    monkeypatch.setattr(jobs, "post_retry", lambda *a, **k: (200, {
        "upload_url": f"{base}/single", "multipart": {"url": f"{base}/mpu/x?pass=p", "part_size": 10}}))
    jobs.deliver(PID, video, "done")
    srv.shutdown()
    assert b"".join(parts[n] for n in (1, 2, 3)) == bytes(range(25))
    assert [c[0] for c in calls] == ["POST", "PUT", "PUT", "PUT", "PUT", "POST"] and reports[-1][0] == "completed"


def test_state_pull_without_parent_is_none_and_zip_traversal_is_refused(app, tmp_path, monkeypatch):
    jobs.save_job(jobs.parse_payload(payload(app.base)))
    assert jobs.state_pull(PID, log=lambda *_: None) is None
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../evil.txt", "x")
    monkeypatch.setattr(jobs, "post_retry", lambda url, auth, body, tries=3: (200, {"download_url": "x"}))
    monkeypatch.setattr(jobs, "_download", lambda url, dest, size: dest.write_bytes(bad.read_bytes()))
    with pytest.raises(P1MError, match="unsafe path"):
        jobs.state_pull(PID, log=lambda *_: None)
    assert not (tmp_path / "jobs" / "evil.txt").exists()


def test_worker_heartbeat_claim_and_dry_run_saves_the_job_without_secrets_in_logs(app):
    app.queue.append(payload(app.base))
    lines = []
    w = W.Worker({"P1M_WORKER_TOKEN": WTOKEN, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": app.base},
                 dry_run=True, log=lines.append)
    w.loop(once=True)
    paths = [c[0] for c in app.calls]
    assert paths[:2] == ["/api/public/worker-heartbeat", "/api/public/worker-claim"]
    assert app.calls[0][1]["status"] == "idle" and app.calls[0][1]["machine_id"] == "studio-pc"
    assert (jobs.job_dir(PID) / "payload.json").exists() and (jobs.job_dir(PID) / "job.json").exists()
    assert TOKEN not in (jobs.job_dir(PID) / "job.json").read_text()
    assert not any(TOKEN in ln or WTOKEN in ln for ln in lines)


def test_worker_drains_the_queue_without_waiting_between_jobs(app, monkeypatch):
    app.queue += [payload(app.base), payload(app.base, project_id="99999999-2222-3333-4444-555555555555")]
    ran, slept = [], []
    monkeypatch.setattr(W.time, "sleep", slept.append)
    w = W.Worker({"P1M_WORKER_TOKEN": WTOKEN, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": app.base},
                 log=lambda *a: None)
    monkeypatch.setattr(w, "ready", lambda: True)
    monkeypatch.setattr(W, "find_claude", lambda env: "claude")
    monkeypatch.setattr(w, "_run", lambda d, cmd, name, *a: ran.append(name) or 0)
    w.loop(once=True)
    assert ran == ["claude.log", "claude.log"] and not app.queue and not slept
    paths = [c[0].rsplit("-", 1)[-1] for c in app.calls]
    assert paths == ["heartbeat", "claim"] * 3 + ["claim"]       # idle beat before every claim; last claim is empty
    assert app.calls[-1][0] == "/api/public/research-claim"       # then, idle, it asks for a reel to measure
    assert all(c[1]["status"] == "idle" for c in app.calls if c[0].endswith("heartbeat"))


def test_worker_with_a_wrong_token_never_claims(app):
    lines = []
    W.Worker({"P1M_WORKER_TOKEN": "d" * 64, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": app.base},
             dry_run=True, log=lines.append).loop(once=True)
    assert [c[0] for c in app.calls] == ["/api/public/worker-heartbeat"]
    assert any("heartbeat refused (HTTP 401)" in ln for ln in lines)


def test_worker_without_a_signed_in_claude_stays_offline(app, monkeypatch):
    monkeypatch.setattr(W, "find_claude", lambda env: None)
    app.queue.append(payload(app.base))
    lines = []
    W.Worker({"P1M_WORKER_TOKEN": WTOKEN, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": app.base},
             log=lines.append).loop(once=True)
    # one heartbeat says what this PC can run; this (older) app can't route by it, so the PC goes offline
    assert [c[0] for c in app.calls] == ["/api/public/worker-heartbeat"] and app.queue
    assert app.calls[0][1]["capabilities"] == ["manual_edit"]
    assert any("staying offline" in ln for ln in lines)


def test_worker_without_claude_takes_only_manual_edits_when_the_app_routes_by_capability(app, monkeypatch):
    monkeypatch.setattr(W, "find_claude", lambda env: None)
    app.filters = True
    app.queue += [payload(app.base), payload(app.base, job="manual_edit", manual_edit={"base_version": 2, "steps": []})]
    ran = []
    w = W.Worker({"P1M_WORKER_TOKEN": WTOKEN, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": app.base},
                 log=lambda *a: None)
    monkeypatch.setattr(w, "_run", lambda d, cmd, name, *a: ran.append(name) or 0)
    w.loop(once=True)
    assert [c[0] for c in app.calls] == (["/api/public/worker-heartbeat", "/api/public/worker-claim"] * 2
                                         + ["/api/public/research-claim"])   # idle: ask for a reel to measure
    assert app.calls[1][1]["capabilities"] == ["manual_edit"]
    assert ran == ["manual.log"] and app.queue[0]["job"] == "video_edit"      # the AI edit stays for the cloud


def test_worker_env_requires_a_token(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "ENV_FILE", tmp_path / ".env.worker")
    monkeypatch.delenv("P1M_WORKER_TOKEN", raising=False)
    with pytest.raises(P1MError, match="no worker token"):
        W.load_env()


def test_my_track_music_clip_is_parsed_kept_out_of_footage_and_never_public():
    p = {"job": "video_edit", "payload_version": 2, "project_id": PID,
         "progress_reporting": {"headers": {"Authorization": f"Bearer {TOKEN}"}},
         "clips": [{"order": 1, "name": "a.mov", "kind": "footage", "url": "https://x/a?token=SECRET"},
                   {"order": 2, "name": "beat.mp3", "kind": "music", "url": "https://x/m?token=SECRET", "size": 9}],
         "output": {"music": "my_track", "music_license": "CC BY 4.0 - Someone"}}
    job = jobs.parse_payload(p)
    assert [c["name"] for c in job.clips] == ["a.mov"]
    assert job.output["track"]["name"] == "beat.mp3"
    assert "SECRET" not in json.dumps(job.public())


def test_broll_clips_stay_out_of_the_main_cut_and_land_in_their_own_folder(app, tmp_path, monkeypatch):
    p = payload(app.base)
    p["clips"] += [{"order": 3, "name": "belt tie.mov", "kind": "footage", "role": "broll", "url": f"{app.base}/f/3"}]
    job = jobs.parse_payload(p)
    assert [c["name"] for c in job.clips] == ["Intro", "Outro"]
    assert [c["name"] for c in job.broll] == ["belt tie.mov"]
    assert "/f/" not in json.dumps(job.public())
    got = []
    monkeypatch.setattr(jobs, "_download", lambda url, dest, size: (got.append(url), dest.write_bytes(b"x")))
    files = jobs.download_broll(job, tmp_path, log=lambda *a: None)
    assert [f.relative_to(tmp_path).as_posix() for f in files] == ["broll/01_belt_tie.mov"]
    jobs.download_broll(job, tmp_path, log=lambda *a: None)           # already there: not downloaded again
    assert got == [f"{app.base}/f/3"]
    p["clips"] = [c for c in p["clips"] if c.get("role") == "broll"]
    p["footage"] = []
    with pytest.raises(P1MError, match="no footage"):
        jobs.parse_payload(p)


def test_manual_edit_payload_runs_without_claude(app, monkeypatch):
    steps = [{"op": "set_caption_text", "args": {"item_id": "cap1", "words": ["hi"]}}]
    p = payload(app.base, job="manual_edit", manual_edit={"base_version": 7, "steps": steps})
    job = jobs.parse_payload(p)
    assert job.manual["base_version"] == 7 and job.public()["manual_edit"] == {"base_version": 7, "steps": 1}
    assert jobs.parse_payload(payload(app.base)).manual is None
    monkeypatch.setattr(W, "find_claude", lambda env: None)           # Claude isn't needed for a manual edit
    ran = []
    w = W.Worker({"P1M_WORKER_TOKEN": WTOKEN, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": app.base},
                 log=lambda *a: None)
    monkeypatch.setattr(w, "_run", lambda d, cmd, name, *a: ran.append((cmd[-3:], name)) or 0)
    assert w.run_job(p) == 0
    assert ran == [(["job", "manual", PID], "manual.log")]


def test_manual_edit_works_in_its_workspace_folder(app):
    ws = {"project_id": "1234abcd-0000-0000-0000-000000000000", "project_name": "Spring Promo - revision 1"}
    p = payload(app.base, job="manual_edit", project_name="Spring Promo - manual edit 1",
                manual_edit={"base_version": 3, "steps": [], "workspace": ws})
    assert jobs.parse_payload(p).slug == "spring-promo-revision-1-1234abcd"
    p["manual_edit"].pop("workspace")
    assert jobs.parse_payload(p).slug == f"spring-promo-manual-edit-1-{PID[:8]}"
    assert jobs.parse_payload(payload(app.base)).slug == f"spring-promo-{PID[:8]}"   # normal jobs unchanged


def test_client_edits_on_the_pc_use_the_client_api_key_only_when_there_is_one(app, monkeypatch):
    monkeypatch.setattr(W, "find_claude", lambda env: "claude")
    ran = []

    def worker(**env):
        w = W.Worker({"P1M_WORKER_TOKEN": WTOKEN, "P1M_WORKER_MACHINE": "studio-pc", "P1M_APP_URL": app.base, **env},
                     log=lambda *a: None)
        monkeypatch.setattr(w, "ready", lambda: True)
        monkeypatch.setattr(w, "_run", lambda d, cmd, name, extra=None, *a: ran.append((cmd, extra)) or 0)
        return w
    w = worker(P1M_CLIENT_API_KEY="sk-ant-x", P1M_CLIENT_BUDGET_USD="4")
    w.run_job(payload(app.base, client_edit=True))
    cmd, extra = ran[-1]
    assert cmd[-2:] == ["--max-budget-usd", "4.00"] and extra["ANTHROPIC_API_KEY"] == "sk-ant-x"
    w.run_job(payload(app.base))                                     # the owner's own edit: their Claude plan
    assert ran[-1][1] is None and "--max-budget-usd" not in ran[-1][0]
    worker().run_job(payload(app.base, client_edit=True))            # no key set: as before
    assert ran[-1][1] is None


def test_report_leaves_the_last_accepted_stage_for_the_runner(app):
    job = jobs.parse_payload(payload(app.base))
    jobs.report(job, "footage", "x")                                 # no job folder yet: nothing written
    assert not jobs.job_dir(PID).exists()
    jobs.save_job(job)
    jobs.report(job, "rendering", "x")
    assert json.loads((jobs.job_dir(PID) / "last_report.json").read_text()) == {"stage": "rendering"}
