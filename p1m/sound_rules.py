"""The owner's sound rules (2026-12-12): which sound effect goes with which on-screen event.

One table for the engine recipes, graphics sound cues, the timeline editor and the HQ catalog:

  running_caption_word  deep iPhone tap, subtle            (small running captions, one per word)
  hero_word             Page 2's two whooshes + the woosh  (big hero words, never the same one twice in a row)
  ui_enter              woosh                              (listicles, cards, counters, graphics coming in)
  music_start           finger snap                        (the video goes from no music to music)

The owner's own files (SOUNDS/MAIN) live in library/sfx/owner/ - gitignored because the engine repo is public,
rebuilt by scripts/cut_owner_sfx.py. Where they are missing (a cloud session) every event falls back to the
licence-verified CC0 sound it used before, so a job still renders; the snap simply has no fallback."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from .project import LIBRARY_ROOT

SFX_ROOT = LIBRARY_ROOT / "sfx"
OWNER_DIR = "owner"
OWNER_ROOT = SFX_ROOT / OWNER_DIR       # the owner's cuts (ids "owner/<name>")


@dataclass(frozen=True)
class Rule:
    event: str
    label: str
    when: str
    owner: tuple[str, ...]                 # library ids (relative to library/sfx), used in this rotation
    gain_db: float                         # balanced intensity; recipes shift it with the intensity
    fallback: tuple[str, ...] = ()         # CC0 ids used when the owner files are missing
    fallback_gain_db: float | None = None
    fallback_peak: float = 0.0
    note: str = ""
    styles_excluded: tuple[str, ...] = field(default=("swiss_split",))


RULES: dict[str, Rule] = {r.event: r for r in [
    Rule("running_caption_word", "Running captions", "each word of the small running captions, on its onset",
         ("owner/tap_deep_01.wav",), -19.0,
         fallback=tuple(f"real/iphone_typing_caitlin_0{k}.wav" for k in range(1, 7)), fallback_gain_db=-12.0,
         fallback_peak=0.0, note="the owner raised it 6 dB after the first draft (2026-12-12): about as loud as the old tap; "
         "only the 00:08 click since 2026-12-27; taps stay at least 70 ms apart"),
    Rule("hero_word", "Big hero words", "a big hero word coming in (its peak lands on the word)",
         ("owner/page_swish.wav", "owner/page_whoosh.wav", "owner/woosh.wav",
          "owner/page_whoosh.wav", "owner/page_swish.wav", "owner/woosh.wav"), -16.0,
         fallback=(), note="both Page 2 whooshes in turn so it never gets repetitive (owner, 2026-12-27), every third "
         "one the short woosh; the fallback is the old soft impact"),
    Rule("ui_enter", "Graphics and listicles", "a listicle, card, counter or other graphic coming in",
         ("owner/woosh.wav",), -16.0, fallback=("real/swoosh_air_qubodup.mp3",), fallback_gain_db=-16.0,
         fallback_peak=0.10),
    Rule("music_start", "Music comes in", "the video goes from no music to music (snap on the music's first beat)",
         ("owner/finger_snap.wav",), -8.0, note="only when there is no music before it; never on a video that "
         "opens with music"),
]}


@lru_cache(maxsize=1)
def owner_index() -> dict[str, dict]:
    """library/sfx/owner/index.json entries whose file exists on this machine: {library id: entry}."""
    idx = OWNER_ROOT / "index.json"
    if not idx.exists():
        return {}
    try:
        entries = json.loads(idx.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {e["file"]: e for e in entries if e.get("file") and _owner_path(e["file"]).exists()}


def _owner_path(file_id: str) -> Path:
    return OWNER_ROOT / Path(file_id).name


def owner_available(event: str) -> bool:
    return all(f in owner_index() for f in RULES[event].owner)


@dataclass(frozen=True)
class Pick:
    path: str          # absolute path
    file: str          # library id
    gain_db: float
    peak_at: float     # seconds from the file start to its audible peak (anchor it on the event)
    owner: bool


def pick(event: str, k: int = 0, *, gain_shift: float = 0.0) -> Pick | None:
    """The sound for the k-th occurrence of `event` (rotation), or None when the event has no sound here."""
    r = RULES[event]
    if owner_available(event):
        f = r.owner[k % len(r.owner)]
        return Pick(str(_owner_path(f)), f, round(r.gain_db + gain_shift, 1), float(owner_index()[f].get("peak_at", 0)),
                    True)
    if r.fallback:
        f = r.fallback[k % len(r.fallback)]
        g = r.fallback_gain_db if r.fallback_gain_db is not None else r.gain_db
        return Pick(str(SFX_ROOT / f), f, round(g + gain_shift, 1), r.fallback_peak, False)
    return None


def cue(event: str, k: int = 0, *, gain_shift: float = 0.0) -> dict | None:
    """An element sound cue (`Element.sfx` item) for `event`, anchored so the sound's peak lands on the enter."""
    p = pick(event, k, gain_shift=gain_shift)
    if p is None:
        return None
    return {"on": "enter", "path": p.path, "gain_db": p.gain_db, "offset": round(-p.peak_at, 3)}


