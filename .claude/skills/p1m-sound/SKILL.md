---
name: p1m-sound
description: Sound design for Phase1Media reels with the p1m engine - the licensed SFX library (library/sfx, real CC0 recordings with verified licences), the licence gate for sourcing new sounds (p1m sfx-source search/fetch/soften/credits), the owner's approved and rejected sounds (iPhone taps on white words, soft riser, chime by audition only), placement and gain rules, music ducking and loudness, sound-only revisions with p1m remux-audio, and running an SFX audition. Use for any request about sound effects, taps, clicks, whooshes, risers, chimes, dings, music, loudness or "the sound is…", and before adding any add_sfx op.
---

# Phase1Media sound (p1m-sound)

Execution skill: it says *how*. The look and the owner's taste come from the style skill and the owner's words
(see `phase1media-master`). Golden rule 5 applies: **only sound with a verified licence, and sparse by default**.
The owner's high-energy reels are the exception, as noted below.

## 1. Library
- `library/sfx/index.json` lists every sound with tags, licence and source.
  - `real/` holds licence-verified recordings (CC0 from Freesound via Openverse). Each has a sha256 manifest in
    `real/manifest/` and is credited in `CREDITS.md`.
  - Entries with `derived_from` are cuts or softened versions; they inherit the parent's licence.
  - Top-level `*.wav` files are engine-synthesised CC0 cues (pops, clicks, impacts). **The owner rejected
    synthesised chimes and ticks for Premium Reels; don't use them there.**
- To find sounds by tag: `python -c "import json;[print(e['file'],e['tags']) for e in json.load(open('library/sfx/index.json'))]"`.
- A **"recording"** tag marks a full source take. Never cue those directly; cue their slices (`_01`…`_06`).

## 2. The owner's decisions (Premium Reel; newest wins)
**No hard stops (owner, 2026-12-27):** no sound may end with a hard cut. The mixer fades out every effect that is still audible where it
ends or is cut short by the end of the video, and music without a fade-out (`render/audio.py`, `smooth_end`). New cuts still get their own fade.

