"""End-to-end render tests (slow-ish: each renders a few seconds of video)."""
import json
import subprocess

import numpy as np
import pytest
from click.testing import CliRunner

from p1m import testmedia as tm
from p1m.media.probe import probe
from p1m.plan import build_timeline, load_preset
from p1m.render.audio import SR, duck_envelope
from p1m.render.pipeline import render
from p1m.render.validate import validate_output
from p1m.timeline import ops
from p1m.timeline.schema import Timeline
from p1m.util import P1MError, ffmpeg_base, run

pytestmark = pytest.mark.slow


def frame_at(path, t, w, h):
    out = run(ffmpeg_base() + ["-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1", "-f", "rawvideo",
                               "-pix_fmt", "rgb24", "-"]).stdout
    return np.frombuffer(out, np.uint8).reshape(h, w, 3).astype(np.int16)


@pytest.fixture(scope="module")
def planned(media, transcript):
    info = probe(media["talk"])
    src = {"talk": {"original": str(media["talk"]), "duration": info["duration"], "probe": info, "has_audio": True}}
    tl, _ = build_timeline("t", src, {"talk": transcript}, load_preset("talking_head_high_retention"),
                           music=str(media["music"]))
    tl = ops.add_sfx(tl, str(media["whoosh"]), 1.0, tag="whoosh", reason="test")
    return tl, {"talk": info}


def test_plan_is_purposeful(planned):
    tl, _ = planned
    assert all(m.reason for m in tl.camera)
    assert any(m.reason.startswith("emphasis on '$1.2'") for m in tl.camera)
    assert tl.camera[0].kind == "progressive" and tl.camera[0].start == 0.0
    assert "um" not in [w.text for i in tl.captions.items for w in i.words]


def test_draft_render_end_to_end(planned, media, tmp_path):
    tl, info = planned
    res = render(tl, tmp_path / "draft.mp4", media["dir"], mode="draft", source_info=info, log=lambda *a: None)
    assert res["validation"]["ok"], res["validation"]
    for ext in (".ass", ".srt", ".vtt", ".render.json"):
        assert (tmp_path / f"draft{ext}").exists()
    v = probe(tmp_path / "draft.mp4")["video"]
    assert (v["width"], v["height"]) == (540, 960)

    # captions are burned in: compare with the same timeline without captions
    nocap = Timeline.model_validate({**tl.model_dump(), "captions": {**tl.captions.model_dump(), "enabled": False}})
    res2 = render(nocap, tmp_path / "nocap.mp4", media["dir"], mode="draft", source_info=info, log=lambda *a: None)
    it = tl.captions.items[1]
    t = (it.start + it.end) / 2
    a, b = frame_at(tmp_path / "draft.mp4", t, 540, 960), frame_at(tmp_path / "nocap.mp4", t, 540, 960)
    diff = np.abs(a - b).sum(axis=2) > 120
    rows = np.where(diff.sum(axis=1) > 25)[0]  # rows crossed by caption glyphs (ignores codec noise)
    assert len(rows) > 15 and 0.5 * 960 < np.median(rows) < 0.8 * 960  # text appears around position_y

    # camera: inside a punch-in the frame differs from the no-camera render, outside it matches
    nocam = Timeline.model_validate({**nocap.model_dump(), "camera": []})
    render(nocam, tmp_path / "nocam.mp4", media["dir"], mode="draft", source_info=info, log=lambda *a: None,
           validate=False)
    punch = next(m for m in tl.camera if m.kind == "punch_in" and m.reason.startswith("emphasis"))
    tin = (punch.start + punch.end) / 2
    d_in = np.abs(frame_at(tmp_path / "nocap.mp4", tin, 540, 960) - frame_at(tmp_path / "nocam.mp4", tin, 540, 960)).mean()
    gaps = [t for t in np.arange(0.2, tl.duration, 0.1) if all(not (m.start - 0.05 <= t < m.end + 0.05) for m in tl.camera)]
    assert gaps, "expected some time without camera moves"
    d_out = np.abs(frame_at(tmp_path / "nocap.mp4", gaps[0], 540, 960) - frame_at(tmp_path / "nocam.mp4", gaps[0], 540, 960)).mean()
    assert d_in > 5 and d_out < 2