# The Every Word captions have their own sounds (measured on the owner's reel DhVen0MRmFy, rebuilt as CC0 synths by
# audio_sfx.py): event -> (files in rotation, gain, seconds from the file start to the moment it belongs to).
EVERY_WORD: dict[str, tuple[tuple[str, ...], float, float]] = {
    "word": (("ew_word_01.wav", "ew_word_02.wav", "ew_word_03.wav"), -6.0, 0.2),      # a big coloured word comes in
    "exit": (("ew_exit_01.wav", "ew_exit_02.wav"), -1.0, 0.2),                        # a block leaves sideways
    "suck": (("ew_suck_01.wav",), -1.5, 0.2),                                         # a block is sucked into a corner
    "crackle": (("ew_crackle_01.wav",), -34.0, 0.0),                                  # a block flickers out
}


def every_word(event: str, k: int = 0) -> Pick:
    files, gain, at = EVERY_WORD[event]
    f = files[k % len(files)]
    return Pick(str(SFX_ROOT / f), f, gain, at, False)


# Glass style: its own sounds, level-matched to the reel it was measured from (Dd76h-2RpSv, 2026-12-31: "I especially like the
# sounds with the captions"). event: (files in turn, gain dB, seconds from the file start to its peak - per file when a tuple)
GLASS: dict[str, tuple[tuple[str, ...], float, float | tuple[float, ...]]] = {
    "word": (("gl_word_01.wav", "gl_word_02.wav", "gl_word_03.wav"), -11.0, 0.25),     # a caption block comes in
    "flutter": (("gl_flutter_01.wav", "gl_flutter_02.wav"), -8.0, (0.25, 0.15)),     # a block is thrown out sideways
    "conveyor": (("gl_flutter_02.wav", "gl_flutter_01.wav"), -14.0, (0.15, 0.25)),    # single words flying past
    "rise": (("gl_rise_01.wav",), -14.0, 2.7),                                        # up to the cut before a big moment
    "air": (("gl_air_01.wav",), -14.0, 1.1),                                          # a breath up to a new block
    "chime": (("gl_chime_01.wav", "gl_chime_02.wav", "gl_chime_03.wav"), -24.0, (0.3, 0.3, 0.85)),   # shimmer on glass words
    "holo": (("gl_holo_01.wav",), -12.0, 0.45),                                       # a hologram switches on
}


def glass(event: str, k: int = 0) -> Pick:
    files, gain, at = GLASS[event]
    i = k % len(files)
    return Pick(str(SFX_ROOT / files[i]), files[i], gain, at[i] if isinstance(at, tuple) else at, False)


