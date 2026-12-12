---
name: gold-page-cutaway
description: "Gold Page Cutaway" - the owner-approved Phase1Media talking-head style first built on the EyeFly masterclass reel (2026-11-30). Honey-gold League Spartan hero words behind the speaker's head, white Poppins word-by-word micro captions, and full-screen cutaways to a blank textured paper page that carries the captions as ink + deep-gold type with simple build diagrams (steps, pulse dot, bars, hub). Includes the 16:9 to 9:16 face-tracked plate with extended headroom. Use when the owner says "Gold Page", "the EyeFly style", "like the EyeFly edit", "paper page cutaways", or asks for a talking head with textured-page cutaways.
---

# Gold Page Cutaway

The owner's own approved edit, saved as a style ("That edit is great. Let's save that as a new style", 2026-11-30).
- **Reference render:** `projects/eyefly-reel/exports/eyefly-reel_v0012_final.mp4` (32.7 s, 1080x1920).
- **Style board (on the owner's PC only, not in git):** `Z:\Phase1Media-Editor\References\style_boards\p1m-gold-page\` (`board.html`, `style_guide.md`,
  `style_tokens.json`). The board has the measured numbers; this skill has the build recipe.
- **Reference build** (copied here so it survives the project folder): `reference_build/`
  - `make_plate.py`: 16:9 to 9:16 face-tracked crop + extended headroom.
  - `eyefly_make_base_full.py`: base timeline (pacing cut kept, auto camera/SFX removed, captions hidden).
  - `eyefly_make_plan.py`: the full design as a batch plan generator (helpers `hero`, `line`, `page`, `pword`,
    `pline`, `rect`, `MOVES`, `cam`/`K`). **Start every new edit in this style by copying it.**

Authority: owner's words > this skill / its board > premium-reel defaults. Everything in `premium-reel` that this
skill doesn't override still applies (hard rules, safe area, never invent data, sound decisions).

**Simpler caption variant:** the owner's 2026-12-07 rules (gold words only, always behind the head; every other
word a bold white chest caption; no support line above the head) are the **gold-page-simple** skill. Use it for
podcasts / multi-speaker clips or when the owner asks for simple captions.

## 1. The look in one paragraph
Two alternating worlds. **On the speaker:** a huge honey-gold (or white for names / non-payoff words) League
Spartan 900 word sits *behind* his head on the SAM 2 matte, a small white Poppins 500 support line sits above it,
and white Poppins 700 micro captions build word by word at the chest. The camera punches in on every hero.
**On the page:** a full-frame light paper texture whooshes in from the right and covers the speaker (and any
jump cut), and the same sentence continues as ink (#141414) and deep-gold type with a simple diagram that builds
on the spoken words, then slides out left. Roughly 1 page every 7-8 s, 3-4 s each; the last page holds to the end.

## 2. Plate (16:9 source)
- Face-track crop 760 px wide (scale 1.421) from `p1m analyze` on the original file (smoothed ~1.6 s, never
  jitters). Keep the hands in frame.
- Extend the headroom **without AI outpaint**: continue each column's backdrop falloff upward (median of 23
  frames, decay 120, clamp >= 0.42 v0), per-frame brightness offset, 18-row feather, light grain. Head top
  lands at 0.234 H. Works on smooth studio backdrops; on busy backgrounds ask the owner (paid outpaint needs
  approval).
- 9:16 sources: skip the plate; just measure the head top for the camera anchor.

