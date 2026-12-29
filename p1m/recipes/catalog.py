"""The Editor app's option catalog: one entry per card in Steps 2-5, generated from the recipe code so a card can
never promise something the engine doesn't do. `p1m catalog --write` regenerates catalog/options.json, which the
app reads (labels, blurbs, preview files, compatibility) and which jobs read back (ids -> recipe).

Preview files live in catalog/previews/<group>/<id>.{jpg,mp4,webm} (built by scripts/build_previews.py, R2)."""
from __future__ import annotations

from .beats import INTENSITY
from .caption_system import catalog_section as caption_section
from .graphics_pack import catalog_section as graphics_section
from .effects import TRANSITIONS

VERSION = 1

STYLE_INFO = {
    "talking_head": ("Kinetic captions, hero words behind your head, punch-ins on the key words.",
                     "Premium Reel - the default for talking-head reels."),
    "page_cuts": ("Honey-gold hero words behind the head; jump cuts become textured paper pages with the words "
                  "written on them.", "Gold Page Cutaway (EyeFly)."),
    "swiss_split": ("You sit in a card across the bottom third; titles type out above you on a clean Swiss "
                    "colour stage.", "Swiss Split (EyeFly v2). Needs a layout preparation step."),
    "gold_dusk": ("Stacked headline lockups, the big word behind your head, one gold payoff word, a warm dusk "
                  "grade.", "Gold Dusk Kinetic (owner-tuned)."),
    "editorial": ("Luxury serif hero words in lavender behind you, light running captions, calm motion.",
                  "P1M1 Premium Editorial Reel."),
    "kb_fast": ("A fast action montage cut to the beat of the music: speed-ramped hangs, punch-ins on every hit, "
                "whips between shots. For training, sport and event b-roll.", "KB Fast (from an owner-picked reel; "
                "no colour grade). Needs a music track."),
    "property_promo": ("Bold caps hero words, thin running captions, flash cuts and stat graphics from what you "
                       "say - for listings and neighbourhoods.", "Phase1Media house style."),
}

CAPTION_INFO = {
    "behind_subject": ("Behind Subject", "Big hero words tucked behind your head, white words build at the chest.",
                       "Masks your head - slower on the cloud."),
    "bold_pop": ("Bold Pop", "White bold words pop in as you say them, colourful hero words above your head.", None),
    "gold_heroes": ("Gold Heroes", "Honey-gold hero words behind your head, white words build at the chest.",
                    "Masks your head - slower on the cloud."),
    "clean_lower_third": ("Clean Lower Third", "One calm line at a time near the bottom. No big words.", None),
    "editorial_serif": ("Editorial Serif", "Lavender serif hero words behind you, light running captions.",
                        "Masks your head - slower on the cloud."),
    "property_hero": ("Property Hero", "Bold caps hero words behind you, thin running captions.",
                      "Masks your head - slower on the cloud."),
    "swiss_typed": ("Swiss Typed", "One word at a time above your card; titles type out on the stage.", None),
    "gold_dusk_lockups": ("Dusk Lockups", "Stacked headline lockups with one gold payoff word behind your head, "
                          "single white words at the chest.", "Masks your head - slower on the cloud."),
    "custom": ("Build your own", "Pick the font pairing, colour, finish, words on screen and placement.",
               "Placements behind your head mask your head - slower on the cloud."),
    "release_test": ("Release Test", "Test only.", None),
    "none": ("No Captions", "No words on screen (subtitle files are still delivered).", None),
}

EFFECT_INFO = {
    "subtle_zoom": ("Subtle Zoom", "Punch-ins on your key words, gentle pull-outs between.", "camera"),
    "face_track": ("Face Tracking", "The camera follows your face like a stabilizer: your face stays centred and "
                   "the captions stay lined up under your chin.", "camera"),
    "whip_pan": ("Whip Pan", "Fast motion-blurred pans between clips.", "transition"),
    "smooth_zoom": ("Smooth Zoom", "Push through into the next clip.", "transition"),
    "soft_wipe": ("Soft Wipe", "A feathered wipe slides the next clip in.", "transition"),
    "flicker": ("Flicker Cut", "A quick light flicker across the cut.", "transition"),
    "flash": ("Flash", "A bright flash between clips.", "transition"),
    "light_leak": ("Light Leak", "A warm light sweep across the cut.", "transition"),
    "glitch": ("Glitch", "A short digital glitch hit.", "transition"),
    "light_rays": ("Light Rays", "Light streams out of up to 3 hero words.", "light"),
    "speed_ramp": ("Speed Ramp", "Fast-slow-fast ramps on clips without speech.", "speed"),
}