def test_duck_envelope_depth():
    t = np.arange(4 * SR) / SR
    speech = np.where((t > 1) & (t < 2.5), 0.3 * np.sin(2 * np.pi * 200 * t), 0.0).astype(np.float32)
    env = duck_envelope(np.stack([speech, speech], 1), depth_db=10, attack_ms=20, release_ms=300)
    g = 20 * np.log10(env)
    assert abs(g[int(0.5 * SR)]) < 0.1                 # no ducking before speech
    assert abs(g[int(1.8 * SR)] + 10) < 0.3            # fully ducked during speech
    assert g[int(3.9 * SR)] > -0.5                     # released after


def test_final_render_other_aspects_and_lut(media, transcript, tmp_path):
    info = probe(media["talk"])
    base = {"project": "t", "sources": {"talk": {"path": str(media["talk"]), "duration": 12.0}},
            "clips": [{"id": "a", "source": "talk", "src_in": 3.0, "src_out": 5.0}],
            "export": {"preset": "veryfast"}}
    # 4:5 portrait final
    tl = Timeline.model_validate({**base, "output": {"width": 1080, "height": 1350, "fps": 25}})
    res = render(tl, tmp_path / "final45.mp4", media["dir"], mode="final", source_info={"talk": info},
                 log=lambda *a: None)
    assert res["validation"]["ok"], res["validation"]
    v = probe(tmp_path / "final45.mp4")["video"]
    assert (v["width"], v["height"], v["fps"]) == (1080, 1350, 25.0)
    # input LUT (simulated log->709 conversion): a red-boosting cube must make the image redder
    cube = tmp_path / "red.cube"
    n = 9
    lines = ["LUT_3D_SIZE 9"]
    for b in range(n):
        for g in range(n):
            for r in range(n):
                lines.append(f"{min(1, r / (n - 1) * 1.5):.4f} {g / (n - 1):.4f} {b / (n - 1):.4f}")
    cube.write_text("\n".join(lines))
    tl16 = Timeline.model_validate({**base, "output": {"width": 640, "height": 360, "fps": 30}})
    plain = render(tl16, tmp_path / "plain.mp4", media["dir"], mode="final", source_info={"talk": info},
                   log=lambda *a: None, validate=False)
    lut_tl = ops.set_input_lut(tl16, "talk", str(cube))
    render(lut_tl, tmp_path / "lut.mp4", media["dir"], mode="final", source_info={"talk": info}, log=lambda *a: None,
           validate=False)
    a, b = frame_at(tmp_path / "plain.mp4", 1.0, 640, 360), frame_at(tmp_path / "lut.mp4", 1.0, 640, 360)
    assert b[..., 0].mean() > a[..., 0].mean() + 15 and abs(b[..., 1].mean() - a[..., 1].mean()) < 4


def test_colour_matrix_is_bt709(media, tmp_path):
    """Grey/colour patches must survive decode->render->encode without a BT.601/709 shift."""
    src = tmp_path / "bars.mp4"
    run(ffmpeg_base() + ["-f", "lavfi", "-i", "color=c=0x3366CC:s=1280x720:d=1,format=rgb24",
                         "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "1",
                         "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
                         "-color_trc", "bt709", "-c:v", "libx264", "-crf", "1", "-c:a", "aac", str(src)])
    info = probe(src)
    tl = Timeline.model_validate({"project": "t", "output": {"width": 640, "height": 360},
                                  "sources": {"b": {"path": str(src), "duration": info["duration"]}},
                                  "clips": [{"id": "a", "source": "b", "src_in": 0, "src_out": 0.9}]})
    render(tl, tmp_path / "o.mp4", tmp_path, mode="final", source_info={"b": info}, log=lambda *a: None, validate=False)
    px = frame_at(tmp_path / "o.mp4", 0.4, 640, 360)[180, 320]
    assert np.abs(px - np.array([0x33, 0x66, 0xCC])).max() <= 4


def test_validation_catches_bad_output(tmp_path):
    bad = tmp_path / "bad.mp4"
    run(ffmpeg_base() + ["-f", "lavfi", "-i", "color=black:s=540x960:d=2", "-f", "lavfi",
                         "-i", "sine=f=440:d=2,volume=40", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                         "-shortest", str(bad)])
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "x.mp4"}},
                                  "clips": [{"id": "a", "source": "s", "src_in": 0, "src_out": 3}]})
    rep = validate_output(bad, tl, 1080, 1920)
    failed = {c["name"] for c in rep["checks"] if not c["ok"]}
    assert not rep["ok"]
    assert {"resolution", "duration", "no_blank_frames", "no_clipping"} <= failed


