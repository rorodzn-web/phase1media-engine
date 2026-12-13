"""KB Fast: a beat-cut action montage (board References/style_boards/DfsCvTYIsVV, skill kb-fast, 2026-12-01).

Measured on the reference: 17 shots per 10 s, median shot 0.42 s (about one beat), cuts on the eighth notes of a
130 BPM track, speed ramps that hang on the peak of an action then whip out, fast ease-out punch-ins (x1.1-1.4 in
3-8 frames) on every action peak, handheld drift, whips that continue the movement, a big final push.
**Owner override: no colour grade from the reference** - KB Fast never applies a LUT or grade.

Two steps, because a montage is built from b-roll rather than cut from a talking head:

1. `assemble(project, shots, ...)` builds the base timeline: one clip per shot, every cut on the eighth-note grid,
   speed ramps baked into the hang shots (the peak lands in the slow part). Shots come from `pick_shots()` (motion
   scores from `p1m.recipes.montage`) or a hand-made list. It writes `kb_shots.json` (each clip's peak in timeline
   time) next to the project.
2. The recipe (`p1m recipe <p> --style kb_fast`) adds the camera (punch-in on every peak, handheld drift, final
   push), whips on about one cut in three (alternating direction) with a whoosh, and nothing else: no captions by
   default, no grade, no texture.

beats.extra (optional) = {"kb_shots": [{"clip_id", "peak", "hang"}], "bpm": 130}; default: the project's
kb_shots.json."""
from __future__ import annotations

import json

from .. import kit
from ..beats import Beats
from ..context import Ctx
from .base import Selection, StyleSpec

HANG_RAMP = [{"u": 0.0, "speed": 1.0}, {"u": 0.4, "speed": 0.25}, {"u": 0.6, "speed": 0.25}, {"u": 1.0, "speed": 2.5}]
# how many eighth notes a shot lasts, by intensity (normal shots cycle through the list; hang shots use `hang`)
LENGTHS = {"light": {"normal": [3, 4, 3], "hang": 6, "breath": 6},
           "balanced": {"normal": [2, 2, 3, 2], "hang": 5, "breath": 4},
           "energetic": {"normal": [2, 1, 2, 2, 1], "hang": 4, "breath": 4}}
PUNCH = {"light": 1.12, "balanced": 1.22, "energetic": 1.3}


def eighth(bpm: float) -> float:
    return 60.0 / bpm / 2


def _mean_speed(ramp: list[dict]) -> float:
    return sum((b["u"] - a["u"]) * (a["speed"] + b["speed"]) / 2 for a, b in zip(ramp, ramp[1:]))


def pick_shots(scores: list, n: int, *, hang_share: float = 0.25) -> list[dict]:
    """From montage ClipScores: drop side pans and static clips, take each clip's best moments (at most 2 per clip,
    so the montage keeps moving between angles), strongest first, and mark the strongest ~quarter as hang shots."""
    pool = []
    for s in scores:
        if s.label in ("side_pan", "static"):
            continue
        for k, m in enumerate(sorted(s.moments, key=lambda m: -m.strength)[:2]):
            pool.append({"name": s.name, "peak": m.t, "strength": m.strength, "rank_in_clip": k,
                         "clip_action": s.action, "clip_dur": s.duration})
    pool.sort(key=lambda p: (p["rank_in_clip"], -p["strength"]))
    chosen = pool[:n]
    chosen.sort(key=lambda p: -p["strength"])
    for i, p in enumerate(chosen):
        p["hang"] = i < max(1, int(len(chosen) * hang_share)) and i % 2 == 0
    return chosen


