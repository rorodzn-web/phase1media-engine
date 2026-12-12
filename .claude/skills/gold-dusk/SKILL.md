---
name: gold-dusk
description: "Gold Dusk" (Gold Dusk Kinetic) - Phase1Media talking-head style from the owner-picked Instagram reel DfSU1lKPC2w, tuned by the owner on the gold-dusk-0088 test edit (2026-11-29). Stacked headline lockups in the head band (small white Poppins setup + connector, one big gold Anton payoff word BEHIND the head, slight 3D tilt), single white chest words swapped on each spoken word with subtle iPhone taps, breathing push/pull zooms that hold the head top at y 0.30, a low-key dusk grade with only the background dimmed, and a glitch into a black end card where the last lockup holds. Use when the owner says "Gold Dusk", "gold dusk kinetic", "like the dusk reel", "the gold-on-dusk style", "edit it like the DfSU1lKPC2w board", or asks for stacked headline lockups with one gold word behind the head.
---

# Gold Dusk

The owner's first board-built style ("edit this like the Gold Dusk board"), approved on IMG_0088 after two review
rounds (render v7 -> v9 -> the v9 review; timeline **v11** holds the approved state).
- **Generator:** `p1m/recipes/styles/gold_dusk.py` (style id `gold_dusk`, caption system `gold_dusk_lockups`).
  It reproduces the approved plan exactly from a beat sheet (see section 6).
- **Reference edit:** `projects/gold-dusk-0088` (`exports/gold-dusk-0088_v0011_final.mp4`, plan.json, timelines v2
  base / v11 approved). Copies of its scripts are in `reference_build/` (make_base, make_plan, make_look_lut).
- **Style board (on the owner's PC only, not in git):** `Z:\Phase1Media-Editor\References\style_boards\DfSU1lKPC2w\`
  (`style_guide.md` = the measured 1:1 recipe, `style_tokens.json`, `board.json`) and the owner overrides in
  `References\style_boards\INDEX.md`.

Authority: owner's words > the owner overrides below > this skill / its board > premium-reel defaults (hard rules,
safe area, never invent data, sparse sound). Premium-reel's gradients, recipe C and League Spartan heroes do NOT
apply here.

## 1. The look in one paragraph
Low-key dusk: a dark, warm-green grade with crushed blacks, the background blurred and dimmed, a heavy vignette, so
the white and gold type carry the brightness. Each idea's key line is a **lockup** in the head band: a small white
setup line above the head, a small white connector, and one huge **gold** condensed word passing behind the head
(the payoff). Between lockups the rest of the speech runs as **one white word at a time at the chest**, swapped
hard on each spoken word. The camera **breathes**: a fast pull-out from a tight frame 1, a push onto every payoff,
a pull back as the chest words run. The ending glitches into a **black card** where the last lockup holds alone.