def test_preflight_reports_missing_assets(tmp_path):
    tl = Timeline.model_validate({"project": "t", "sources": {"s": {"path": "missing.mp4"}},
                                  "clips": [{"id": "a", "source": "s", "src_in": 0, "src_out": 3}],
                                  "audio": {"sfx": [{"id": "x", "path": "nope.wav", "at": 1}]}})
    with pytest.raises(P1MError, match="missing.mp4.*nope.wav|nope.wav"):
        render(tl, tmp_path / "o.mp4", tmp_path, log=lambda *a: None)


def test_cli_full_workflow(media, transcript, tmp_path, monkeypatch):
    import p1m.project as pp
    from p1m.cli import main
    from p1m.util import write_json
    monkeypatch.setattr(pp, "PROJECTS_ROOT", tmp_path / "projects")
    r = CliRunner()

    def ok(*args):
        res = r.invoke(main, list(args), catch_exceptions=False)
        assert res.exit_code == 0, res.output
        return res.output

    ok("init", "Listing 42")
    ok("ingest", "listing-42", str(media["talk"]), "--proxy-height", "360")
    tf = write_json(tmp_path / "tr.json", transcript)
    ok("transcribe", "listing-42", "--import", str(tf), "--source", "talk")
    out = ok("analyze", "listing-42", "--sheet-frames", "4")
    assert "fillers=2 retakes=1" in out  # "um" (high) + leading "So" (low confidence)
    out2 = ok("analyze", "listing-42", "--sheet-frames", "4")
    assert "cached" in out2
    ok("plan", "listing-42", "--music", str(media["music"]), "--music-license", "test")
    out = ok("timeline", "apply", "listing-42", "zoom_on_word", '{"query": "ocean views", "kind": "push_in"}',
             "-m", "Add a subtle zoom when the agent mentions the views")
    assert "saved v2" in out and "+ .camera" in out
    ok("timeline", "apply", "listing-42", "set_caption_style", '{"mode": "phrase", "uppercase": false}')
    assert "v3" in ok("timeline", "history", "listing-42")
    assert "ocean views" in ok("timeline", "find", "listing-42", "ocean views")
    out = ok("render", "listing-42")
    assert "validation" not in out or "FAILED" not in out
    proj = tmp_path / "projects" / "listing-42"
    assert (proj / "renders" / "previews" / "listing-42_v0003_draft.mp4").exists()
    ok("captions", "listing-42")
    assert (proj / "exports" / "listing-42_v0003.srt").exists()
    ok("validate", str(proj / "renders" / "previews" / "listing-42_v0003_draft.mp4"), "--project", "listing-42")
    # Remotion sync writes a timeline the preview can load, with every media path linked into public/
    import p1m.cli as cli
    monkeypatch.setattr(cli, "ENGINE_ROOT", tmp_path / "engine")
    ok("remotion-sync", "listing-42")
    pub = tmp_path / "engine" / "remotion" / "public"
    synced = json.loads((pub / "timeline.json").read_text())
    assert synced["sources"]["talk"]["width"] == 1280
    for p in [synced["sources"]["talk"]["proxy"]] + [m["path"] for m in synced["audio"]["music"]]:
        assert (pub / p).exists()


@pytest.mark.parametrize("out_size,mode,focus", [((1080, 1920), "cover", (0.5, 0.5)),
                                                  ((1080, 1920), "cover", (0.15, 0.5)),
                                                  ((1080, 1350), "cover", (0.7, 0.4)),
                                                  ((1080, 1920), "contain", (0.5, 0.5))])
@pytest.mark.parametrize("quality", ["draft", "final"])
def test_visible_window_crop_is_pixel_identical(planned, media, out_size, mode, focus, quality):
    """Decoding only the camera's visible window (perf) must give the same frames as full decode: bit-exact
    for drafts (bilinear); finals (bicubic) may differ by 1 LSB on a few pixels because OpenCV's fixed-point
    cubic path rounds differently when the source origin moves — geometry is identical."""
    from p1m.render.pipeline import make_resolver
    from p1m.render.video import FrameRenderer
    tl, info = planned
    w, h = out_size
    d = tl.model_dump()
    d["output"].update(width=w, height=h)
    for c in d["clips"]:
        c["reframe"].update(mode=mode, focus=focus)
    tl2 = Timeline.model_validate(d)
    res = make_resolver(media["dir"])
    a = FrameRenderer(tl2, res, info, w, h, use_proxies=False, quality=quality, crop=True).clip_frames()
    b = FrameRenderer(tl2, res, info, w, h, use_proxies=False, quality=quality, crop=False).clip_frames()
    n = 0
    for (ia, fa), (ib, fb) in zip(a, b):
        assert ia == ib
        if n % 7 == 0:  # sample frames across hook push-in, punch-ins and jump-cut reframes
            d = np.abs(fa.astype(int) - fb.astype(int))
            if quality == "draft":
                assert d.max() == 0, (ia, int(d.max()))
            else:
                assert d.max() <= 1 and (d.max(axis=2) > 0).mean() < 0.01, (ia, int(d.max()))
        n += 1
        if n > 120:
            break
    assert n > 100


