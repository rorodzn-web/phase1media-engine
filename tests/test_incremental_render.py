"""P3 incremental rendering: segment keys only change where something visible changed; mask reuse rules."""
import json

from p1m.masking.sam2_masks import find_reusable, mask_key
from p1m.render.segcache import plate_key, segment_plan
from p1m.util import read_json, write_json

FPS = 24.0


def _props(graphics=None, captions=None, camera=None, job_id="p_v0001_final_1080x1920", plate="jobs/plate_x/p.mp4"):
    tl = {"project": "p", "version": 1, "output": {"width": 1080, "height": 1920, "fps": FPS},
          "camera": camera or [], "graphics": graphics or [],
          "captions": {"enabled": True, "style": {"font_size": 0.06}, "items": captions or []},
          "audio": {"sfx": []}, "meta": {}}
    return {"timeline": tl, "job": {"id": job_id, "width": 1080, "height": 1920, "fps": FPS, "frames": 720,
                                    "plate": plate, "subjectFrames": [], "tracks": {}, "fonts": []}}


def _g(id, start, end, text="hi", media=None):
    e = {"id": id, "type": "text", "start": start, "end": end, "props": {"spans": [{"text": text}]}}
    if media:
        e["props"]["src"] = media
    return e


def _keys(props):
    return [s["key"] for s in segment_plan(props, FPS, 720)]   # 30 s -> 8 segments of 96 frames


def test_grid_and_bounds():
    plan = segment_plan(_props(), FPS, 720)
    assert [(s["a"], s["b"]) for s in plan][:2] == [(0, 95), (96, 191)] and plan[-1]["b"] == 719


def test_caption_word_change_touches_only_its_segment():
    caps = [{"start": 1.0, "end": 2.0, "words": [{"text": "hello"}]},
            {"start": 9.0, "end": 10.0, "words": [{"text": "world"}]}]
    a = _keys(_props(captions=caps))
    caps2 = json.loads(json.dumps(caps))
    caps2[1]["words"][0]["text"] = "World"           # 9-10 s -> frames 216-240 -> segment 2 only
    b = _keys(_props(captions=caps2))
    assert [i for i, (x, y) in enumerate(zip(a, b)) if x != y] == [2]


def test_graphic_spanning_a_boundary_touches_both_and_pad_counts():
    a = _keys(_props(graphics=[_g("t1", 3.9, 4.2)]))
    b = _keys(_props(graphics=[_g("t1", 3.9, 4.2, text="changed")]))
    assert [i for i, (x, y) in enumerate(zip(a, b)) if x != y] == [0, 1]
    # an element ending 2 frames before a boundary still reaches into the next segment through the pad
    c = _keys(_props(graphics=[_g("t2", 1.0, 3.92)]))
    d = _keys(_props(graphics=[_g("t2", 1.0, 3.92, text="x")]))
    assert [i for i, (x, y) in enumerate(zip(c, d)) if x != y] == [0, 1]


def test_global_inputs_invalidate_everything_job_id_does_not():
    base = _keys(_props())
    assert all(x != y for x, y in zip(base, _keys(_props(camera=[{"kind": "punch", "start": 1, "end": 2}]))))
    assert all(x != y for x, y in zip(base, _keys(_props(plate="jobs/plate_y/p.mp4"))))
    # a new timeline version renders under a new job id: media links under jobs/<id>/ must not change keys
    m1 = _keys(_props(graphics=[_g("m", 1, 2, media="jobs/p_v0001_final_1080x1920/media/m_card.mp4")]))
    m2 = _keys(_props(graphics=[_g("m", 1, 2, media="jobs/p_v0002_final_1080x1920/media/m_card.mp4")],
                      job_id="p_v0002_final_1080x1920"))
    assert m1 == m2


