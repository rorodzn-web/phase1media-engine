"""Editing-plan generator: turns analysed footage + a style preset into a first-cut timeline.

The planner only makes decisions it can justify from data: dialogue cuts come from the transcript
analysis, every camera move carries a reason (hook, emphasis, jump-cut disguise), and sound effects are
used sparingly. Claude (or you) then refines the result through targeted timeline operations."""
from __future__ import annotations

import json
from pathlib import Path

from .analysis.dialogue import analyze_dialogue
from .captions.build import DEFAULT_EMPHASIS, rebuild_captions
from .project import LIBRARY_ROOT, PRESETS_ROOT
from .timeline.schema import CameraMove, Timeline
from .util import P1MError, read_json


def load_preset(name: str) -> dict:
    p = Path(name)
    if not p.exists():
        p = PRESETS_ROOT / f"{name}.json"
    if not p.exists():
        avail = ", ".join(sorted(x.stem for x in PRESETS_ROOT.glob("*.json")))
        raise P1MError(f"Unknown preset '{name}'. Available: {avail}")
    return read_json(p)


def sfx_search(tags: list[str], root: Path | None = None) -> list[dict]:
    root = root or (LIBRARY_ROOT / "sfx")
    idx = root / "index.json"
    if not idx.exists():
        return []
    items = json.loads(idx.read_text())
    scored = [(len(set(tags) & set(i["tags"])), i) for i in items]
    return [dict(i, path=str(root / i["file"])) for s, i in sorted(scored, key=lambda x: -x[0]) if s > 0]


def build_clips(sources: dict[str, dict], transcripts: dict[str, dict], pacing: dict) -> tuple[list[dict], dict]:
    clips, reports = [], {}
    for sid, src in sources.items():
        tr = transcripts.get(sid)
        dur = src.get("duration")
        if tr and any(s["words"] for s in tr["segments"]):
            rep = analyze_dialogue(tr, cut_fillers=pacing.get("cut_fillers", True),
                                   cut_low_conf_fillers=pacing.get("cut_low_conf_fillers", False),
                                   cut_retakes=pacing.get("cut_retakes", True), max_gap=pacing.get("max_gap", 0.45),
                                   source_duration=dur)
            reports[sid] = rep
            for r in rep["keep_ranges"]:
                clips.append({"id": f"c{len(clips) + 1:03d}", "source": sid, "src_in": r["start"],
                              "src_out": min(r["end"], dur) if dur else r["end"]})
        else:
            clips.append({"id": f"c{len(clips) + 1:03d}", "source": sid, "src_in": 0.0, "src_out": dur})
    return clips, reports


def plan_camera(tl: Timeline, cam: dict) -> list[dict]:
    """Purposeful camera moves, in priority order: hook push-in, emphasis punch-ins, jump-cut reframes."""
    if cam.get("intensity", 0.5) <= 0:
        return []
    anchor = tuple(cam.get("anchor", (0.5, 0.38)))
    moves: list[dict] = []

    def free(s: float, e: float) -> bool:
        return all(e <= m["start"] or s >= m["end"] for m in moves)

    def add(**kw) -> None:
        kw["start"], kw["end"] = round(kw["start"], 3), round(min(kw["end"], tl.duration), 3)
        if kw["end"] - kw["start"] >= 0.25 and free(kw["start"], kw["end"]):
            kw["id"] = f"cam{len(moves) + 1:03d}"
            CameraMove.model_validate(kw)
            moves.append(kw)

    items = tl.captions.items
    import re as _re
    strong = [(w, it) for it in items for w in it.words if w.emphasis and _re.search(r"\d", w.text)]
    weak = [(w, it) for it in items for w in it.words if w.emphasis and not _re.search(r"\d", w.text)]
    hook = cam.get("hook")
    if hook and items:
        # the hook push-in yields to the first hard fact (number/price) so that it can get a punch-in
        end = min(hook.get("max_duration", 3.5), tl.duration)
        if strong and strong[0][0].start - 0.1 >= 0.8:
            end = min(end, strong[0][0].start - 0.1)
        add(kind="progressive", start=0.0, end=end, from_scale=1.0, to_scale=hook.get("scale", 1.08),
            anchor=anchor, easing="ease_in_out", reason="hook: slow push-in draws the viewer into the opening line")
    emph = cam.get("emphasis")
    if emph:
        accepted: list[float] = []
        for w, it in strong + weak:  # numbers/prices first, then keywords
            if any(abs(w.start - a) < emph.get("min_spacing", 2.5) for a in accepted):
                continue
            s = max(0.0, w.start - 0.04)
            e = min(it.end + emph.get("hold_after", 0.4), s + emph.get("max_hold", 1.8))
            before = len(moves)
            add(kind="punch_in", start=s, end=e, from_scale=1.0, to_scale=emph.get("scale", 1.15),
                anchor=anchor, easing=emph.get("easing", "ease_out"), ramp=emph.get("ramp", 0.12),
                reason=f"emphasis on '{w.text}'")
            if len(moves) > before:
                accepted.append(w.start)
    jc = cam.get("jumpcut_reframe")
    if jc:
        starts = tl.clip_starts()
        for i in range(1, len(tl.clips)):
            same_source = tl.clips[i].source == tl.clips[i - 1].source
            if same_source and i % 2 == 1:
                s, e = starts[i], starts[i] + tl.clips[i].duration
                add(kind="punch_in", start=s, end=e, from_scale=jc.get("scale", 1.08),
                    to_scale=jc.get("scale", 1.08), anchor=anchor, easing="hold", ramp=0.0,
                    reason="alternate framing disguises the jump cut")
    return sorted(moves, key=lambda m: m["start"])


