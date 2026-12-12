---
name: gold-page-simple
description: "Gold Page Simple" - the owner's simplified Gold Page caption style (approved 2026-12-07 on the GaryVee podcast reels). The BIG coloured (honey-gold) key words always sit BEHIND the speaker's head with only their bottom ~25 % tucked behind it; every other spoken word is a bold white Poppins 700 caption IN FRONT of the speaker at the torso; nothing small above the head. Paper-page cutaways are kept. Includes the speaker-cut plate method for multi-camera podcasts (cuts to each speaker, audio cut on the envelope so no word sounds clipped) and the mask checks that keep every gold word behind the head. Use when the owner says "Gold Page Simple", "simple gold captions", "gold words behind the head and white captions on the chest", "like the GaryVee reels", or asks for Gold Page captions on a podcast / interview / multi-speaker clip.
---

# Gold Page Simple

The owner's caption rules from three review rounds on the GaryVee reels (2026-12-07). Final round: "looks better.
Let's save these rules for this style going forward."
- **Reference renders:** `projects/gv-r1-simple` v11, `gv-r2-simple` v13, `gv-r3-simple` v15
  (`exports/*_final.mp4`).
- **Reference build:** `projects/garyvee1-gold/build/`. A copy of the scripts is in `reference_build/` next to this
  file on the owner's PC only. It is not in git because it holds third-party transcript text and source timecodes.

Authority: owner's words > this skill > `gold-page-cutaway` > premium-reel defaults. This skill is a variant of
**gold-page-cutaway**. Everything there still applies: plate, paper pages, gold palette, moves, camera, sound.
**The exceptions are the caption tiers in section 1, which replace that skill's support line and its white heroes.**

## 1. The caption rule (the owner's words; never break it)
> "Bold white captions for the majority of the captions in front of the subject by the torso, and the BIG gold
> words behind the subject's head." / "all of the smaller white captions should always be in front of the subject
> and the bigger key words that are colored should always be behind the subject's head."

| Tier | Font | Size | Colour | Layer / y |
|---|---|---|---|---|
| Big key word | League Spartan 900, caps | fit 0.62-0.90 W, x1.15, capped at 0.94 W / (max camera zoom while it is up) | gold #FFE07A -> #F5A524 (90 deg), glow #F5A52466 blur 14, shadow 0 6 18 rgba(0,0,0,.55) | **behind_subject**, y from the measured head top (section 3) |
| Every other plate word | Poppins 700 | 0.08 W (shrinks to fit 0.86 W) | white, shadow 0 4 14 rgba(0,0,0,.45) | **foreground**, y 0.725 (chest) |
| Paper page | as gold-page-cutaway | | ink / deep gold | page |

- **No** small white support line above the head. **No** big white heroes: a name or connective word that would have been
  a white hero goes in the chest line.
- Gold words come from what is said: the hook word, the payoff, a number or timeframe, a named example. About 1 every
  3-5 s of plate time. One idea at a time.
- **A word that can't stay behind the head goes in the white chest line, never in front of the face.** Examples: an
  unreliable matte (two people in the crop, motion blur) or no clear head in the shot.
- Gold words end **~0.3 s before a speaker cut**. SAM 2 often loses the person in the last frames before a cut, and
  a flagged run moves the whole word to the front (section 4).

### Chest line grouping (`gp_lib.Reel.captions`)
- Every plate word that isn't a gold word goes in a chest line.
- A run breaks on a pause > 0.45 s, a change of speaker, a gold word, a sentence end, or a comma (when ≥ 2 words
  are on the line and the next clause has ≥ 2 words).
- Lines hold at most 4 words and fit 0.86 W. They are filled greedily, never ending on a lone last word.
- Each word blurs in on its own onset (start = word − 0.02 s, blur 0.12 s) and gets an iPhone tap at −12 dB.
- A line that would show < 0.3 s joins the next one (same speaker, no sentence end in between). Words spoken while a
  page slides out merge into the first line.
- A line ends at the earliest of:
  - its last word + 0.6 s;
  - the next line − 0.03 s;
  - the window end;
  - the segment end − 0.02 s when the speaker changes.

  Lines shorter than 0.2 s are dropped (the audio carries them).

## 2. Audio: no word may sound cut off
- **Set every cut point on the audio RMS envelope**, not on whisper times. Whisper word starts run ~0.15 s early, and
  its ends are padded to the next word. Check each cut on the envelope (scratch tool `scratch_gv/cuts_env.py`).
