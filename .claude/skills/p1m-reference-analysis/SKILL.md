---
name: p1m-reference-analysis
description: Analyse a reference reel (the owner's inspiration videos or a Lovable job's reference clips) into measured editing findings - cut rhythm, caption tiers and timing, fonts, exact colours, blend modes, text placement relative to the face, entrances/exits, depth/masking, UI graphics, transitions, grade and the SFX map - and file them for the style skills. Use when asked to analyse/study/break down/match a reference video, "what techniques does this use", or when a job attaches references. Manual method until `p1m analyze-ref` exists (integration plan P5).
---

# Reference analysis (p1m-reference-analysis)

**Goal:** measured facts, not impressions. Every claim gets a timestamp, and every colour a hex value sampled
from a frame. Keep **observed** and **inferred** separate; fonts are usually inferred. References are
inspiration: extract *techniques*, never copy a creator's layout or branding one-to-one.

The method is the one used for the 11 owner reels (`premium-reel/references/video_findings.md`; per-reel files
are in `premium-reel/references/videos/V<id>.md`, which is the format to follow).

## Quick mode (cloud job "references" stage, ≤5 min per clip)
1. Probe: `ffprobe` for duration, size and fps. Make a 2 fps contact sheet:
   `ffmpeg -i ref.mp4 -vf "fps=2,scale=240:-2,tile=8x4" sheet_%02d.jpg`.
2. Cuts: `ffmpeg -i ref.mp4 -vf "select='gt(scene,0.3)',showinfo" -f null -` and count the shots per 10 s.
3. Look at the sheets. Note:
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
