---
name: p1m-reference-analysis
description: Analyse a reference reel (the owner's inspiration videos or a Lovable job's reference clips) into measured editing findings - cut rhythm, caption tiers and timing, fonts, exact colours, blend modes, text placement relative to the face, entrances/exits, depth/masking, UI graphics, transitions, grade and the SFX map - and file them for the style skills. Use when asked to analyse/study/break down/match a reference video, "what techniques does this use", or when a job attaches references. Start with `p1m analyze-ref <video>` (automatic measurement), then verify and add what it cannot see by eye.
---

# Reference analysis (p1m-reference-analysis)

**Goal:** measured facts, not impressions. Every claim gets a timestamp, and every colour a hex value sampled
from a frame. Keep **observed** and **inferred** separate; fonts are usually inferred. References are
inspiration: extract *techniques*, never copy a creator's layout or branding one-to-one.

The method is the one used for the 11 owner reels (`premium-reel/references/video_findings.md`; per-reel files
are in `premium-reel/references/videos/V<id>.md`, which is the format to follow).

## Step 1: `p1m analyze-ref <video> [--out dir] [--ocr-fps 4]` (automatic, ~3–6 min per reel on the PC)
It writes `style.json`, `findings.md` and timestamped contact sheets (default
`references/_analysis/<name>/`, gitignored). Everything it reports is **measured**:
- **Cuts and rhythm:** ffmpeg scene detection.
- **Text events (OCR'd):** start/end, box, height (% H) and the spoken word.
  - OCR misreads on blurred frames are snapped to the transcript spelling.
  - One-frame animation fragments are dropped.
  - Text hidden behind the head is detected: "Fo | us" → "focus", marked *behind subject (depth)*.
- **Colours:** fill plus gradient endpoints (and a middle stop for 3-stop gradients), as the median over up to 5
  frames per element.
- **Placement vs the face:** above head, head top, across the face, chin, chest, beside head.
- **Entrance / exit motion** at the native frame rate: blur_scale_down_in, rise_from_below, slide_from_*,
  pop_in, blur_in, fade_*, drift_up_out, explode_out, cut, each with a duration and the start / end state
  (`from` / `to`: offset, scale, sharpness). It also reports:
  - `visible`: the element's real on-screen span, refined from OCR;
  - `smear`: motion blur, e.g. `h0.14` is a horizontal smear 14 % of the frame width;
  - `method: colour_mass`: read from the word's own colour, used when its shape was unreadable;
  - `from_group`: the exit was taken from its lockup;
  - `swap` / `swap_from` / `swap_to`: a running-caption word replaced in place;
  - `at_cut`: the move rides a shot transition.
  How it works: the element is tracked frame by frame on a colour projection that separates the text from its
  background. Templates are masked to the glyphs, blurred copies are tried for smeared frames, and the frame
  is padded so half-off-screen positions match.
  Re-measure only the motion of an existing analysis with `p1m analyze-ref <video> --out <dir> --motion-only`.
- **Caption lead/lag** against the spoken words.
- **SFX candidates:** transients that aren't speech, with a type guess.

**Accuracy** (`scripts/validate_analyze_ref.py`, against the hand-measured V5119 and V14457): 34/38.
- **Colours: 18/22 within ΔE 10**, mostly ΔE 0–5.
- **Timings: 2/2.**
- **Motion: 14/14.**
  - The original 5 hand-measured moves all pass, including the smeared slides and the explode exit.
  - The other 9 were checked by eye while building the reader. They are regression checks, not blind.
  - A blind random spot-check got about **7 of 10** readings right.
- **Trust the motion *kind* more than the numbers:** offsets late in a fast exit can overshoot.

**Known blind spots (check these by eye):**
- **Running-caption swaps can be missed.** When one word replaces another in place and OCR never caught the
  outgoing word, the swap can read as a small slide / shrink instead of `cut`.
- **Early exits for drifting elements.** An element that keeps drifting slowly (a long ease-out) can get its
  `visible` end too early; its exit is then wrong. Check exits of anchor words by eye.
- **Zoom / whip transitions.** Scene detection misses them, so text riding one reads as explode / slide
  without `at_cut`.
- Words that flicker, colour-cycle or echo-trail can be missed or matched to another instance of the same word
  (the V14457 skit).
- Per-letter staggered builds are reported as one element.
- Fonts are **not** identified.
- Blend modes are not detected (check for Difference by eye).

## Step 2: verify and complete by eye (quick mode, cloud job "references" stage, ≤5 min per clip)
1. Open the contact sheets next to `findings.md`.
2. Fix anything the blind spots above affected.
3. Note:
   - the caption tier system and words per page;
   - type families;
   - the 2–3 dominant accent colours (sample hex at 1–2 frames);
   - text placement vs the face;
   - any depth (text behind the subject);
   - UI elements;
   - transition types;
   - the grade (warm/cool, contrast).
4. Output 5–10 bullets, each technique paired with the engine op or effect that reproduces it (see
   `premium-reel/references/engine_mapping.md`). Use them as inspiration for the current edit.

## Full mode (owner asks for a breakdown or a new style rule)
1. Frames:
   - `fps=6` full-res stills (`f6/NNNN.jpg`, t = (N−1)/6) for animation timing;
   - 2 fps timestamped contact sheets for structure.
2. Transcript with word times: `p1m transcribe` on a scratch project, or faster-whisper directly. Caption
   timing is measured against word onsets (lead/lag in frames).
3. For each text event, record:
   - start/end;
   - entrance and exit (preset-like name, duration in frames, blur/scale/overshoot);
   - tier (hero/support/micro);
   - size (cap height % H);
   - position (x, y as fractions; relative to the face box);
   - font guess;
   - colour/gradient (hex);
   - blend (difference shows as inverted text over light areas; screen/soft-light as lift);
   - whether the subject occludes it (behind-subject).
4. UI/graphics: build order, timing per item, styling (fill, stroke and glow hex), exit.
5. Camera: punch-ins (scale %, easing, on which word), whips, shakes, speed changes.
6. Sound: an onset/transient map over the music (`p1m analyze` audio report or a spectrogram), and which
   visual events have SFX. Classify each sound (tap, whoosh, riser, impact, chime) by ear-like features:
   duration, spectral centroid, attack.
7. Write `V<id>.md` with sections: summary, hook (0–5 s beat by beat), caption system, typography and colour
   table, placement, animation table, graphics/UI, depth, camera, sound, grade, "what to steal" (techniques →
   engine ops), and open questions.
8. Update `premium-reel/references/video_findings.md` (catalogue + technique index). Propose skill-rule
   changes to the owner; don't silently rewrite the style authority.

## Rules
- Hex values come from pixels (avoid antialiased edges and compression blocks; sample the flat interior).
- Fonts: give the nearest library match (`library/fonts/FONTS.md`) and mark it *inferred*. Ask before adding
  any licensed font.
- Don't upload reference videos anywhere. Keep them out of git (`references/` is gitignored); third-party
  content stays on the owner's machine or in the job's sandbox.