- **Never cut inside a word** ("A…SAP"). Leave ≥ 0.1 s after the last syllable's decay.
- **Contiguous source segments are one audio run.** A speaker cut inside a run is video-only: no fade, no frame
  rounding. Fades are 12 ms only between runs, plus 40 ms on the last run. Count frames cumulatively inside a run so the
  picture never drifts.
- Give the last page a silent tail (`TAIL`, about 0.6 s with `apad`). Extend the base clip over it (`trim_clip src_out`):
  the uncut preset trims it otherwise.
- Map words through the plate segments with `skip_src` for a padded whisper word that really starts after the cut.
  `disp_start` moves a word that "starts" < 0.22 s before a cut to the next shot.

## 3. Behind-the-head placement (measured, not guessed)
- Take the head top from the SAM 2 matte (`measure_heads.py`): the 20th percentile of the first row where the
  matte covers > 2 % of the width, in the 0.25-0.75 column band. Otherwise use the R-CNN box top
  + 0.17 x (face y − box top). The raw box top sits ~0.035 H above a cap.
- Move it by the segment's camera scale about the camera anchor (the head top).
- y = head top + 0.25 x cap − 0.5 x cap, with cap = size x 1080/1920 x 0.72. **Only the bottom ~25 % of the letters
  goes behind the head.** Round 2: "too much of the gold word is being cut off by the head, it needs to sit higher,
  and maybe be bigger".
- **Explicit masks for every gold word** (`make_masks.py`, run after each batch). Prompt every 0.4 s over each mask
  range with:
  - the person's box;
  - a positive point on the face;
  - a positive point on the cap/hair (top + 0.35 x (face y − top));
  - negative points on anyone else in the crop.

  The automatic single prompt dropped a white cap, so the word showed over it.

## 4. QA before delivering (all mandatory)
1. **Read every render report** (`exports/*final.render.json`, and the draft's): `composite.warnings` must have **no
   "unreliable … moved … to foreground"**. That fallback silently puts a gold word in front of the head.
   - Fix it by ending the word earlier (away from the cut), adding prompts, or moving the word to the chest line.
   - Never ship with it.
2. Sweep frames every 0.3 s across every gold word (`scratch_gv/heroes.py`, `FINAL=1` for the final), plus dense
   frames near any cut. Check:
   - the word is behind the head, with ≥ 60 % of the letters readable;
   - it is not cut off by the frame edge on a punch-in.
3. Listen to every speaker cut and the ending. No clipped word, no click.
4. Face-overlap warnings for page text are false positives. Chest lines must not touch the mouth, including on close-up
   punch-ins.
5. Final render: −14 LUFS, −1 dBTP, A/V sync. Send a ≤ 25 MB preview.

## 5. Speaker-cut plates (multi-camera podcast, 16:9 source)
1. `detect_people.py`: keypoint R-CNN every person at 6 fps -> `people.json`.
2. `make_plates.py`: segments per reel `(src_in, src_out, shot W/C/T, who[, vhold])`.
   - Crop a 608 px full-height (9:16) window on the shown person's face, smoothed within the segment.
   - A change of person is a hard cut. `vhold` freezes on the next shot's first frame so a sliver of another camera
     never flashes.
   - Writes `plates/rN_plate.mp4` + `.json` (segments, who, head top).
3. `prep_simple.sh rN`:
   - `p1m init/ingest/transcribe/analyze/plan --preset projects/img5039-gold/preset_uncut.json`;
   - then `make_base.py`: one clip, no auto camera/SFX, captions hidden.
4. `make_plan_rN.py` (copy the r3 one) -> `p1m timeline revert <p> <base>` -> `p1m timeline batch <p> rN_plan.json` ->
   `make_masks.py rN` -> `measure_heads.py rN` -> re-run the plan if the heads moved -> draft -> QA (section 4) ->
   `render --final`.
- Each segment gets its own camera keys, anchored on that speaker's head top. Punch in on gold words (ease_out_back,
  +0.08-0.12).
- A guest's gold word behind his head can cover the other guest. Use the chest line there, or crop tighter.
- Censor swearing on screen only (sh*t, f*cking); the audio is untouched.
- 9:16 sources: skip the plate and measure the head top directly.