def test_plate_key_ignores_captions_graphics_audio():
    tl = {"project": "p", "version": 3, "clips": [{"id": "c"}], "camera": [], "graphics": [], "captions": {"items": []},
          "audio": {"sfx": []}, "meta": {}, "export": {"crf": 17, "loudness_lufs": -14}}
    kw = dict(w=1080, h=1920, mode="final", use_proxies=False, intervals=[], mask_dirs=[], tracked={},
              source_fingerprints={"s": "abc"}, analysis_blobs=[b"{}"])
    k = plate_key(tl, **kw)
    tl2 = {**tl, "version": 4, "graphics": [{"id": "x"}], "captions": {"items": [1]}, "audio": {"sfx": [1]},
           "export": {"crf": 17, "loudness_lufs": -16}}
    assert plate_key(tl2, **kw) == k
    assert plate_key({**tl, "camera": [{"kind": "punch"}]}, **kw) != k
    assert plate_key(tl, **{**kw, "intervals": [[1, 2]]}) != k


def _mask(root, fp, t0, t1, model, prompts=None, legacy=False):
    prompts = prompts or [{"t": t0, "box": [0, 0, 1, 1]}]
    d = root / mask_key(fp, t0, t1, FPS, prompts, model, 1280)
    meta = {"t0": t0, "t1": t1, "fps": FPS, "frames": 1, "model": model, "prompts": prompts, "max_side": 1280}
    if not legacy:
        meta["fingerprint"] = fp
    write_json(d / "meta.json", meta)
    return d


def test_mask_reuse_covering_range_and_better_model(tmp_path):
    big = _mask(tmp_path, "fp1", 1.0, 9.0, "large", legacy=True)    # PC cache made before P3 (no fingerprint)
    assert find_reusable(tmp_path, "fp1", 2.0, 5.0, FPS, "small", 1280) == big     # cloud small <- PC large
    assert find_reusable(tmp_path, "fp1", 0.5, 5.0, FPS, "small", 1280) is None    # not covered
    assert find_reusable(tmp_path, "other", 2.0, 5.0, FPS, "small", 1280) is None  # different footage
    assert find_reusable(tmp_path, "fp1", 2.0, 5.0, FPS, "small", 720) is None     # different resolution
    tiny = _mask(tmp_path, "fp2", 1.0, 9.0, "tiny")
    assert find_reusable(tmp_path, "fp2", 2.0, 5.0, FPS, "small", 1280) is None    # never a worse model
    tight = _mask(tmp_path, "fp2", 1.5, 6.0, "small")
    assert find_reusable(tmp_path, "fp2", 2.0, 5.0, FPS, "small", 1280) == tight
    assert tiny.exists()
    assert find_reusable(tmp_path, "fp2", 2.0, 5.0, FPS, "small", 1280, only_picked=True) is None    # may lack a cap
    write_json(tight / "meta.json", {**read_json(tight / "meta.json"), "picked": True})
    assert find_reusable(tmp_path, "fp2", 2.0, 5.0, FPS, "small", 1280, only_picked=True) == tight


def test_plate_key_follows_lut_file_contents(tmp_path):
    lut = tmp_path / "look.cube"
    lut.write_text("LUT_3D_SIZE 2\n0 0 0\n", encoding="utf-8")
    tl = {"project": "p", "clips": [{"id": "c"}], "camera": [], "color": {"lut": str(lut)}, "sources": {}}
    kw = dict(w=1080, h=1920, mode="final", use_proxies=False, intervals=[], mask_dirs=[], tracked={},
              source_fingerprints={}, analysis_blobs=[])
    k = plate_key(tl, **kw)
    lut.write_text("LUT_3D_SIZE 2\n0.1 0 0\n", encoding="utf-8")     # same path, re-tuned grade
    assert plate_key(tl, **kw) != k