def order_shots(shots: list[dict]) -> list[dict]:
    """Hook first (the strongest hang), never two shots of the same clip back to back, strongest punch last, a
    breath (one longer shot) at about 60 %."""
    if not shots:
        return shots
    rest = sorted(shots, key=lambda p: -p["strength"])
    hook = next((p for p in rest if p.get("hang")), rest[0])
    rest.remove(hook)
    last = next((p for p in rest if not p.get("hang")), rest[-1]) if rest else None
    if last:
        rest.remove(last)
    out = [hook]
    while rest:                                       # interleave strong / weaker, avoid same-clip neighbours
        cand = [p for p in rest if p["name"] != out[-1]["name"]] or rest
        nxt = cand[0] if len(out) % 2 else cand[len(cand) // 2]
        out.append(nxt)
        rest.remove(nxt)
    if last:
        out.append(last)
    if len(out) > 5:
        out[int(len(out) * 0.6)]["breath"] = True
    return out


def assemble(project, shots: list[dict], *, bpm: float = 130.0, intensity: str = "balanced",
             max_seconds: float | None = None, message: str = "", music: dict | None = None,
             natural_sound_db: float = -14.0) -> dict:
    """Build the KB Fast base timeline from ordered shots ({name|source, peak, hang?, breath?}); every clip lasts a
    whole number of eighth notes, so every cut lands on the grid. Returns {version, kb_shots, duration}.

    music = {"path", "src_in" (a downbeat, e.g. the drop), "license", "gain_db"?}: the montage starts on that beat,
    the track is not ducked (music-led style) and fades out over the last beat. The clips' own sound stays under it
    at `natural_sound_db` (pad hits and breath add texture; ramped clips are muted by the engine)."""
    from ...project import Project
    from ...timeline.schema import Timeline
    from ...timeline.store import TimelineStore
    proj = project if isinstance(project, Project) else Project.open(project)
    st = TimelineStore(proj)
    base = st.load().model_dump(mode="json")
    by_name = {}
    for sid, m in proj.meta["sources"].items():
        by_name[sid] = sid
        by_name[str(m.get("original", "")).replace("\\", "/").split("/")[-1]] = sid
    e = eighth(bpm)
    L = LENGTHS[intensity]
    clips, kb, t, k_norm = [], [], 0.0, 0
    for i, s in enumerate(shots):
        sid = s.get("source") or by_name.get(s["name"])
        if sid is None or sid not in base["sources"]:
            raise KeyError(f"shot {i}: source {s.get('source') or s.get('name')} is not in the base timeline")
        src_dur = float(base["sources"][sid].get("duration") or proj.meta["sources"][sid]["duration"])
        if i == len(shots) - 1:
            n = L["breath"]                                 # the final push gets room
        elif s.get("hang"):
            n = L["hang"]
        elif s.get("breath"):
            n = L["breath"]
        else:
            n = L["normal"][k_norm % len(L["normal"])]
            k_norm += 1
        D = n * e
        if s.get("hang"):
            ms = _mean_speed(HANG_RAMP)
            # source time played at u = 0.5 (middle of the hang) = src_in + D * (0.4 * 0.625 + 0.1 * 0.25)
            src_in = s["peak"] - D * 0.275
            src_len = D * ms
            ramp = HANG_RAMP
            peak_tl = t + 0.5 * D
        else:
            src_in = s["peak"] - 0.7 * D                     # build-up, then cut right after the peak
            src_len = D
            ramp = []
            peak_tl = t + 0.7 * D
        src_in = min(max(0.0, src_in), max(0.0, src_dur - src_len - 0.05))
        clip = {"id": f"k{i + 1:02d}", "source": sid, "src_in": round(src_in, 4),
                "src_out": round(src_in + src_len, 4), "label": s.get("name", sid)}
        if ramp:
            clip["speed_ramp"] = ramp
        clips.append(clip)
        kb.append({"clip_id": clip["id"], "peak": round(peak_tl, 3), "hang": bool(s.get("hang")), "start": round(t, 3),
                   "end": round(t + D, 3)})
        t += D
        if max_seconds and t >= max_seconds:
            break
    base.update(clips=clips, camera=[], graphics=[], masks=[])
    base["captions"]["items"] = []
    base["audio"]["sfx"] = []
    base["audio"]["dialogue"]["gain_db"] = natural_sound_db
    if music:
        if not music.get("license"):
            raise ValueError("music needs its licence text (golden rule 5)")
        base["audio"]["music"] = [{"id": "m1", "path": music["path"], "start": 0.0, "src_in": float(music["src_in"]),
                                   "gain_db": float(music.get("gain_db", -6.0)), "fade_in": 0.0,
                                   "fade_out": round(2 * e, 3), "duck": {"enabled": False},
                                   "license": music["license"]}]
    tl = st.save(Timeline.model_validate(base), message or f"KB Fast base: {len(clips)} shots on a {bpm:g} BPM "
                 f"eighth-note grid ({intensity})")
    (proj.root / "kb_shots.json").write_text(json.dumps({"bpm": bpm, "version": tl.version, "shots": kb}, indent=1),
                                             encoding="utf-8")
    return {"version": tl.version, "kb_shots": kb, "duration": round(t, 3)}


def _shots(ctx: Ctx, beats: Beats) -> tuple[list[dict], float]:
    ex = beats.extra or {}
    if ex.get("kb_shots"):
        return ex["kb_shots"], float(ex.get("bpm", 130))
    p = ctx.project.root / "kb_shots.json"
    if p.exists():
        d = json.loads(p.read_text(encoding="utf-8"))
        return d["shots"], float(d.get("bpm", 130))
    # no montage metadata: treat each clip's middle as its peak (still beat-agnostic)
    out, t = [], 0.0
    for c in ctx.tl.clips:
        out.append({"clip_id": c.id, "peak": t + 0.6 * c.duration, "hang": False, "start": t, "end": t + c.duration})
        t += c.duration
    ctx.notes.append("KB Fast: no kb_shots.json (the montage wasn't built with kb_fast.assemble); punch-ins sit at "
                     "60 % of every clip.")
    return out, 130.0


def before(ctx: Ctx, beats: Beats, sel: Selection) -> None:
    dropped = [e for e in sel.effects if e == "subtle_zoom"]
    if dropped:
        ctx.notes.append("KB Fast has its own punch-ins on every action peak, so Subtle Zoom was left out.")
        sel.effects[:] = [e for e in sel.effects if e != "subtle_zoom"]
    shots, bpm = _shots(ctx, beats)
    p = PUNCH[sel.intensity]
    keys: list[tuple[float, float, str]] = []
    for k, s in enumerate(shots):
        a, b, pk = s["start"], s["end"], s["peak"]
        last = k == len(shots) - 1
        drift = 0.012 if k % 2 else -0.012                    # handheld: the anchor wanders a little per shot
        if last:                                              # big final push (reference: x1.61 over 10 frames)
            keys += [(a + 0.001, 1.0, "linear"), (b - 0.02, max(p + 0.3, 1.5), "ease_in_out")]
            continue
        lead = min(0.2, max(0.08, (pk - a) * 0.6))
        keys += [(a + 0.001, 1.0, "linear"), (max(a + 0.002, pk - lead), 1.0 + (p - 1) * 0.1, "linear"),
                 (min(b - 0.03, pk + 0.03), p, "ease_out"), (b - 0.002, p + 0.03, "linear")]
        s["_drift"] = drift
    keys.sort()
    if len(keys) >= 2:
        ctx.S("add_camera_move", "KB Fast: ease-out punch-in on every action peak, reset on every cut, big final push "
              "(reference: x1.1-1.6, 3-11 frames)", kind="keyframes", start=0.0, end=round(ctx.end, 3),
              keys=[{"t": round(t, 3), "scale": round(s, 3),
                     "anchor": [round(0.5 + (0.012 if i % 8 < 4 else -0.012), 4), 0.45], "easing": e}
                    for i, (t, s, e) in enumerate(keys) if t < ctx.end])
    # whips on about one cut in three, alternating direction, never two in a row; whoosh under each
    n = 0
    for k, s in enumerate(shots[:-1]):
        cut = s["end"]
        if k % 3 == 1:
            kind = "whip_left" if n % 2 == 0 else "whip_right"
            ctx.S("set_transition", f"KB Fast whip at the cut {cut:.2f}s", kind=kind, at=round(cut, 3), duration=0.2)
            kit.whoosh(ctx, cut, -16.0, why=f"whoosh under the whip at {cut:.2f}s")
            n += 1


SPEC = StyleSpec(
    id="kb_fast", label="KB Fast", skill="kb-fast",
    captions_default="none", captions_allowed=["none", "clean_lower_third", "bold_pop", "custom"],
    effects_default=[], before=before, texture=(0.0, 0.0),
)