@pytest.fixture(scope="module")
def hlg_clip(tmp_path_factory):
    """Synthetic iPhone-style HDR clip: HEVC 10-bit, BT.2020 + HLG tags, rotated -90 (portrait)."""
    d = tmp_path_factory.mktemp("hdr")
    flat, p = d / "flat.mov", d / "hlg.mov"
    run(ffmpeg_base() + ["-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=1",
                         "-vf", "setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc:range=tv",
                         "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-x265-params", "log-level=error",
                         "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", str(flat)])
    # rotation lives in the container's display matrix (as on iPhone files): add it with a stream-copy remux
    run(ffmpeg_base() + ["-display_rotation", "90", "-i", str(flat), "-c", "copy", str(p)])
    return p


@pytest.mark.parametrize("engine", ["libplacebo", "zscale"])
def test_hdr_to_sdr_input_transform(hlg_clip, monkeypatch, engine):
    """HLG sources convert to SDR BT.709 at decode (GPU libplacebo, or CPU zscale fallback); rotation honoured."""
    from p1m.env import gpu
    from p1m.media.probe import detect_color_profile
    from p1m.render import video
    from p1m.render.pipeline import make_resolver
    info = probe(hlg_clip)
    assert detect_color_profile(hlg_clip, info)["profile"] == "hlg"
    assert (info["video"]["width"], info["video"]["height"]) == (360, 640)  # rotation swaps dimensions
    if engine == "libplacebo" and not gpu.libplacebo_available():
        pytest.skip("no Vulkan/libplacebo on this machine")
    monkeypatch.setattr(video, "libplacebo_available", lambda: engine == "libplacebo")
    base = {"project": "t", "output": {"width": 360, "height": 640, "fps": 30},
            "clips": [{"id": "c1", "source": "s", "src_in": 0, "src_out": 0.5}]}
    frames = {}
    for tr in (None, "hdr_to_sdr"):
        tl = Timeline.model_validate({**base, "sources": {"s": {"path": str(hlg_clip), "input_transform": tr}}})
        fr = video.FrameRenderer(tl, make_resolver(hlg_clip.parent), {"s": info}, 360, 640, use_proxies=False)
        frames[tr] = np.stack([f for _, f in fr.clip_frames()])
    assert frames[None].shape == frames["hdr_to_sdr"].shape == (15, 640, 360, 3)
    diff = np.abs(frames[None].astype(int) - frames["hdr_to_sdr"].astype(int)).mean()
    assert diff > 4, diff  # the conversion really changed the picture
    vf = video.decode_filter(360, 640, 30, info["video"], None, hdr=engine)
    if engine == "libplacebo":
        assert "setparams=color_primaries=bt2020:color_trc=arib-std-b67" in vf and "tonemapping=bt.2390" in vf
    else:
        assert "zscale=tin=arib-std-b67:min=bt2020nc:pin=bt2020" in vf and "tonemap=tonemap=mobius" in vf


def test_plan_end_hold_and_hdr_flag(media, transcript):
    info = probe(media["talk"])
    src = {"talk": {"original": str(media["talk"]), "duration": info["duration"], "probe": info, "has_audio": True,
                    "color": {"profile": "hlg", "source": "stream-tags"}}}
    preset = load_preset("luxury_agent_reel")
    tl, _ = build_timeline("t", src, {"talk": transcript}, preset)
    assert tl.sources["talk"].input_transform == "hdr_to_sdr"
    last_word_end = max(w["end"] for s in transcript["segments"] for w in s["words"])
    assert tl.clips[-1].src_out == pytest.approx(min(info["duration"], last_word_end + 0.12 + 0.6), abs=0.15)
    assert tl.captions.items[-1].end == pytest.approx(tl.duration, abs=1e-3)
    src["talk"]["color"] = {"profile": "possible-log", "source": "luma-heuristic"}
    tl2, _ = build_timeline("t", src, {"talk": transcript}, preset)
    assert tl2.sources["talk"].input_transform is None  # never on a guess