# Owner, 2026-12-27: the 00:08 click on every white caption, and both Page 2 whooshes on some of the big words, in turn
# and at uneven distances; the big words in between keep the style's own soft whoosh. The level sits with the style's
# other whooshes, which are louder than the usual hero sounds.
EVERY_WORD_WHOOSHES = ("owner/page_swish.wav", "owner/page_whoosh.wav")
EVERY_WORD_WHOOSH_DB = -10.0
EVERY_WORD_CLICK_UP = 8.0                  # dB over the running captions' subtle level: this style is louder and hides it
EVERY_WORD_GAPS = (2, 3, 4)                # big words from one Page 2 whoosh to the next
EVERY_WORD_PAYOFF_APART = 0.7              # two payoff words closer than this share one
EVERY_WORD_APART = 1.4                     # seconds: they are 1.2 s long and never run into each other


def every_word_big(times: list[float], payoffs: set[int] = frozenset()) -> list[Pick]:
    """The sound of each big Every Word word, given when they come in. Payoff words (their positions) always get one of
    the Page 2 whooshes (owner, 2026-12-27: no more glass ding on them); the rest are spread around those."""
    out = [every_word("word", k + 1) for k in range(len(times))]
    if any(f not in owner_index() for f in EVERY_WORD_WHOOSHES):
        return out
    chosen: list[int] = []
    for k in sorted(payoffs):
        if not chosen or times[k] - times[chosen[-1]] >= EVERY_WORD_PAYOFF_APART:
            chosen.append(k)
    n = 0
    for k in range(1 if len(times) > 1 else 0, len(times)):
        before = [c for c in chosen if c < k]
        after = [c for c in chosen if c >= k]
        if (before and k - before[-1] < EVERY_WORD_GAPS[n % len(EVERY_WORD_GAPS)]) or (after and after[0] - k < 2) or \
                any(abs(times[k] - times[c]) < EVERY_WORD_APART for c in chosen):
            continue
        chosen = sorted([*chosen, k])
        n += 1
    for i, k in enumerate(chosen):
        f = EVERY_WORD_WHOOSHES[i % 2]
        out[k] = Pick(str(_owner_path(f)), f, EVERY_WORD_WHOOSH_DB, float(owner_index()[f].get("peak_at", 0)), True)
    return out


def resolve_tag(tag: str, k: int = 0) -> tuple[str, float] | None:
    """A graphics cue tagged with an event name ('ui_enter', 'hero_word', ...) -> (path, offset to its peak)."""
    if tag not in RULES:
        return None
    p = pick(tag, k)
    return (p.path, -p.peak_at) if p else None


def music_snap_times(music: list[dict], end: float) -> list[float]:
    """Music starts that come after a stretch with no music (>= 0.5 s), where the snap belongs."""
    clips = sorted((m for m in music if not m.get("muted")), key=lambda m: float(m.get("start", 0.0)))
    out, covered_to = [], 0.0
    for m in clips:
        s = float(m.get("start", 0.0))
        d = m.get("duration")
        if s >= 0.5 and s - covered_to >= 0.5 and s < end:
            out.append(round(s, 3))
        covered_to = max(covered_to, s + (float(d) if d else 1e9))
    return out


def catalog_section() -> dict:
    """The rules as the HQ catalog publishes them (`sound_rules`)."""
    from .recipes.catalog import sound_slug
    items = []
    for r in RULES.values():
        own = owner_available(r.event)
        files = list(dict.fromkeys(r.owner if own else r.fallback))
        items.append({"event": r.event, "label": r.label, "when": r.when, "note": r.note,
                      "sounds": [{"id": f, "preview": f"previews/sounds/{sound_slug(f)}.m4a"} for f in files],
                      "gain_db": r.gain_db if own else (r.fallback_gain_db if r.fallback_gain_db is not None
                                                        else r.gain_db),
                      "owner_sound": own, "styles_excluded": list(r.styles_excluded)})
    return {"version": 1, "rules": items}


def fallback_for(file_id: str) -> str | None:
    """The CC0 stand-in for an owner sound id (first rule that uses it and has a fallback)."""
    for r in RULES.values():
        if file_id in r.owner and r.fallback:
            return r.fallback[0]
    return None


def owner_file(path: str | Path) -> bool:
    return Path(path).parent.name == OWNER_DIR