| Sound | Decision | File / setting |
|---|---|---|
| **Owner sound rules (2026-12-12, newest — apply to every style except Swiss Split)** | **OWNER'S OWN SOUNDS**, from `Z:\Phase1Media-Editor\SOUNDS\MAIN`. Code: `p1m/sound_rules.py` (one table for the recipes, graphics cues, timeline editor and the HQ catalog's `sound_rules`) | Files: `library/sfx/owner/` (gitignored, public repo; rebuild with `python scripts/cut_owner_sfx.py`). Missing (cloud) → the CC0 sounds below, and no snap |
| ↳ running (small) caption words | Deep iPhone tap, **subtle** ("the deeper tap sound fits best… with a subtle volume") | `owner/tap_deep_01.wav` (the 00:08 click only, owner 2026-12-27), gain **−19 dB** (owner: "6 dB up" from the first draft's −25; about as loud as the old tap), peak 0.02 s on the word onset, ≥70 ms apart. Replaces the Caitlin taps below where the owner files exist |
| ↳ big hero words | **Both** Page 2 whooshes, "alternate them and mix it up within a video" (2026-12-27); the woosh is allowed on some | `owner/page_swish.wav`, `owner/page_whoosh.wav` and `owner/woosh.wav`, never the same twice in a row; gain −16 dB; element cue `kit.hero_cue` with `offset = −peak` so the peak lands on the word. Replaces the soft impact on hero words |
| ↳ UI elements (listicles, cards, counters, graphics) coming in | Woosh | `owner/woosh.wav`, −16 dB: `kit.ui_cue(ctx)` or a cue tagged `ui_enter` (resolved by `sound_rules` at render) |
| ↳ the video goes from no music to music | Finger snap | `owner/finger_snap.wav` (peak 0.059 s), −8 dB, on the music start; only after ≥0.5 s with no music (`kit.music_snaps`, run by every recipe) |
| White-caption word tap (fallback since 2026-12-12) | **APPROVED** ("the typing sounds… is good") | `real/iphone_typing_caitlin_01..06.wav`. One per white word at its onset, rotated so neighbours differ, gain −12 dB. Nudge a tap ≤30 ms if it lands <70 ms after the previous one; never drop one |
| Riser | Original too aggressive. **Softened version in use** (not yet re-approved by ear) | `real/riser_rizzard_soft.wav`, gain −20 dB, `at = hit − 1.95 s`. Eases out *on* the hit and has a reverb tail. Never use the raw `riser_rizzard.mp3` for this owner |
| Chime / ding | **None.** The owner chose "no chime" after an audition (2026-11-26). Joao_Janz bell 504816 and the synth chimes were rejected | Candidates if the owner asks again (audition first): `chime_jofae.mp3` −12, `ding_greenvw.mp3` −23, `glass_ding_counter_01.wav` −10.5, `bell_short_3_joao.mp3` −6.5 (level-matched to ≈ −30 dB) |
| Whoosh | In use | `real/swoosh_air_qubodup.mp3` (peaks at 0.10 s). `at = event − 0.10`. −15 dB on punch-ins, −13 dB on jump cuts |
| Impact on the payoff word | In use, subtle | element cue `{"on":"enter","tag":"impact","gain_db":-18}` |

When the owner rejects a sound, **don't swap in your own pick**. Build an audition (§5) and let them choose.

## 3. Placement and gain
- Modes B/D (editorial, minimal): ≤1 SFX per 8–15 s. Modes A/C: up to one per UI item or hook beat. Everything
  sits under the voice, about 18–24 dB below it.
- Mapping:
  - pop/click → UI item;
  - whoosh → whip, punch-in or group move;
  - shimmer → stat build;
  - low impact → thesis or big number;
  - riser → into a reveal;
  - tap → white caption word (owner style).
- **Anchor to the event:** a sound's audible peak lands on the frame of the visual event. Subtract the file's
  peak offset (whoosh 0.10 s, riser 1.95 s).
- Ops: `add_sfx {"path","at","gain_db","tag","pitch","fade_in","fade_out"}`, `remove_sfx_near {"t"}`. Element
  cues: `"sfx": [{"on":"enter|exit|<sec>","tag":…,"gain_db":…}]`, which resolve to library tags.
- Music:
  - only with `license` text (`p1m plan --music f --music-license "…"`);
  - ducks under dialogue (default 10 dB; reels 12–15 dB);
  - **not in Every Word**: one constant level there (`update_music {"music_id","steady":true}`), the owner dislikes music
    that goes up and down around the words;
  - `set_music_gain`.
  - No AI or stock music without a verified licence, and no paid music services.
- Loudness: the export normalises to −14 LUFS with a −1 dBTP ceiling (`export.loudness_lufs`,
  `true_peak_db`). Don't hand-boost the mix to compensate.

## 4. Getting a new sound (licence gate)
1. `p1m sfx-source search "<words>"` searches Openverse with CC0/BY only.
2. `p1m sfx-source fetch <openverse_id> --slug <name> --tags a,b --description "…" [--slice 6 --slice-tags …]`.
   It **re-checks the licence on the item's own landing page**. NC/ND/SA, mismatches and missing licences are
   refused and nothing is written. It stores a sha256 manifest and updates the index.
3. CC-BY sounds need attribution, so run `p1m sfx-source credits` and ship `CREDITS.md` lines with the
   deliverable.
4. Too harsh? `p1m sfx-source soften real/<file> --slug <new> [--fade-end <hit s>] [--lowpass 5000]
   [--reverb 1.4] [--wet 0.45]` makes a band-limited, eased-out derivative with a reverb tail (licence
   inherited).
5. Never download from sites without a machine-checkable licence. Never use earshot-style synthesis for hero
   sounds; the owner rejected synthesis.

## 5. Sound-only revisions and auditions (no re-render)
- When the picture is unchanged, apply the sound ops to a new version and then run
  `p1m remux-audio <p> -v <new> --base <rendered version>`. It remixes the audio and stream-copies the picture
  (≈5 s for a 30 s reel). Anything that changes the picture is refused with the changed keys listed.
- **Audition:**
  - Load the rendered version's timeline in Python and make one in-memory copy per candidate (swap the
    `audio.sfx` paths and gains).
  - Call `p1m.render.remux.remux_audio(...)` for each, writing to `exports_sfx/<name>_audition/` (gitignored).
  - Label the variants A–E, include "none", and send them all to the owner.
  - See `DEVELOPMENT.md` (P0/P3 section) for the reference implementation used on 2026-11-26.