## 3. Type and colour
| Role | Font | Size (fraction of W) | Colour | Layer / y |
|---|---|---|---|---|
| Hero on plate | League Spartan 900, caps | fit to 0.46-0.90 W | gold gradient #FFE07A -> #F5A524 (90 deg), glow #F5A52466 blur 14 | behind_subject, y 0.25-0.262 |
| Name / non-payoff hero | same | fit 0.86-0.90 W | white, glow #FFFFFF33 | behind_subject |
| Support above head | Poppins 500 | 0.058-0.062 | white | foreground, y 0.158 |
| Chest micro | Poppins 700 | 0.08 | white, shadow 0 4 14 rgba(0,0,0,.45) | foreground, y 0.725 |
| List number | League Spartan 900 | 0.068 | gold gradient | y 0.105 |
| Page hero | League Spartan 900, caps | fit 0.56-0.88 W | ink #141414, payoff in deep gold #E0A21C -> #B97409 | page, y 0.17-0.52 |
| Page small words | Poppins 500 (700 for 2-word support) | 0.052-0.085 | ink | page, top line y 0.165 |
- One gold payoff per idea. Names and "connective" heroes are white so gold keeps its meaning.
- Hero colour is chosen per composition (the owner's brief): gold read best on the grey studio backdrop.
  On a warm/gold backdrop pick a contrasting accent and say why.

## 4. Motion
- Micro words: blur-in 0.12 s on their own onset (start = word start - 0.02 s), exit blur 0.1 s in_cubic.
- Heroes: start = word start - 0.06 s. Rotate the 6 enter/exit pairs in `MOVES` so consecutive heroes never
  share a move (zoom_through/slide_right, stretch/drop, slide_left/rise, rise/slide_left, swing/zoom_through,
  drop/slide_right); 0.2-0.26 s in, 0.14 s out, blur 16.
- Camera: keyframed punches anchored so the head top stays at 0.255 H (`K()`), ease_out_back on the punch
  (+0.10-0.14 scale over ~0.22 s), slow drift between, a pull-out (ease_out) for names or list resets.
  Every move carries a reason.
- Page: media element (paper, cover) keyframed x 1.5 -> 0.5 in 0.2 s out_expo, and 0.5 -> -0.5 in 0.18 s
  in_expo at the end. Page words begin >= 0.18 s after the page starts (never before it arrives).
- Page diagrams build on the word that names them: step blocks wipe_up with 0.12 s stagger + a drawn arrow;
  a pulse dot with rings (scale 1 -> 4.2, fade); bars wipe_right 0.36 s; a hub with satellites popping 0.15 s
  apart and lines drawing into a gold circle. Line offsets are in frame-WIDTH units.
- Lists on the plate: minimal numbered list (01-04 in gold above the head, item hero behind the head), a
  camera size change on every item.

## 5. Sound
- iPhone taps (`real/iphone_typing_caitlin_01..06.wav`, rotated, >= 70 ms apart) on every small word:
  -12 dB on the plate, -14 dB on the page. None on heroes.
- Whoosh (`real/swoosh_air_qubodup.mp3`, peak 0.10 s) at page in (t - 0.08) and page out, -15 dB.
- Subtle impact (-18 plate, -20 page) on the hero/page payoff entrances.
- Music only if supplied/licensed (none on the reference).
- Export at -14 LUFS, -1 dBTP.

## 6. Build steps
1. Plate (section 2) -> `p1m init/ingest/transcribe/analyze` on the plate -> `p1m plan` -> base script
   (keep the pacing cut, `remove_camera_moves`, remove auto SFX, `hide_captions`).
2. Write the beat sheet: which sentences go on the page (lists of ideas, definitions, "here's why", the
   finale), which stay on the speaker (hook, name, emotion, lists of areas). **Put a page over every jump cut.**
3. Copy `reference_build/eyefly_make_plan.py`, change BASE/END and the sections, run, `p1m timeline batch`.
4. Draft render, frame QA (entry/middle/exit of every hero and page). The face-overlap warnings for text on a
   page are false positives (the page covers the plate); everything else must be fixed.
5. Read the render report: `composite.warnings` must not say "unreliable … moved … to foreground" (a behind-head
   word silently moved in front). Fix it (end the word away from a cut, add mask prompts) before delivery.
6. Final render; check loudness and send a <=25 MB preview.