def test_exact_pulled_mask_is_used_even_without_cuda(tmp_path):
    """The PC's SAM 2 large masks with owner prompts (pulled with `p1m sync pull --masks`) serve a CPU host as-is:
    the exact cache entry wins before the CPU model fallback, so nothing is recomputed."""
    import pytest
    pytest.importorskip("torch")
    from p1m.masking.sam2_masks import generate
    prompts = [{"t": 1.0, "box": [0.1, 0.3, 0.9, 1.0], "points": [[0.5, 0.42, 1.0]]}]
    pc = _mask(tmp_path, "fp1", 1.0, 4.0, "large", prompts=prompts)
    got = generate(tmp_path / "missing.mov", "fp1", 1.0, 4.0, FPS, prompts, tmp_path, model="large",
                   allow_superset=False, log=lambda *_: None)
    assert got == pc


def test_render_resolves_project_relative_assets(tmp_path):
    from p1m.project import ENGINE_ROOT
    from p1m.render.pipeline import absolutize_assets
    from p1m.timeline.schema import Timeline
    (tmp_path / "audio").mkdir()
    (tmp_path / "audio" / "bells.wav").write_bytes(b"RIFF")
    (tmp_path / "luts").mkdir()
    (tmp_path / "luts" / "look.cube").write_text("LUT_3D_SIZE 2\n")
    tl = Timeline.model_validate({
        "project": "t", "output": {"width": 1080, "height": 1920, "fps": 30},
        "sources": {"a": {"path": "footage/a.mov"}},
        "clips": [{"id": "c1", "source": "a", "src_in": 0, "src_out": 2}],
        "color": {"lut": "luts/look.cube"},
        "audio": {"sfx": [{"id": "s1", "path": "audio/bells.wav", "at": 0.0},
                          {"id": "s2", "path": "library/sfx/real/bass_boom_lordhannes_hit.wav", "at": 1.0}]}})
    out = absolutize_assets(tl, tmp_path)
    assert out.audio.sfx[0].path == str(tmp_path / "audio" / "bells.wav")
    assert out.audio.sfx[1].path == str(ENGINE_ROOT / "library/sfx/real/bass_boom_lordhannes_hit.wav")
    assert out.color.lut == str(tmp_path / "luts" / "look.cube")
    assert out.sources["a"].path == "footage/a.mov"           # sources keep their own resolver


def test_plate_key_follows_the_hdr_converter(monkeypatch):
    from p1m.env import gpu
    kw = dict(w=540, h=960, mode="draft", use_proxies=True, intervals=[], mask_dirs=[], tracked={},
              source_fingerprints={}, analysis_blobs=[])
    hdr = {"sources": {"a": {"path": "a.mov", "input_transform": "hdr_to_sdr"}}, "color": {"apply_input_transforms": True}}
    sdr = {"sources": {"a": {"path": "a.mov"}}, "color": {"apply_input_transforms": True}}
    monkeypatch.setattr(gpu, "libplacebo_available", lambda: True)
    monkeypatch.setattr(gpu, "vulkan_is_software", lambda: False)
    k_placebo, k_sdr = plate_key(hdr, **kw), plate_key(sdr, **kw)
    monkeypatch.setattr(gpu, "libplacebo_available", lambda: False)
    assert plate_key(hdr, **kw) != k_placebo          # zscale frames are never reused as libplacebo frames
    assert plate_key(sdr, **kw) == k_sdr              # SDR edits are unaffected
    monkeypatch.setattr(gpu, "libplacebo_available", lambda: True)
    monkeypatch.setattr(gpu, "vulkan_is_software", lambda: True)
    assert plate_key(hdr, **kw) != k_placebo          # lavapipe frames (no contrast recovery) are kept apart too


def test_software_vulkan_turns_off_contrast_recovery(monkeypatch):
    from p1m.env import gpu
    from p1m.render.video import hdr_to_sdr_chain
    monkeypatch.setattr(gpu, "vulkan_is_software", lambda: False)
    assert "contrast_recovery" not in hdr_to_sdr_chain({}, "libplacebo")[-1]     # the PC's GPU path is unchanged
    monkeypatch.setattr(gpu, "vulkan_is_software", lambda: True)
    assert hdr_to_sdr_chain({}, "libplacebo")[-1].endswith(":contrast_recovery=0")