# frame rates a finished video can have; anything faster is halved first (60 -> 30, 50 -> 25, 120 -> 30)
DELIVERY_FPS = (23.976, 24.0, 25.0, 29.97, 30.0)


def delivery_fps(sources: dict[str, dict], clips: list[dict], default: float = 30.0) -> float:
    """The frame rate the footage was filmed at, so no frame is repeated or dropped (24 -> 30 repeats every fifth frame
    and looks uneven). With mixed clips the rate most of the edit was filmed at wins. Webcam-like odd rates keep the
    default."""
    seconds: dict[float, float] = {}
    for c in clips:
        fps = (((sources.get(c["source"]) or {}).get("probe") or {}).get("video") or {}).get("fps") or 0.0
        while fps > 31:
            fps /= 2
        near = min(DELIVERY_FPS, key=lambda r: abs(r - fps))
        rate = near if abs(near - fps) <= 0.3 else default
        seconds[rate] = seconds.get(rate, 0.0) + (c["src_out"] - c["src_in"]) / (c.get("speed") or 1.0)
    return max(seconds, key=seconds.get) if seconds else default


def build_timeline(project_name: str, sources: dict[str, dict], transcripts: dict[str, dict], preset: dict,
                   music: str | None = None, music_license: str | None = None) -> tuple[Timeline, dict]:
    """`sources`: {id: project.json source entry}. Returns (timeline, dialogue reports)."""
    if not sources:
        raise P1MError("No sources to plan from. Ingest footage first.")
    pacing = preset.get("pacing", {})
    clips, reports = build_clips(sources, transcripts, pacing)
    hold = float(pacing.get("end_hold", 0.0))
    if hold > 0 and clips:
        # let the payoff breathe: extend the last shot past the final word by up to `end_hold` seconds of
        # footage that actually exists (never past the source's end)
        last = clips[-1]
        dur = sources.get(last["source"], {}).get("duration") or last["src_out"]
        last["src_out"] = round(min(dur, last["src_out"] + hold), 3)
    out = preset.get("output", {})
    src_refs = {}
    for sid, s in sources.items():
        color = s.get("color") or {}
        src_refs[sid] = {"path": s["original"], "proxy": s.get("proxy"), "duration": s.get("duration"),
                         "fps": ((s.get("probe") or {}).get("video") or {}).get("fps"), "has_audio": s.get("has_audio", True),
                         "color_profile": color.get("profile", "rec709"),
                         # HDR deliverables are SDR: convert only when the stream tags themselves declare HLG/PQ
                         # (never for log, which needs the camera maker's LUT, and never on a heuristic guess)
                         "input_transform": "hdr_to_sdr" if (color.get("profile") in ("hlg", "pq")
                                                             and color.get("source") == "stream-tags") else None}
    data = {
        "project": project_name,
        "output": {"width": out.get("width", 1080), "height": out.get("height", 1920), "fps": delivery_fps(sources, clips, out.get("fps", 30))},
        "sources": src_refs, "clips": clips,
        "captions": {"enabled": preset.get("captions", {}).get("enabled", True),
                     "style": preset.get("captions", {}).get("style", {}), "items": []},
        "audio": {"dialogue": preset.get("audio", {}).get("dialogue", {}), "music": [], "sfx": []},
        "export": preset.get("export", {}),
        "meta": {"preset": preset.get("id"), "message": "auto plan"},
    }
    if music:
        a = preset.get("audio", {})
        data["audio"]["music"].append({"id": "mus001", "path": str(Path(music).resolve()), "start": 0.0,
                                       "gain_db": a.get("music_gain_db", -16), "fade_in": 0.4, "fade_out": 1.5,
                                       "duck": {"enabled": True, "depth_db": a.get("duck_depth_db", 10)},
                                       "license": music_license})
    tl = Timeline.model_validate(data)
    kw = set(preset.get("captions", {}).get("emphasis_keywords", [])) | DEFAULT_EMPHASIS
    tl = rebuild_captions(tl, transcripts, kw)
    d = tl.model_dump()
    if hold > 0 and d["captions"]["items"]:
        d["captions"]["items"][-1]["end"] = round(tl.duration, 3)  # the payoff caption stays through the hold
    d["camera"] = plan_camera(tl, preset.get("camera", {}))
    sfx_cfg = preset.get("audio", {}).get("sfx", {})
    if sfx_cfg.get("on_emphasis_punch"):
        hits = sfx_search(sfx_cfg["on_emphasis_punch"])
        if hits:
            spacing, last = sfx_cfg.get("min_spacing", 6.0), -1e9
            for m in d["camera"]:
                if m["reason"].startswith("emphasis") and m["start"] - last >= spacing:
                    d["audio"]["sfx"].append({"id": f"sfx{len(d['audio']['sfx']) + 1:03d}", "path": hits[0]["path"],
                                              "at": m["start"], "gain_db": sfx_cfg.get("gain_db", -12),
                                              "tag": hits[0]["tags"][0], "reason": f"accent {m['reason']}"})
                    last = m["start"]
    return Timeline.model_validate(d), reports
