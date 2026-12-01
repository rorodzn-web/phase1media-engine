---
name: swiss-split
description: "Swiss Split" - Phase1Media talking-head style combined from two owner-picked reels (2026-11-30). The speaker sits in a rounded card across the bottom third with the head breaking out of its top edge; one spoken word at a time sits above the card; the top two thirds are a Swiss-minimal stage of flat colour fields (near-black, warm grey, cobalt, orange) with titles typed letter by letter in Inter regular + bold and an orange caret ending in an orange full stop, hairline guides, mono corner labels, dotted circles, a 3D word wheel and 3D roll swaps; interface sounds (key clicks, mouse clicks, wheel ticks, one boom). Use when the owner says "Swiss Split", "speaker in the bottom third", "split layout like the Kallaway reel", "the Luca/typing style", or asks for the EyeFly v2 look.
---

# Swiss Split

Built for EyeFly v2. Owner brief: "the speaker is in the bottom third and the motion graphics and text are in the top
two thirds" (layout reel De_5mQ0R8PE); "the text style, animations, and overall theme should follow" reel
DfDSGbLgV4r; "similar types of sound effects".
- **Style board (on the owner's PC only, not in git):** `Z:\Phase1Media-Editor\References\style_boards\p1m-swiss-split\` (measured numbers, frames, rules).
- **Reference build:** `projects/eyefly-swiss/` (`scenes.py`, `make_assets.py`, `make_base.py`, `make_plan.py`) and
  the plate script `footage_src/eyefly/make_plate_split.py`; copies in `reference_build/`.

Authority: owner's words > this skill / board > premium-reel defaults (hard rules, safe area, never invent data).
Premium-reel looks (gold heroes, recipe C, behind-head words) do NOT apply here.

## 1. Layout
- **Split scenes:** speaker card x 0.067-0.934, y 0.735-0.918, radius 0.028 W; the head rises ~0.03 H above the card
  top. Stage for all titles and graphics: y 0.06-0.62. One spoken word centred at y 0.665.
- **Full-screen scenes:** short (0.5-4 s) personal lines on the 9:16 plate, same caption position, a small push
  (x1.08, ease_out_back) on the emotional word. **Switch layout on every dialogue jump cut** so it is never seen.
- No zoom on split scenes, ever (the card is fixed).

## 2. How the card + head breakout is built
1. `scenes.py` lists scenes (start, end, split/full, field) in timeline time -> `schedule.json`.
2. The plate script maps scenes to source time through the pacing-cut clips and renders every frame: full = the
   9:16 plate; split = field colour + the speaker scaled (0.64 for a 16:9 1080p source) into the card **plus the
   source rows above the card** (a plain rectangle up to the head top).
3. `make_assets.py` makes field PNGs with a rounded card-shaped hole. They sit on the **background** layer, so the
   rectangle above the card disappears except where the SAM 2 subject layer puts the head back -> the head breaks
   out of the card. All stage graphics are on the background layer too (behind the head).
- 9:16 sources: crop a wide band (head to chest) for the card instead of the 16:9 crop; check the head size
  (~0.09 H) and the breakout.

## 3. Type, colour, motion
| Role | Font | Size (fraction of W) | Colour |
|---|---|---|---|
| Key title | Inter 700 (bold word) + 450 (setup) in one line | 0.10-0.16 | white on black/cobalt, ink #121619 on grey/orange |
| Setup line | Inter 450 | 0.045-0.065 | same |
| Spoken word | Inter 700 | 0.052 | field text colour; white + soft shadow on full-screen |
| Corner / diagram labels | Space Grotesk 500 caps, tracking 0.18 | 0.022-0.03 | text colour at ~75 % |
- Fields: near-black #121619, warm grey #E4E1DC, cobalt #12679E, orange #E6915B. Accent orange #E6905C only on the
  caret, the final full stop, nodes, one bar/step; on the orange field the accent is white.
- Titles: `typed()` helper = typewriter (unit char, linear), the orange caret follows the letters and blinks, the key
  word ends with an orange "." typed as the last character. ~0.04-0.07 s per letter, synced to the spoken words.
- Swaps: `flip` exit + `flip` enter (3D roll). Section close: scale the title 1 -> 0.32 (in_out_cubic, ~0.4 s).
- Lists: the word wheel (one element per option, keyframed y/scale/opacity per slot, steps on the spoken item) or
  letter-labelled options (A / B) with a hairline divider and an orange node.
- Diagrams: hairline lines (width 2-3), filled ink blocks, dotted-circle PNGs (`dots_white/ink.png`), mono labels.
- No gradients, glows, text boxes, or behind-head hero words.

## 4. Sound (all CC0, in library/sfx/real)
| Event | File | Gain |
|---|---|---|
| Each typed letter | `mech_key_mccreery_01..08.wav`, rotated | -22 (titles), -24/-27 (small lines); owner asked for these "a LITTLE louder" than -25 |
| Colour flip / layout cut / word swap / wheel step | `mouse_click_masgame_01..04.wav` | -15 to -18 |
| Pop-ins (steps, nodes, circles, bars) | `ui_click_ranner.mp3` | +2 (quiet file) |
| The single biggest reveal | `bass_boom_lordhannes_hit.wav` (swell peak 0.40 s) | -14 |
- No taps on the spoken-word captions, no whooshes on hard cuts. Music only if supplied/licensed (the theme reel
  runs on a ~112 BPM bed; offer an audition).

## 4b. Head breakout on EVERY card frame (owner: anything less "looks like a sloppy edit")
- Use **two sources**: a card-only plate (`make_plate_split.py --card-only`, every frame in the card layout) for the
  card scenes and the 9:16 plate for the full-screen lines (`make_base_v2.py` cuts the clips at the layout changes).
  SAM 2 then never tracks across a layout cut, so the field PNG can sit on the background layer for the whole scene
  and the head breaks out from the first card frame to the last. (A single plate that switches layouts breaks the
  matte for ~5 frames at each cut; hiding that by clipping the head at the scene edges was rejected.)
- Stage text and graphics go on the foreground (the head never reaches y 0.62).
- Pin the masks with `make_masks.py` (choke 0.4, feather 0.6, edge 1.4) for a clean hair edge on the light fields.
- Check the first and last frame of every card scene at full resolution before delivery.
- Key clicks at -22 dB (titles) made the voice's AAC true peak touch -0.4 dBTP: `make_masks.py` sets
  `export.true_peak_db = -1.5` for this timeline (the owner wanted the typing a little louder, not quieter).

## 5. QA
- Head breakout clean in every split scene (no grey halo from the plate rectangle above the card; if SAM 2 drops a
  range the render report says so: tell the owner).
- Stage text never below y 0.62; spoken word readable on every field; the caret lands after the last letter.
- Layout switches land exactly on the jump cuts (10.12 / 29.10 on EyeFly).
