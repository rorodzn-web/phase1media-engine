"""Timeline editor (R8, E1): the manual-edit ops, the app-step allow-list, the editor pack and its upload."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from p1m.jobs import editor_pack as EP
from p1m.jobs import manual_edit as ME
from p1m.media.ingest import ingest
from p1m.project import Project
from p1m.render.remux import picture_diff
from p1m.render.segcache import strip_editor_only
from p1m.timeline import ops
from p1m.timeline.schema import Timeline
from p1m.timeline.store import TimelineStore
from p1m.util import P1MError

TOKEN = "a" * 64


def _tl(path="talk.mp4", music=None, sfx=None) -> dict:
    words = [{"text": t, "start": s, "end": s + 0.4} for t, s in (("hello", 0.2), ("wrold", 0.7), ("again", 4.2))]
    d = {"project": "t", "version": 1, "sources": {"talk": {"path": path}},
         "clips": [{"id": "c1", "source": "talk", "src_in": 0, "src_out": 3},
                   {"id": "c2", "source": "talk", "src_in": 4, "src_out": 8}],
         "captions": {"items": [{"id": "cap1", "start": 0.2, "end": 1.1, "words": words[:2]},
                                {"id": "cap2", "start": 4.2, "end": 4.6, "words": words[2:]}]},
         "graphics": [{"id": "g1", "type": "text", "start": 1, "end": 2, "reason": "test",
                       "props": {"spans": [{"text": "BIG", "font": "Anton"}]}}],
         "audio": {"music": [], "sfx": []}}
    if music:
        d["audio"]["music"] = [{"id": "m1", "path": music, "license": "test"}]
    if sfx:
        d["audio"]["sfx"] = [{"id": "s1", "path": sfx, "at": 1.0}]
    return d


def T(**kw) -> Timeline:
    return Timeline.model_validate(_tl(**kw))


# ------------------------------------------------------------------ ops
def test_split_keeps_the_picture_and_refuses_ramps():
    tl = T()
    new = ops.split_clip(tl, "c2", 4.0)                      # c2 starts at 3.0 on the timeline
    assert [c.id for c in new.clips] == ["c1", "c2", "c2_"] or len(new.clips) == 3
    a, b = new.clips[1], new.clips[2]
    assert (a.src_in, a.src_out, b.src_in, b.src_out) == (4, 5.0, 5.0, 8)
    assert new.duration == pytest.approx(tl.duration)
    assert new.captions.items == tl.captions.items
    with pytest.raises(P1MError, match="not inside"):
        ops.split_clip(tl, "c1", 2.99)
    ramped = ops.set_clip_speed(tl, "c1", ramp=[{"u": 0, "speed": 1}, {"u": 0.5, "speed": 3}, {"u": 1, "speed": 1}])
    cut = ops.split_clip(ramped, "c1", 0.4)
    l, r = cut.clips[0], cut.clips[1]
    assert l.duration == pytest.approx(0.4, abs=1e-6) and l.duration + r.duration == pytest.approx(ramped.clips[0].duration)
    assert l.src_out == r.src_in == pytest.approx(ramped.clips[0].src_at(0.4))
    for t in (0.1, 0.3, 0.9, 1.2):                           # every frame shows the same source moment as before
        k = 0 if t < 0.4 else 1
        tau = t - cut.clip_starts()[k]
        assert cut.clips[k].src_at(tau) == pytest.approx(ramped.clips[0].src_at(t), abs=1e-3)
    assert cut.duration == pytest.approx(ramped.duration)


def test_move_clip_takes_its_captions_along():
    new = ops.move_clip(T(), "c2", 0)
    assert [c.id for c in new.clips] == ["c2", "c1"]
    cap2 = next(c for c in new.captions.items if c.words[0].text == "again")
    assert cap2.start == pytest.approx(1.2, abs=0.01)         # was 4.2 s = source 5.2 s; c2 now starts at 0


def test_caption_spelling_fix_keeps_timing_and_style_override_is_validated():
    tl = T()
    new = ops.set_caption_text(tl, "cap1", ["hello", "world"])
    assert [w.text for w in new.captions.items[0].words] == ["hello", "world"]
    assert new.captions.items[0].words[1].start == tl.captions.items[0].words[1].start
    timed = ops.set_caption_timing(new, "cap1", 0.0, 1.8)
    assert timed.captions.items[0].words[1].start == pytest.approx((0.7 - 0.2) * 2, abs=0.01)
    styled = ops.set_caption_item_style(tl, "cap2", {"primary_color": "#FF8A1E", "font_size": 0.09})
    assert styled.captions.items[1].style == {"primary_color": "#FF8A1E", "font_size": 0.09}
    with pytest.raises(P1MError, match="unknown"):
        ops.set_caption_item_style(tl, "cap2", {"colour": "#fff"})
    with pytest.raises(Exception):
        ops.set_caption_item_style(tl, "cap2", {"font_size": 5})


def test_audio_ops_and_editor_only_fields_never_bust_the_picture(media):
    tl = T(music=str(media["music"]), sfx=str(media["whoosh"]))
    new = ops.set_clip_volume(tl, "c1", gain_db=-6, muted=False)
    new = ops.update_music(new, "m1", gain_db=-20, muted=True, lane=2)
    new = ops.update_sfx(new, "s1", at=2.5, gain_db=-18, lane=1)
    new = ops.update_graphic(new, "g1", {"lane": 3})
    assert new.clips[0].gain_db == -6 and new.audio.music[0].muted and new.audio.sfx[0].at == 2.5
    assert picture_diff(tl, new) == []                       # remux-audio is allowed
    assert strip_editor_only(tl.model_dump(mode="json")) == strip_editor_only(
        ops.update_graphic(ops.set_clip_volume(tl, "c1", gain_db=3), "g1", {"lane": 4}).model_dump(mode="json"))
    with pytest.raises(P1MError, match="can't change"):
        ops.update_sfx(tl, "s1", path="x.wav")
    assert ops.remove_sfx(new, "s1").audio.sfx == []


# ------------------------------------------------------------------ allow-list
def test_allow_list_refuses_unknown_ops_paths_and_unlicensed_sounds():
    ok = ME.validate_steps([{"op": "set_caption_text", "args": {"item_id": "cap1", "words": ["a"]}},
                            {"op": "add_camera_move", "args": {"kind": "punch_in", "start": 1, "end": 2}}])
    assert ok[1]["args"]["reason"] == "manual edit"
    bad = [
        ([{"op": "add_graphic", "args": {"element": {}}}], "isn't a timeline-editor"),
        ([{"op": "set_input_lut", "args": {"source": "talk", "lut": "C:/x.cube"}}], "isn't a timeline-editor"),
        ([{"op": "trim_clip", "args": {"clip_id": "c1", "extra": 1}}], "unexpected"),
        ([{"op": "update_graphic", "args": {"id": "g1", "changes": {"props": {"src": "C:/secret.png"}}}}], "file"),
        ([{"op": "update_graphic", "args": {"id": "g1", "changes": {"effect_params": {}}}}], "can't change"),
        ([{"op": "add_sfx", "args": {"sfx": "../../etc/passwd", "at": 1}}], "licensed"),
        ([{"op": "set_caption_style", "args": {"font_file": "x.ttf"}}], "file"),
        ([], "non-empty"),
    ]
    for steps, msg in bad:
        with pytest.raises(P1MError, match=msg):
            ME.validate_steps(steps)
    lib = ME.library_sfx()
    if lib:
        sid = next(iter(lib))
        st = ME.validate_steps([{"op": "add_sfx", "args": {"sfx": sid, "at": 1.5}}])[0]
        assert st["args"]["path"] == f"library/sfx/{sid}"


def test_apply_manual_saves_one_version_and_knows_sound_only(tmp_path, media):
    proj = Project.create("manual", root=tmp_path)
    st = TimelineStore(proj)
    st.save(T(path=str(media["talk"]), sfx=str(media["whoosh"])), "base")
    r = ME.apply_manual(proj, 1, [{"op": "set_clip_volume", "args": {"clip_id": "c1", "gain_db": -4}},
                                  {"op": "update_sfx", "args": {"sfx_id": "s1", "gain_db": -20}}], log=lambda *a: None)
    assert r["version"] == 2 and r["base"] == 1 and not r["picture_changed"] and r["steps"] == 2
    r = ME.apply_manual(proj, 1, [{"op": "set_caption_text", "args": {"item_id": "cap1", "words": ["hi", "there"]}}],
                        log=lambda *a: None)
    assert r["version"] == 3 and r["picture_changed"]
    assert st.load(3).clips[0].gain_db == 0                 # built on v1, not on v2
    with pytest.raises(P1MError):
        ME.apply_manual(proj, 9, [{"op": "remove_clip", "args": {"clip_id": "c1"}}], log=lambda *a: None)
    assert st.head() == 3                                    # a failed edit saves nothing


# ------------------------------------------------------------------ editor pack
def test_editor_pack_has_no_local_paths_and_a_checked_manifest(tmp_path, media):
    proj = Project.create("pack", root=tmp_path)
    ingest(proj, [media["talk"]])
    sid = next(iter(proj.meta["sources"]))
    src = proj.meta["sources"][sid]
    d = _tl(path=src["original"], music=str(media["music"]), sfx=str(media["whoosh"]))
    d["sources"] = {sid: {"path": src["original"], "proxy": src.get("proxy"), "duration": 12.0, "fps": 30}}
    for c in d["clips"]:
        c["source"] = sid
    TimelineStore(proj).save(Timeline.model_validate(d), "base")
    pack = EP.build(proj, log=lambda *a: None)
    man = json.loads((pack / "manifest.json").read_text())
    text = (pack / "timeline.json").read_text() + (pack / "manifest.json").read_text()
    assert str(tmp_path).replace("\\", "/") not in text.replace("\\\\", "/") and str(media["dir"].name) not in text
    tl = json.loads((pack / "timeline.json").read_text())
    assert tl["sources"][sid]["proxy"] == f"proxies/{sid}.mp4" and tl["sources"][sid]["path"] is None
    assert tl["audio"]["music"][0]["path"].startswith("audio/music_")
    assert tl["audio"]["sfx"][0]["path"].startswith("audio/sfx_")
    paths = {a["path"] for a in man["assets"]}
    assert {f"proxies/{sid}.mp4", f"peaks/{sid}.json", f"thumbs/{sid}.jpg", "timeline.json"} <= paths
    assert all(EP.ASSET_RE.match(p) for p in paths)
    assert man["sources"][sid]["thumbs"]["count"] == 12
    pk = json.loads((pack / f"peaks/{sid}.json").read_text())
    assert pk["rate"] == 100 and 1100 <= len(pk["peaks"]) <= 1250 and max(pk["peaks"]) > 0
    assert any(f["family"] == "Anton" for f in man["fonts"])
    for a in man["assets"]:
        assert EP._sha(pack / a["path"]) == a["sha256"]


class FakeApp:
    def __init__(self):
        self.calls, self.stored, self.manifest = [], {}, None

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
                if self.headers.get("Authorization") != f"Bearer {TOKEN}":
                    return self._send(401, {})
                base = f"http://127.0.0.1:{self.server.server_port}"
                if body["op"] == "upload":
                    assert len(body["files"]) <= EP.BATCH
                    return self._send(200, {"uploads": [{"path": f["path"], "upload_url": f"{base}/put/{f['path']}"}
                                                        for f in body["files"]]})
                app.manifest = body["manifest"]
                return self._send(200, {"ok": True, "missing": [a["path"] for a in body["manifest"]["assets"]
                                                                if a["path"] not in app.stored]})

            def do_PUT(self):
                app.stored[self.path.removeprefix("/put/")] = self.rfile.read(int(self.headers["Content-Length"]))
                self._send(200, {})
        return H


def test_pack_upload_against_a_fake_app(tmp_path):
    pack = tmp_path / "pack"
    (pack / "peaks").mkdir(parents=True)
    assets = []
    for i in range(33):
        f = pack / "peaks" / f"s{i}.json"
        f.write_text(json.dumps({"rate": 100, "peaks": [i]}))
        assets.append({"path": f"peaks/s{i}.json", "bytes": f.stat().st_size, "sha256": EP._sha(f),
                       "content_type": "application/json"})
    (pack / "manifest.json").write_text(json.dumps({"timeline_version": 4, "assets": assets}))
    app = FakeApp()
    srv = HTTPServer(("127.0.0.1", 0), app.handler())
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    class J:
        project_id = "p" * 36
        auth = f"Bearer {TOKEN}"
        raw = {"editor_pack": {"url": f"http://127.0.0.1:{srv.server_port}/api/public/editor-pack"}}
    logs = []
    try:
        res = EP.publish(J, pack, log=logs.append)
        assert res == {"uploaded": 34, "missing": []}
        assert app.calls == ["upload", "upload", "commit"] and app.manifest["timeline_version"] == 4
        assert not any(TOKEN in ln or "/put/" in ln for ln in logs)
        J.raw = {}
        assert EP.publish(J, pack, log=lambda *a: None)["skipped"]
    finally:
        srv.shutdown()


def test_editor_parity_fixtures_match_the_engine():
    """The app's TypeScript ops are tested against tests/fixtures/editor_parity.json; it must stay engine truth."""
    import importlib.util
    from pathlib import Path
    from p1m.timeline.batch import apply_batch
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("mk", root / "scripts" / "make_editor_parity_fixtures.py")
    mk = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mk)
    data = json.loads((root / "tests" / "fixtures" / "editor_parity.json").read_text(encoding="utf-8"))
    base = Timeline.model_validate(mk.base())
    assert [c["name"] for c in data["cases"]] == [n for n, _ in mk.CASES]
    for case in data["cases"]:
        tl, _ = apply_batch(base, {}, {"steps": ME.validate_steps(case["steps"])})
        assert json.loads(json.dumps(mk.summary(tl))) == case["expected"], case["name"]


def test_reorder_keeps_every_caption_and_splits_a_caption_across_a_moved_cut():
    tl = T()
    moved = ops.move_clip(tl, "c2", 0)
    assert {c.id for c in moved.captions.items} == {"cap1", "cap2"}
    cut = ops.split_clip(tl, "c1", 0.65)                      # between "hello" and "wrold" (cap1)
    moved = ops.move_clip(cut, cut.clips[1].id, 0)
    ids = [c.id for c in moved.captions.items]
    assert "cap1" in ids and "cap1_2" in ids
    assert all(a.end <= b.start + 1e-6 for a, b in zip(moved.captions.items, moved.captions.items[1:]))