INTENSITY_INFO = {"light": ("Light", "Calm: fewer moves, longer holds."),
                  "balanced": ("Balanced", "The default mix."),
                  "energetic": ("Energetic", "More hero words, punchier moves, faster cuts.")}


def _preview(group: str, oid: str) -> dict:
    base = f"previews/{group}/{oid}"
    return {"poster": f"{base}.jpg", "loop": f"{base}.mp4", "loop_webm": f"{base}.webm"}


# styles that make no sense without music: the app hides "No music" / "Sound effects only" for them
MUSIC_REQUIRED = {"kb_fast"}


def sound_slug(sid: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "_", sid.rsplit(".", 1)[0].lower()).strip("_")


def sounds() -> list[dict]:
    """Licensed library sound effects the timeline editor can add (music tracks and raw recordings excluded)."""
    import subprocess
    from ..jobs.manual_edit import library_sfx
    from ..project import ENGINE_ROOT
    out = []
    for sid, e in library_sfx().items():
        tags = e.get("tags") or []
        if "music" in tags:
            continue
        dur = e.get("duration")
        if dur is None:
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(ENGINE_ROOT / "library" / "sfx" / sid)], capture_output=True, text=True)
            try:
                dur = round(float(r.stdout.strip()), 3)
            except ValueError:
                dur = None
        label = (e.get("description") or sid.rsplit("/", 1)[-1].rsplit(".", 1)[0].replace("_", " ")).split(",")[0]
        out.append({"id": sid, "label": label[:60], "tags": tags[:6], "duration": dur, "license": e.get("license"),
                    "synthetic": "/" not in sid, "owner": bool(e.get("owner")), "use": e.get("use") or [],
                    "preview": f"previews/sounds/{sound_slug(sid)}.m4a"})
    return out


def sound_rules_section() -> dict:
    """Which sound goes with which event (owner rules 2026-12-12, p1m/sound_rules.py)."""
    from ..sound_rules import catalog_section
    return catalog_section()


def catalog() -> dict:
    from .styles import STYLES
    assert set(TRANSITIONS) <= set(EFFECT_INFO), "every transition option needs a card"
    styles = []
    for sid, spec in STYLES.items():
        blurb, note = STYLE_INFO.get(sid, (spec.label, ""))
        locked = len(spec.captions_allowed) == 1            # the app shows "Included with <style>"
        styles.append({"id": sid, "label": spec.label, "blurb": blurb, "note": note, "skill": spec.skill,
                       "captions_default": spec.captions_default, "captions_allowed": spec.captions_allowed,
                       "captions_locked": locked, "effects_default": spec.effects_default,
                       "music_required": sid in MUSIC_REQUIRED, "preview": _preview("styles", sid)})
    cap_ids = list(dict.fromkeys(c for s in STYLES.values() for c in s.captions_allowed))
    caps = []
    for cid in cap_ids:
        label, blurb, cost = CAPTION_INFO.get(cid, (cid.replace("_", " ").title(), "", None))
        caps.append({"id": cid, "label": label, "blurb": blurb, "cost_note": cost,
                     "styles": [s for s, spec in STYLES.items() if cid in spec.captions_allowed],
                     "preview": _preview("captions", cid)})
    effects = [{"id": eid, "label": lab, "blurb": blurb, "kind": kind, "preview": _preview("effects", eid),
                "needs": "cuts" if kind == "transition" else "b-roll" if eid == "speed_ramp" else None}
               for eid, (lab, blurb, kind) in EFFECT_INFO.items()]
    return {
        "version": VERSION,
        "styles": styles,
        "captions": caps,
        "effects": effects,
        "intensity": [{"id": k, "label": v[0], "blurb": v[1], "mode": INTENSITY[k]["mode"]}
                      for k, v in INTENSITY_INFO.items()],
        "intensity_default": "balanced",
        "output": {"aspect": ["9:16", "16:9", "1:1", "4:5"], "aspect_default": "9:16", "resolution": ["1080p"],
                   "music": [{"id": "none", "label": "No music"},
                             {"id": "my_track", "label": "Use my track", "needs": "licence text"},
                             {"id": "sfx_only", "label": "Sound effects only"},
                             {"id": "library", "label": "Licensed library track",
                              "blurb": "The editor picks a licensed track from the studio library to match the "
                                       "pace (credit line included with the delivery)."}],
                   "music_default": "sfx_only"},
        "sounds": sounds(),
        "caption_system": caption_section(),
        **({"graphics": graphics_section()} if graphics_section() else {}),   # HQ shows unlisted ids as "Soon"
        "sound_rules": sound_rules_section(),
        "reference": {"accepts": ["instagram_url", "video_file"],
                      "note": "The edit reproduces the reference's style instead of a preset. If an Instagram link "
                              "can't be downloaded, the job asks for the reel file."},
    }
