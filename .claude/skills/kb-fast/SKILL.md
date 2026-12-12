---
name: kb-fast
description: "KB Fast" - a beat-cut action montage style (2026-12-01) from an owner-picked training reel: no talking, no text, cuts on the eighth notes of an energetic drum/bass track (~17 shots per 10 s), speed ramps that hang on the peak of a jump, kick or slam and then whip out, fast ease-out punch-ins on every hit, whips that follow the movement, a big final push. The owner excluded the reference's colour grade. Use when the owner says "KB Fast", "fast montage", "hype edit", "cut it to the beat like the kickboxing reel", or asks for an action / training / sport / event b-roll montage.
---

# KB Fast

The look comes from the board `References/style_boards/DfsCvTYIsVV` (`style_guide.md`, `style_tokens.json`,
artifact https://claude.ai/artifact/CqkgFejWE4PzESkNTbHWUQ). The generator is `p1m/recipes/styles/kb_fast.py`, and
the shot scorer is `p1m/recipes/montage.py`. First build: `projects/kb-kickboxing` (the owner's kickboxing classes).

## Owner rules (win over the board)
- **No colour grade from the reference** (2026-12-01): KB Fast never applies a LUT or grade.
  - iPhone HLG footage still gets the engine's normal `hdr_to_sdr`. That is a conversion, not a look.
- **Shots:** avoid boring side-panning shots that don't show any action. Pick clips that look like the reference:
  close or medium single subjects mid-action (strikes, pads, slams, kicks, jumps).
- **Music:**
  - high intensity, matching the cut BPM, energetic, drummy and bassy, fast;
  - licensed only (`p1m sfx-source` licence gate; CC-BY needs its credit line);
  - the final pick is the owner's, by audition.

## Build (b-roll montage, not a talking head)
1. **Footage:** download the clips to `footage_src/<name>/` (originals, read-only).
2. **Score every clip:** `p1m.recipes.montage.score_folder(folder, out_json)`.
   - Labels come from the action-to-camera ratio (subject motion / camera motion): ≥ 1.4 action, < 1.0 side pan or
     walk-through, action < 3 static. Raw motion alone ranks walk-throughs first.
   - **Then check by eye:** build a contact sheet of every clip, and a grid of each pick's peaks (−0.45 / −0.2 / 0 /
     +0.2 s). Fix peaks that are camera swings.
   - On the kickboxing set, 3 of 16 detected peaks needed fixing, and 3 picks were dropped after the first draft
     (wide room, bag filling the frame, blurry swing).
3. **Music:**
   - `p1m sfx-source search` → `fetch` (licence re-checked; BY-SA is refused).
   - Measure the bpm with `p1m.analysis.audio.tempo_and_beats`.
   - Find the drop (the biggest RMS rise) and start the track there, so frame 1 hits.
   - If the beat tracker's phase is off by half a beat, that's fine on an eighth-note grid.
4. **`kb_fast.assemble(project, shots, bpm=…, intensity=…, music={path, src_in, license, gain_db})`** builds the
   base timeline:
   - every clip lasts a whole number of eighth notes;
   - hang shots get `HANG_RAMP` (1 → 0.25 → 0.25 → 2.5) with the peak in the slow middle;
   - normal shots cut 30 % after their peak;
   - the music isn't ducked, and the clips' own sound stays under it at −14 dB.

   Shot order:
   - hook first: the most explosive frame, hung at the top;
   - never the same clip back to back;
   - one longer breath at about 60 %;
   - the strongest close punch last.
   - Set the hook and the ending by eye (see `projects/kb-kickboxing/make_montage.py`).
5. **`p1m recipe <p> --style kb_fast --intensity balanced`** adds:
   - a punch-in on every action peak (ease-out ×1.12 / 1.22 / 1.3 by intensity), reset on every cut;
   - handheld anchor drift;
   - a ×1.5+ final push;
   - whips on about one cut in three, alternating direction, with a whoosh at −16 dB.

   Subtle Zoom is ignored, because KB Fast has its own punches. Captions are off by default (allowed: none, Clean
   Lower Third, Bold Pop).
6. **Draft:** render it and look at a 6 fps grid.
   - Check: the hook, any shot where the action is blocked or far away, the ending.
   - Measure the cut-to-beat alignment on the export (onsets vs cut times). Kickboxing v9: median 23 ms; reference:
     19 of 28 cuts within 60 ms.
7. **Deliver:**
   - Render the final, plus re-cut versions on two more tracks, so the owner picks the music by ear.
   - A different BPM moves every cut, so these are proper re-cuts, not remuxes.

## Not built yet (say so)
- **Plate rotation:** there's no op for the 1–3° handheld rolls; drift is approximated with anchor offsets.
- **Whip direction:** whips alternate direction instead of reading the motion direction of the outgoing shot.
- **Speed-ramp audio:** ramped clips are muted (engine rule). That's fine under music.
