"""Editor rework R5: `p1m catalog --publish` against a local fake of the app's catalog-sync endpoint."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from p1m.jobs import catalog_sync as C
from p1m.util import P1MError

WTOKEN = "b" * 64


def make_catalog(root, n=2, big=None):
    opts = {"version": 1, "styles": [], "captions": [], "effects": [], "intensity": []}
    for i in range(n):
        pid = f"s{i}"
        prev = {"poster": f"previews/styles/{pid}.jpg", "loop": f"previews/styles/{pid}.mp4",
                "loop_webm": f"previews/styles/{pid}.webm"}
        for rel in prev.values():
            f = root / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"x" * (big if big and rel.endswith(".mp4") else 100 + i))
        opts["styles"].append({"id": pid, "preview": prev})
    (root / "options.json").write_text(json.dumps(opts))
    return opts


class App:
    def __init__(self):
        self.calls, self.stored, self.options = [], {}, None

    def handler(app):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, data):
                b = json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                app.calls.append(body["op"])
                if self.headers.get("Authorization") != f"Bearer {WTOKEN}":
                    return self._send(401, {"error": "Unauthorized"})
                base = f"http://127.0.0.1:{self.server.server_port}"
                if body["op"] == "upload":
                    assert len(body["files"]) <= C.BATCH
                    return self._send(200, {"uploads": [{"path": f["path"], "upload_url": f"{base}/put/{f['path']}"}
                                                        for f in body["files"]]})
                app.options = body["options"]
                refs = [o["preview"][k] for o in body["options"]["styles"] for k in o["preview"]]
                return self._send(200, {"ok": True, "missing": [r for r in refs if r not in app.stored]})

            def do_PUT(self):
                app.stored[self.path.removeprefix("/put/")] = self.rfile.read(int(self.headers["Content-Length"]))
                self._send(200, {})
        return H


@pytest.fixture()
def app():
    a = App()
    srv = HTTPServer(("127.0.0.1", 0), a.handler())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    a.env = {"P1M_APP_URL": f"http://127.0.0.1:{srv.server_port}", "P1M_WORKER_TOKEN": WTOKEN,
             "P1M_WORKER_MACHINE": "studio-pc"}
    yield a
    srv.shutdown()


def test_publish_uploads_every_preview_then_commits_and_skips_unchanged(app, tmp_path):
    make_catalog(tmp_path, n=11)              # 33 files -> two upload batches
    logs = []
    res = C.publish(app.env, root=tmp_path, log=logs.append)
    assert res == {"uploaded": 33, "missing": []}
    assert app.calls == ["upload", "upload", "commit"] and len(app.stored) == 33
    assert not any(WTOKEN in line or "/put/" in line for line in logs)      # no token / signed URL in the log
    app.calls.clear()
    assert C.publish(app.env, root=tmp_path, log=lambda *_: None)["uploaded"] == 0
    assert app.calls == ["commit"]
    (tmp_path / "previews/styles/s3.mp4").write_bytes(b"changed")
    assert C.publish(app.env, root=tmp_path, log=lambda *_: None)["uploaded"] == 1


def test_bad_token_and_bad_files_are_refused(app, tmp_path):
    make_catalog(tmp_path)
    with pytest.raises(P1MError, match="401"):
        C.publish({**app.env, "P1M_WORKER_TOKEN": "c" * 64}, root=tmp_path, log=lambda *_: None)
    big = tmp_path / "big"
    make_catalog(big, n=1, big=C.MAX_BYTES + 1)
    with pytest.raises(P1MError, match="2 MB"):
        C.publish(app.env, root=big, log=lambda *_: None)
    opts = make_catalog(tmp_path / "bad", n=1)
    opts["styles"][0]["preview"]["poster"] = "../secret.jpg"
    with pytest.raises(P1MError, match="rule"):
        C.preview_files(opts, tmp_path / "bad")


def test_real_catalog_passes_the_app_rules():
    if not (C.CATALOG_DIR / "previews" / "styles").exists():
        pytest.skip("previews not built on this machine")
    opts = json.loads((C.CATALOG_DIR / "options.json").read_text(encoding="utf-8"))
    files = C.preview_files(opts)
    assert len(files) == 3 * (len(opts["styles"]) + len(opts["captions"]) + len(opts["effects"])) + len(opts["sounds"])
    assert all(f["content_type"] == "audio/mp4" for f in files if f["path"].startswith("previews/sounds/"))
