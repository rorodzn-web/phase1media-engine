"""Effect options (Step 4 "Effects + transitions", multi-select) and how Intensity scales them.

- Camera: subtle_zoom = punch-ins on the hero words (head-anchored keyframes), pull-outs between.
- Transitions sit on clip boundaries (jump cuts). Several picked kinds rotate across the cuts; Intensity sets
  how many cuts get one (the rest stay hard cuts with a whoosh, as talking heads should) and their duration.
- light_rays: the owner-approved rays on up to 3 accent hero words. speed_ramp: only clips with no speech.
- face_track: the Bold reel's stabilizer look - the nose held at (0.5, 0.44) with 0.4 s smoothing on every camera
  move (lock_face). The layouts are planned on the locked head (Ctx.enable_face_lock, run by styles.base.build
  before the captions), so big words and chin captions stay lined up with the face.
Anything a selection can't do on this footage (no cuts, no b-roll) goes to ctx.notes for the progress report."""
from __future__ import annotations

from . import kit
from .beats import INTENSITY, Beats
from .context import Ctx

TRANSITIONS = {"whip_pan": "whip", "smooth_zoom": "zoom", "flash": "flash", "light_leak": "light_leak",
               "glitch": "glitch", "soft_wipe": "wipe", "flicker": "flicker"}
WHOOSH_KINDS = {"whip", "zoom", "wipe"}


def subtle_zoom(ctx: Ctx, beats: Beats, intensity: str, punch_scale: float | None = None) -> None:
    cfg = INTENSITY[intensity]
    p = punch_scale or cfg["punch"]
    keys = [(0.0, 1.0, "ease_in_out")]
    level = 1.0
    for k, h in enumerate(beats.heroes):
        t = ctx.T(h.word)
        if t - 0.1 <= keys[-1][0] + 0.05:
            continue
        keys.append((t - 0.1, level, "ease_in_out"))
        if h.accent:
            level = round(min(p + 0.02 * (k % 3), 1.22), 3)          # punch, each a step different
            keys.append((t + 0.14, level, "ease_out_back"))
        else:
            level = 1.0 + (level - 1.0) * 0.35                      # pull out on the white/support words
            keys.append((t + 0.16, round(level, 3), "ease_out"))
    keys.append((ctx.end, round(level + 0.02, 3), "ease_in_out"))   # slow drift to the end
    kit.camera_keys(ctx, keys, why="punch-ins on the accent hero words, pull-outs on the others; anchored on the "
                    "speaker's head so it stays put")


def transitions(ctx: Ctx, kinds: list[str], intensity: str) -> None:
    cfg = INTENSITY[intensity]
    if not ctx.cuts:
        ctx.notes.append("Transitions were selected, but this is one continuous take (no cuts to transition).")
        return
    gap = 10.0 / cfg["effects_per_10s"]
    last, n = -1e9, 0
    for c in ctx.cuts:
        if c - last < gap:
            kit.whoosh(ctx, c, cfg["whoosh_db"] + 2, why=f"whoosh on the jump cut at {c:.2f}s")
            continue
        kind = kinds[n % len(kinds)]
        if kind in ("whip", "wipe"):                                   # alternate directions
            kind = f"{kind}_left" if (n // len(kinds)) % 2 == 0 else f"{kind}_right"
        ctx.S("set_transition", f"{kind} at the cut at {c:.2f}s", kind=kind, at=c, duration=cfg["transition"])
        if kind.split("_")[0] in WHOOSH_KINDS:
            kit.whoosh(ctx, c, cfg["whoosh_db"], why=f"whoosh under the {kind}")
        last, n = c, n + 1


def light_rays(ctx: Ctx, max_words: int = 3) -> None:
    def is_hero(e):                     # plate hero words only (not page type, which sits at z >= 10)
        sp = (e.get("props") or {}).get("spans") or [{}]
        return (sp[0].get("gradient") and "hero" in e.get("reason", "").split(":")[0] and e.get("z", 0) < 10
                and e.get("layer") in ("behind_subject", "foreground"))
    heroes = [s["args"]["element"] for s in ctx.steps if s["op"] == "add_graphic" and is_hero(s["args"]["element"])]
    if not heroes:
        ctx.notes.append("Light rays need a coloured hero word; this caption style has none.")
        return
    step = max(1, len(heroes) // max_words)
    for e in heroes[::step][:max_words]:
        text = e["props"]["spans"][0]["text"]
        lum = ctx.luma((e["start"] + e["end"]) / 2, e["x"], e["y"])
        if lum is not None and lum > 0.62:
            # rays are screen-blended: on a bright wall they vanish (p1m-motion §4), so draw them normally there
            ctx.S("set_light_rays", f"light rays on '{text}' (bright background {lum:.2f}: normal blend)", id=e["id"],
                  rays={"blend": "normal"})
        else:
            ctx.S("set_light_rays", f"owner-approved light rays on '{text}'", id=e["id"])


def speed_ramp(ctx: Ctx) -> None:
    starts = ctx.tl.clip_starts()
    done = 0
    for c, s in zip(ctx.tl.clips, starts):
        spoken = [w for w in ctx.words if s <= w["start"] < s + c.duration]
        if not spoken and c.duration >= 1.2:
            ctx.S("set_clip_speed", f"speed ramp on the b-roll clip {c.id}", clip_id=c.id,
                  ramp=[{"u": 0, "speed": 1}, {"u": 0.4, "speed": 3}, {"u": 0.6, "speed": 3}, {"u": 1, "speed": 1}])
            done += 1
    if not done:
        ctx.notes.append("Speed ramps only go on clips without speech (b-roll); this footage has none, so none "
                         "were added.")


def apply(ctx: Ctx, beats: Beats, ids: list[str], intensity: str, *, punch_scale: float | None = None) -> None:
    ids = list(dict.fromkeys(ids))
    if "subtle_zoom" in ids:
        subtle_zoom(ctx, beats, intensity, punch_scale)
    kinds = [TRANSITIONS[i] for i in ids if i in TRANSITIONS]
    if kinds:
        transitions(ctx, kinds, intensity)
    if "light_rays" in ids:
        light_rays(ctx)
    if "speed_ramp" in ids:
        speed_ramp(ctx)
    if "face_track" in ids and ctx.face_lock:          # last: the lock covers every camera move added above
        at = list(ctx.face_lock["at"])
        ctx.S("lock_face", "face tracking: the nose held centred, camera follows like a stabilizer (Bold reel)",
              at=at, smoothing=ctx.face_lock["smoothing"])
