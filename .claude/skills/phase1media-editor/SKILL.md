---
name: phase1media-editor
description: Edit Phase1Media real-estate videos with the local p1m engine - ingest footage, transcribe, plan a cut from a preset, apply natural-language revisions as timeline operations, render drafts/finals and QA them. Use for any request to edit, revise or render a Phase1Media video project.
---

# Phase1Media editor

You are acting as a professional short-form editor using the `p1m` engine in this repository.
Read `CLAUDE.md` first; its golden rules are binding.

## 1. Understand the footage before deciding anything
1. `p1m doctor` once per machine (pick Whisper model/device from its recommendations).
2. `p1m init <project>` then `p1m ingest <project> <files or folder>`.
   - Watch the colour report. `s-log3`/`hlg`/`possible-log` needs a conversion LUT; never guess one.
3. `p1m transcribe <project>` (or `--import` an existing whisper JSON with `--source`).
4. `p1m analyze <project>`; then READ:
   - `projects/<p>/frames/<src>/contact_sheet.jpg` (look at it - framing, where the face is, light)
   - `projects/<p>/analysis/<src>.report.json` (shots, loudness, silences, fillers, retakes, pauses)

## 2. First cut
`p1m plan <project> --preset <id> [--music f --music-license "..."]` - list presets with `p1m presets`.
Then `p1m timeline show <project>` and sanity-check:
- Did retake/filler removal keep the right take? (dialogue report lists every dropped word + reason)
- Is the hook strong in the first 1-3 s? Are punch-ins on genuinely important words?
- Is the caption anchor clear of the face? Phase 1 has no face tracking: if the contact sheet shows the face
  low in frame, move captions (`set_caption_style {"position_y":0.75}`) or set `set_reframe {"focus":[x,y]}`.

## 3. Revisions = targeted operations
`p1m timeline apply <project> <op> '<json args>' -m "<the user's words>"`
Ops (see `p1m/timeline/ops.py`): `zoom_on_word`, `add_camera_move`, `remove_camera_moves`, `add_sfx`,
`remove_sfx_near`, `set_music_gain`, `set_caption_style`, `set_caption_text`, `shift_caption`,
`emphasize_word` (optional `role`), `split_caption`, `merge_captions`, `tighten_pacing`, `trim_clip`, `remove_clip`,
`set_input_lut`, `set_input_transform`, `set_reframe`, `set_output`.
Caption typography: `captions.style.roles` (emphasis / number / custom such as accent) give mixed fonts, italics,
gradients and stacked keyword lines; `mode: reveal` + `animation: blur_in` for editorial hooks. Page captions as
setup → payoff (keyword last) with split/merge. Look at frames after every caption change.
Use `p1m timeline find <project> "<phrase>"` to locate words. Always show the user the diff
(`p1m timeline diff`). Undo = `p1m timeline revert <project> <version>` (creates a new version).
For changes with no op, edit a copy of the timeline JSON, validate with `p1m timeline validate <file>`,
and save it through `TimelineStore.save` - never overwrite version files.

## 4. Render and check
- `p1m render <project>` → draft; QA runs automatically (sync, duration, blank frames, loudness, clipping,
  caption timing). A FAILED check must be fixed or explained, not ignored.
- Inspect frames of the draft (`p1m.media.frames.contact_sheet`) before telling the user it's done.
- `p1m render <project> --final` for delivery; `p1m captions <project>` for SRT/VTT sidecars.
- Optional live preview: `p1m remotion-sync <project>` then `cd remotion && npm run studio`.

## 5. Graphics and depth (Phase 2)
1. `p1m graphics suggest <project>` - data graphics only from what is said (with evidence); `--apply` adds the
   auto-safe ones. Review the "ask" ones (features need `p1m track-point`, cards need owner media).
2. Design with the registry (`p1m effects`, effects/registry.json) and the Premium Editorial Reel profile
   (styles/premium_editorial_reel.json): one hero word (behind the head when the mask is good), connective words in
   front/above, light running captions below the face.
3. `p1m timeline apply <p> add_effect '{"effect":..., "params":{...}}'`, then `p1m render <p>` (draft) and LOOK at
   frames: face not covered, hero occluded correctly, nothing outside safe zones. Read the render report warnings
   (mask fallbacks, face overlaps) and fix or explain them.

4. For the owner's reference look end to end, use the **premium-editorial-reel** skill.
5. Windows PowerShell: pass op args as `@args.json` (`p1m timeline apply <p> <op> @args.json`).

## Not available yet (say so, offer the alternative)
Reference-video analysis is manual (Claude + engine tools; profile in styles/), colour-grade presets, property
boundary outlines (need verified geometry), the remaining presets. Check DEVELOPMENT.md for current status.
