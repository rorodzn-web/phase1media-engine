# Brief: frame-level editing analysis of a vertical reference reel

You are analysing short-form vertical (9:16, 720x1280) reference reels so that their editing
techniques can be turned into a reusable editing skill ("Premium Reel"). Your job is measurement and
description, not opinion. Write for an editor who must reproduce the look exactly.

## Inputs (per video id `<id>`)
- Source: `Z:\Phase1Media-Editor\References\Video-<id>.mp4`
- `Z:\Phase1Media-Editor\References\_analysis\V<id>\sheet_NN.jpg` — contact sheets, 2 fps, 6x3 tiles,
  each tile stamped with its timestamp (hh:mm:ss.mmm). Start here; read every sheet.
- `...\V<id>\f2\NNNN.jpg` — the same 2 fps frames at 360 px wide (frame N = t (N-1)*0.5 s).
- `...\V<id>\f6\NNNN.jpg` — full-res (720x1280) frames at 6 fps (frame N = t (N-1)/6 s). Use these to
  zoom in on text entrances/exits, transitions, fonts and colours. Read as many as you need, but be
  selective (look at a moment's 3-6 neighbouring frames, not the whole folder).
- `...\V<id>\transcript.txt` and `words.txt` (word@start_seconds, faster-whisper large-v3).
- Python with Pillow/numpy: `Z:\Phase1Media-Editor\phase1media\.venv\Scripts\python.exe` (run with `-I`).
  You may use it to sample pixel colours (hex) or crop/zoom regions. Write any scratch scripts/images to
  `...\V<id>\scratch\`, never elsewhere. Do not modify the source videos or other folders.

## What to document (be concrete: times, y-positions as fraction of frame height, hex colours)
1. **Overview** — length, topic, creator type (agent, agency, videographer…), format (talking head,
   b-roll montage, hook compilation…), overall energy (luxury/cinematic vs. high-energy educational).
2. **Transcript** — clean spoken text with segment times (fix obvious Whisper errors using on-screen text).
3. **Caption system** — every distinct text style you see. For each: role (hook headline / hero word /
   support line / running micro-caption / label), font category + closest named font match (e.g.
   League Spartan Black, Archivo Black, Montserrat ExtraBold, Poppins, Inter Thin, Playfair/Bodoni,
   script…), weight, case, size (cap height as % of frame height), colour or gradient (sampled hex),
   outline/shadow/glow, opacity, apparent blend mode (normal, reduced opacity, difference, overlay…),
   words per caption group, line breaking.
4. **Placement vs. subject** — where text sits relative to the face/head/torso (above head, behind head
   with subject masking, chest, left/right of subject, on environment surfaces in b-roll). Note every
   instance of text composited BEHIND the subject (hair/body occluding letters). Note what text avoids.
5. **Text animation** — entrance and exit per style, measured in frames/seconds from the 6 fps frames:
   fade, blur-in, scale (from→to %), slide/rise direction, per-word or per-letter build, light-streak /
   glow reveal, typewriter, mask wipe, flicker. Timing vs. the spoken word (lead/lag in seconds).
6. **Pop-up UI / motion graphics** — pills, buttons, chat bubbles, notification cards, app UI, browser
   windows, 3D cards/carousels, photo grids, logos, icons, arrows, highlight boxes, progress bars,
   counters, charts/graphs, listicles (numbered/ checklist builds), maps. For each: what triggers it
   (which spoken word), look (fill, border, radius, glow, shadow, colours), build animation & duration,
   how multiple items stagger, how it exits.
7. **Depth / compositing** — subject cut-outs (text or graphics behind subject), background
   replacement, ghost/hologram duplicates of the subject, scan-line or glitch textures, parallax.
8. **Editing rhythm & transitions** — list every cut with time; shot types (A-roll/B-roll), punch-ins,
   zooms, whip/blur/flash/glitch transitions (frames), speed ramps, average shot length.
9. **Hook (first 0–3 s)** — beat-by-beat: what is on screen at 0.0 / 0.5 / 1.0 / 1.5 / 2.0 / 3.0 s and why it
   works (audience call-out, problem, promise, result, curiosity).
10. **Colour grade & look** — bright/airy vs. moody, contrast, skin, saturation; any vignette/grain/bloom.
11. **Audio cues visible** (if any, from the waveform-free context you have) — skip if unknowable; do not
    guess sound effects.
12. **Reusable rules** — 5–12 bullet rules that this video demonstrates, phrased as instructions.
13. **Best example frames** — list the 6–10 most instructive frame paths with one-line captions.

## Output
Write your findings to `Z:\Phase1Media-Editor\References\_analysis\V<id>\findings.md` (one file per
video, markdown, aim for 150–350 lines). Mark anything inferred rather than seen as *(inferred)*. Font
names are visual matches — say so. Then reply with a short summary (≤ 25 lines) of the most distinctive
techniques per video, plus the findings file path(s).