## 2. Owner overrides (win over the board)
- **No horizontal light-streak line** on the big words (the board's "streak birth"). Words keep a blur / stretch birth.
- **Lighter grade** than the board: the look LUT uses exposure power 1.35. The subject stays bright; only the
  background is dimmed (35 % #05080A rect on the background layer + depth blur + vignette 0.62).
- **Subject warm and a bit more vibrant than the source:** skin, hair and lips ~1.07x saturation plus a warm push;
  only the background is muted (~0.62 sat). This is baked into the LUT (`look()` in the generator).
- **Taps:** subtle real iPhone taps (`iphone_typing_caitlin_01..06`, -17 dB) on the small white chest words only.
  None on the head-band lockup words, none on the gold keywords.
- Text styling and animation were approved as built: change them only on the owner's word.

## 3. Type, colour, layout (1080x1920; sizes are fractions of frame width)
| Role | Font | Size | Colour | Layer / position |
|---|---|---|---|---|
| Setup line (<= 4 words) | Poppins 700 | 0.088 (shrinks to fit 0.84 W) | white #FDFDFD, shadow 0 3 12 rgba(0,0,0,.35) | foreground, y 0.195, centred on the head x |
| Connector under a setup | Poppins 700 | 0.062 | white | y 0.248, offset +0.10 right |
| Connector tag (no setup) | Poppins 700 | 0.075 | white | y 0.25, on the keyword's top-left (keyword left + 0.09) |
| Payoff keyword | Anton 400, caps | min(0.34, fit to 0.79 W) | gold #F5CC11, glow #DEB20D99 blur 16 | behind_subject, y 0.33 (stack) / 0.338 (tag) |
| Spoken ? / ! | Anton 400 | keyword size | white | separate glyph 0.012 W right of the keyword, dropped in |
| Chest word | Poppins 700 | 0.095 (fit 0.84 W) | white | foreground, y 0.675, one word per page |
| End card | the last lockup, same positions | | | z 6 on a black rect, slow 1 -> 1.04 drift |
- Exactly one gold word per lockup (the payoff). The keyword + glyph are fitted inside x 0.07-0.86 (IG UI on the
  right); a full-width pair sits on the safe centre 0.465.
- Lockups tilt in 3D (rotate_y +7 / -6 alternating, perspective 900).
- Head-band and chest y values assume the camera holds the head top at y 0.30; when it can't (no camera, or the
  anchor clips) the generator shifts them with the head (`dy`).
- No red verdict word, chrome list caps, metaphor graphics or close-up side words yet (board extras, see 7).

## 4. Motion
- Setup / connector words: blur-in 0.12 s (blur 14) on their own onset (start = word - 0.02 s; the very first word of
  the reel at 0.03 s, frame 1). They build word by word and hold as a group.
- Keyword: stretch birth 0.14 s (blur 18) at word - 0.06 s. Glyph: drop 0.12 s at word end + 0.02 s with a -18 dB
  impact.
- Lockup end = the next spoken word (the chest words take over); the keyword outlives the line by 6 frames.
- Exits never repeat back to back: **split** (setup slides left, connector right, keyword 5-frame flicker), then
  **dissolve** (blur / fade), then **flicker** (everything flickers out). The lockup before the end card **rides the
  transition** (no exit; the glitch carries it, then it holds on black).
- Chest words: no entrance, no exit (hard swap), start = word - 0.01, end = next word - 0.01. A word under 0.10 s
  shares the page with the next one.
- Camera (keyframes, every key anchored so the head top stays at y 0.30): x1.80 at frame 1 -> x1.32 over 26 frames
  (ease_out); per lockup a hold, then a push to 1.66 / 1.72 / 1.60 / 1.70 ending at min(payoff + 0.40, lockup end -
  0.06); as the chest words run a pull to 1.24 / 1.32 / 1.20 / 1.28 over 0.6 s; +0.02 drift to the end.
  Push ratios 1.21-1.42, pulls ~0.75 (board 1.2-1.7 / 0.65-0.8). Intensity Light scales the zoom amount by 0.6.
  The style's camera replaces the generic `subtle_zoom` (select `subtle_zoom` to get it; untick it for no camera).

## 5. Grade, background, sound
- `set_look_lut` = `projects/<p>/luts/gold_dusk.cube`, written by `gold_dusk.ensure_look_lut()` on the first plan
  (same bytes as make_look_lut.py) and reused after, so a per-plate retune of the cube survives re-plans
  (`beats.extra.lut` points at another cube). Applied after the HLG/log input transform.
- `depth_blur` (focus 0.42, blur 18) + the 35 % dim rect on the background layer up to the end card (+0.1 s);
  vignette 0.62 and grain 0.05 over everything.
- SFX (all CC0 in library/sfx/real): whoosh `swoosh_air_qubodup.mp3` -16 dB into the first payoff (and every 4th
  lockup); soft riser `riser_rizzard_soft.wav` -20 dB hitting the final payoff (starts 1.95 s early); whoosh -14 dB
  into the end-card glitch; -18 impact on a ? / ! glyph; taps -17 dB on chest words. Nothing else.
- Music only if supplied/licensed (the board infers a light bright bed under the end card). Export -14 LUFS.

## 6. Build steps
1. `p1m init / ingest / transcribe / analyze`, then a base timeline: 9:16 output, `remove_camera_moves`, captions
   hidden, the pacing cut you want. **For an end card**, add a tail after the last word joined by a cut (on 0088:
   c002 = the last 0.44 s slowed to 0.3x, ~1.5 s under the card) - see `reference_build/gold_dusk_0088_make_base.py`.
2. Write the beat sheet from the transcript (one lockup per idea; payoff = the word the line pays off on; everything
   else runs at the chest). `beats.json`:
   ```json
   {"heroes": [],
    "extra": {"lockups": [{"setup": [0,1,2,3], "connector": [4,5], "payoff": 6, "text": "CHILD"},
                          {"connector": [10], "payoff": 11, "text": "LIFETIME"}],
              "chest": [[7],[8],[9]],
              "end_card": {"at": 3.04, "from_last_lockup": true},
              "head_top": 0.235}}
   ```
   Word indices are into the base timeline's caption words. Lockup keys: `setup`, `connector`, `payoff`, `text`,
   `color` (gold | white), `until`, `exit` (split | dissolve | flicker). `end_card`: `at` (default: first cut after
   the last word), `from_last_lockup`, `lines` (owner-GIVEN text only, e.g. a handle they asked for),
   `transition` (glitch | none). `head_top` = measured plate head top when the tracker is off; `lut` = another cube.
   - Without `lockups`, they are derived from `heroes` (or auto heroes): payoff = the hero word, the <= 6 words
     before it in its phrase = setup (<= 4) + connector (last 1-2). Fine for previews, not for delivery.
   - **No `end_card` = no end card** (a note says so). Never invent a brand line, CTA or handle for it.
3. `p1m recipe <p> --style gold_dusk --effects subtle_zoom --beats beats.json -v <base>` (validates the plan
   against the base; prints notes), then `--apply` to save it as one new version. From Python:
   `make_plan(p, {"style": "gold_dusk"}, beats, version)` (no `effects` key = the style default `subtle_zoom`;
   `"effects": []` = no camera). On the CLI pass `--effects subtle_zoom` explicitly: an empty `--effects` means none.
4. Draft render (SAM 2 masks for the keywords and the background layer), frame QA, final.

## 7. QA
- Every keyword sits behind the head (matte clean on hair; if SAM 2 flags a range the keyword moves to the
  foreground - tell the owner) and never across the face; setup lines clear the IG top bar (y >= 0.12).
- Exactly one gold word per lockup; every word on screen was said (the ? is the spoken punctuation).
- Chest words clear the chin at the pushed-in zoom (on 0088 y 0.675 = the black shirt); if they hit the face, move
  `CHEST["y"]` for that edit via `head_top` / a plan tweak, not the generator.
- Head top stays near y 0.30 through the pushes (check the frames at each push end); the 1.6-1.8x zooms need a
  sharp source (4K or a 1080 phone close-up as on 0088) - on soft or 16:9-reframed footage use Light intensity.
- Taps only under chest words, -17 dB; no SFX outside the list in section 5.
- End card: glitch exactly on the cut, black from cut + 0.02, the last lockup holds ~1.5-2.4 s without a jump.
- Not built (board extras): light-streak birth (owner removed it), red verdict word, chrome-grey list caps,
  close-up side words, rolls on later pushes, light-leak / zoom-blur designed cuts (pick `light_leak` /
  `smooth_zoom` in effects for cuts), metaphor graphics (box, growth line, textured word), neon light trails.
