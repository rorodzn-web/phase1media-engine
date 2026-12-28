---
name: p1m-motion
description: Motion graphics and kinetic typography with the p1m engine (Remotion compositor) - the effect registry (effects/registry.json, 40+ effects incl. colorized_difference recipe C), free-form add_graphic primitives (text, shape, line, arc, counter, bar, chart, media, icon, fx, group), motion presets and easings, per-word entrance/exit moves, keyframes, layers and depth (behind_subject via SAM 2), CSS blend modes, glow and motion light, tracking-pinned labels, and what is not built yet (3D, flares, speed ramps). Use when adding or changing text animation, graphics, blend modes, glows, counters, charts, listicles, depth text or any on-screen element.
---

# Phase1Media motion (p1m-motion)

Execution skill: the *look* comes from the style skill (premium-reel by default) and the owner's words. Read
`CLAUDE.md` § Phase 2 first. **The dialogue decides the graphic.** Never invent numbers, logos, testimonials or
media.

## 1. Registry first
- `p1m effects` lists the registry (`effects/registry.json`, generated from `p1m/graphics/effects.py`). Every
  effect has use cases, `avoid`, default animation, SFX tags, masking needs and cost. **Read the entry before
  using an effect.**
- Categories:
  - **typography:** editorial_stack, text_behind_subject, **colorized_difference**, word_morph, gradient_text,
    keyword_reveal, kinetic_words, underline, strike_through, stretch_text;
  - **data:** counter_pill, neon_arc, stat_bar, bar_chart, stat_card, percentage;
  - **real_estate:** price_display, property_stats, tracked_label, location_label, lower_third,
    feature_callout;
  - **media:** floating_card, card_stack, pip, parallax_cards, background_wall;
  - **ui:** neon_pill_list, glass_notification, countdown_screen;
  - **vfx:** hologram_ghost, light_sweep, glow_orb, gradient_wash, flash, vignette, grain, depth_blur.
- Apply: `p1m timeline apply <p> add_effect '{"effect":"<id>","params":{…}}'`. Adjust with
  `update_graphic`, `shift_graphic` and `remove_graphic` (by instance id, e.g. `fx003`).
- `p1m graphics suggest <p>` proposes data graphics **only from what is said**, with evidence.

## 2. Free-form compositions (`add_graphic`)
- Element = `{id, type, start, end, layer, z, x, y, width?, height?, opacity, props, style, enter, exit,
  keyframes, sfx, reason}`.
  - Types: text, shape, line, arc, counter, bar, chart, media, icon, fx, group (children).
  - Coordinates are fractions of the frame. Text size is a fraction of frame **width**.
- Text `props.spans[]`: `text, font, weight, size, color | gradient {colors, angle}, italic, tracking, shadow,
  glow {color, blur}, texture, case`, plus `align`, `line_height`, `fit_width`.
  - Use `line_height ≥ 1.2` with gradient fills, or descenders clip.
- **Layers:**
  - `background`;
  - `behind_subject` (SAM 2 matte; masks only those time ranges, cached; unreliable masks fall back to the
    foreground and the render report says so; tell the owner);
  - `foreground`;
  - `overlay` (grain, vignette, flashes).
- **Blend** (`style.blend`, CSS mix-blend-mode): normal, multiply, screen, overlay, soft-light, difference,
  color, …. CameraMotionBlur isolates blended layers, so set `"motion_blur": false` on any blended element's
  motions.
- Batch plans (`p1m timeline batch <p> plan.json`) can hold many `add_graphic`/`add_effect` steps, with time
  anchors `{"$phrase":"…","edge":"start","offset":-0.05}`. Example generator:
  `projects/hormozi-dialed/make_plan.py` (+ `v2_graphics.py`). This is the approved Premium Reel V2.

## 3. Motion
- `enter`/`exit` presets:
  - none, fade, rise, drop, slide_left, slide_right, scale, pop, blur;
  - wipe_left, wipe_right, wipe_up, wipe_down;
  - mask_reveal, typewriter, draw, grow, stretch, swing, flip, zoom_through, reveal_up (a word rises out of a fixed hidden line; White Page).
- Motion fields: `duration`, `delay`, `easing` (out_expo, in_expo, out_cubic, out_back, silk, …), `unit`
  (element, word, char or line) plus `stagger`, `blur`, `distance`, `motion_blur`.
- `idle`: looping sway `{float_x, float_y (W/H fractions), rotate (deg), scale (fraction), period (s), phase (rad)}`;
  starts at rest at its fastest, so it continues an entrance as a slow creep (Bold stacks: 0.018/0.010/0.8/0.025/5).
- `track.lowpass` (s): zero-phase low-pass on a tracked path; use 0.3-0.5 for text riding a head (no jitter, no lag).
- `keyframes[]`: `{t (s from element start), x, y, scale, rotate, opacity, easing}` for paths (diagonals, drifts,
  punch scales).
- **Owner rule: every big word gets its own entrance and exit, and consecutive words never share a direction.**
  Reuse the named moves from `make_plan.py` → `move()`:
  - entrances: zoom_in, from_left/right/top/bottom, diag_tl/br (a vertical preset plus an x keyframe), stretch,
    swing;
  - exits: out_left/right/up/down, fly_out, hold.
  - Durations: 0.16–0.26 s, blur 16.
- Camera: `add_camera_move` keyframes with a `reason`. Punch-ins use `ease_out_back`, anchored so the head top
  stays fixed (`KH()` in make_plan). Hero lockups move *with* the plate.

## 3b. Text animation library (`props.textfx`, built 2026-12-22)
64 text animations rebuilt frame by frame from five reels the owner picked (codes A01-A20, B01-B20, and set C =
C01-C24 from three more reels, repeats left out; board and sample videos in `Z:/Phase1Media-Editor/text-anim-library`). Any `text` element takes them; the renderer is
`remotion/src/elements/TextFx.tsx`, the catalogue `p1m/graphics/textfx.py` (`p1m effects` → `animation.text_fx`).
```json
"props": {"spans": [...], "textfx": {"in": "bounce_drop", "hold": "letter_wave", "out": "dust_away",
          "speed": 1.0, "accent": "#FFD400", "ink": "#111111"}},
"enter": {"preset": "none", "duration": 0}, "exit": {"preset": "none", "duration": 0}
```
- `in` starts at the element's start; `hold` starts when `in` has settled; `out` ends exactly at the element's end, so
  make the element long enough (frames at 30 fps ÷ speed, listed in `TEXT_FX`). Ids or codes ("A05") both work.
- The word keeps its own paint (colour, gradient, glow, soft shadow, stroke). `accent` = the second colour (crests,
  carets, highlight boxes, slot letters, falling letters); `ink` = dark text on a highlight box and pills.
- `speed`: 1 = the reference pace. Running captions usually want 1.5-2.5; hero words 1-1.3.
- `tag` = the word `split_reveal` shows between the halves, the `ticker_tape` text, the `parallax_layers` subtitle;
  `swap` = the word `strike_swap` rolls in, or the `word_cycle` list that replaces the last word (`["health", "fitness"]`
  or `"health|fitness"`; `speed` sets how fast it rolls: about 11 frames ÷ speed per word).
- Client captions: `caption_options.animations` (`p1m/recipes/caption_fx.py`) picks and times them by itself; per-slot speeds are
  `in_speed`, `hold_speed`, `out_speed`.
- Python: `textfx("B02", hold="sine_wave", speed=1.8, accent=...)`, or `kit.word(..., textfx=...)` (sets enter/exit to none).
- **Where they fit** (owner's idea: some for running captions, some for big hero words):
  - running captions: fade_up, rise, mask_rise, blur_in, letter_flip, word_stagger, typewriter_fast, blur_focus;
    stressed word: marker_highlight, highlight_swipe;
  - hero in: scale_punch, zoom_shake, blur_bounce, tracking_close, tracking_expand, slot_roll, split_reveal, scramble,
    decode_marker, rgb_glitch, extrude_3d, outline_extrude, liquid_fill_fast, count_up (a number that was said);
  - hero hold: light_sweep, letter_wave, sine_wave, weight_shift (variable fonts only), hand_jitter, outline_echo,
    liquid_fill;
  - hero out: diagonal_slice, shutter_close, pixel_break, gravity_fall, dust_away, zoom_into;
  - scripted moments only: strike_swap (a word that really is replaced in the speech).
  - set C running captions: pop_in, mask_slide, stretch, jelly, skew_slide; holds color_sweep, gradient_flow;
  - set C hero in: box_reveal, neon_flicker, spin_in, stroke_draw, letter_shuffle, pixel_reveal, echo_trail, explode_in,
    count_in (3-2-1, then the word), frame_draw, split_line_open, brush_stroke (ink word on an accent stroke),
    ticker_tape, parallax_layers, kinetic_stack (5 scrolling rows, a short word, full width), circle_text (a short
    phrase ending in " • ", small size: the ring is about the phrase's width ÷ 3);
  - set C hero hold: word_cycle (a list that was really said), gradient_flow (rainbow, or the word's own gradient).
- One hero animation on screen at a time, and vary them like every other move. Works with `layer: behind_subject`.

## 4. Recipe C and light (owner-approved looks)
- **Front hero words** use `colorized_difference`. Params: `text, gradient (sunset_deep | electric_deep | any),
  size, x, y, fit_width≈0.58, enter, exit, keyframes, sfx`. It builds the 5-layer stack (difference → color
  → soft-light → screen 22 % → screen glow 18 %). Keep it on the subject's torso, not over the bright wall.
  Tested identical to the hand-built V2 words.
- **Behind-head heroes**: gradient span with a subtle glow (`c1 + "66"`, blur 8) on `behind_subject`.
- **Light rays (owner-approved look, 2026-11-27).** Volumetric rays stream out of the letters themselves,
  ProRays-style, from a light behind the word that travels left → right.
  - `p1m timeline apply <p> set_light_rays '{"id":"<element id>"}'` uses the owner-approved defaults
    (`tokens.LIGHT_RAYS`: length 1.6, 64 copies, #FF8A1E, intensity 0.4). Override with `rays`, `origin` and
    `origin_to`; `"off":true` removes them.
  - Intensity: 1.0 was approved 2026-11-27; on 2026-12-10 the owner found it "too strong" and approved **0.4** ("Save that intensity going forward for this style"), now the default. Don't change it without being asked.
  - Put it on **one** element of a stack, e.g. the `color` layer of a `colorized_difference` instance, **with
    `{"rays":{"knockout":true}}`**. Without the knockout the rays wash recipe C letters to pale cream; with it the
    letters keep their exact colour and the rays stream out around them. Used on all 7 front words of V2 v41
    (blue words use `#1E7BFF` rays). Plain text (the approved Thanksgiving test) uses no knockout: the letters
    themselves glow.
  - Rays are screen-blended, so on near-white walls they barely show; pass `{"rays":{"blend":"normal"}}` there
    and check frames.
  - Cost: about 1 s per frame per rayed element on the PC, and much slower on cloud CPU. Use rays on 1–3 hero
    words, not every word.
- `anamorphic_flare` (registry): a band + starburst light from the "With Thanksgiving" reference. Built and
  matched, but **not the owner's pick**; the rays above replaced it. Use it only when asked.
- `glow_light()` in `make_plan.py` is the older haze/streak; it was superseded by the rays.
- Grain 0.07 and vignette 0.16 are the owner-accepted "minimal texture".

## 5. Not built yet (say so; offer the tested alternative)
| Ask | Status | Alternative now |
|---|---|---|
| 3D objects/cards (three.js) | P4 (`@remotion/three` layer; CloudAI-X three.js skills get vendored then) | `parallax_cards`, `floating_card` tilt |
| Anamorphic flare / real light leak | P4 | `glow_light`, `light_sweep`, `flash` |
| ~~Speed ramps, clip-to-clip transitions~~ | **built (P4)**: `set_transition`, `set_clip_speed` (see §7) | — |
| ~~Beat-synced cutting~~ | **built (P4)**: `snap_to_beats` (see §7) | — |
| ~~Spring morph text~~ | **built (P4)**: `word_morph` effect (shared letters spring to new positions; vertical gradients only) | — |

## 8. Kinetic toolkit: 3D camera, knock-aways (`p1m/graphics/kinetic.py`)
Built 2026-11-27 for the MPAMA 16:9 promo after the owner said flat, slow motion was "too 2D". Use it for any
motion-graphics promo, explainer or kinetic-type piece. Reference build: `projects/mpama-legacy-promo/make_kinetic.py`
(`music` = beat-synced, `vo` = synced to the presenter's words).
- `Scene(id, start, end)` is a **camera rig**: a full-frame group with `perspective` 1100 holding the scene.
  - Continuous moves: `camera(push=(s0,s1), orbit=(ry0,ry1), tilt=(rx0,rx1), dutch=(r0,r1), drift=(x0,x1))`.
  - Transitions: `enter_camera(...)` / `exit_camera(...)` with `whip_left|whip_right|flip|zoom|tilt_down|cut`.
  - Impacts: `shake(at)`.
- **Words:** `word(text_or_spans, at, x, y, size, rotation=…, move=…)`.
  - Moves: `slam` (260 % → 100 %), `pop`, `flip` (rotate_x), `spin`, `side_rise` (**sideways words**:
    `rotation=±90` along an edge), `from_left|right|top|bottom` (fast, with overshoot), `none`.
  - Word methods: `.knock(at, dir)` (impulse flight + spin + arc, motion-blurred), `.push(at, dy)` (kinetic stack
    makes room; call it ~0.24 s *before* the next word lands), `.out(at, move)`.
- **Hits:** `hit(text, at, from_=…, knocks=word_or_list)`. The word lands at `at`; victims fly from contact
  (`contact=0.45` of the travel), with a camera shake. Put the hitter on the **victim's row** so it reads as a
  collision. Owner-liked look (ref "MaxxPace kinetic type").
- **Other parts:** anything else (counters, rings, cards, pills) goes in with `add(el)`, using absolute times.
- **Sound:** `build(sfx={kind: {path, gain_db, offset}})` turns the scene's `cues` (impact / whoosh / pop) into
  SFX on the group. Use real files (owner preference): air swoosh, iPhone taps.
- **Rules learned:**
  - Keep static colour frames **outside** the rig (wipe them in). Moving content goes inside.
  - All rigs and frames go on `layer: foreground` (z orders them). `background` triggers SAM 2 subject masks.
  - Render at **60 fps** (`set_output fps 60`) for smooth motion; roughly 2× render time.
- **Engine behaviour this relies on (tested):**
  - **Nested motion blur:** a child inside a motion-blurred ancestor skips its own CameraMotionBlur. The ancestor
    already samples sub-frames, and nesting crashed Chrome.
  - **3D planes:** an element opens a shared 3D space only for children that move in 3D. A rotating card stays one
    flat plane, so there's no z-fighting with its text.
  - **Memory:** a Chrome out-of-memory failure re-renders at half the concurrency (`P1M_REMOTION_CONCURRENCY`
    overrides it).

## 7. Transitions and speed (P4)
- `set_transition {"kind": …, "clip_id": "<clip before the cut>" | "at": <timeline s>, "duration": 0.3}`.
  `"kind": null` removes it.
  - Kinds: `dissolve`, `flash` (dip to white; `color` to tint), `dip_black`, `whip_left`, `whip_right`
    (motion-blurred pan), `zoom` (push-through), `glitch` (RGB split + slices; keep it 0.2–0.3 s),
    `light_leak` (dissolve + warm light sweep).
  - Centred on the cut with handles, so the timeline, captions and dialogue never move.
  - Talking-head jump cuts usually stay hard cuts, with a whoosh. Use transitions between scenes or b-roll,
    or where the owner asks.
- `set_clip_speed {"clip_id": …, "speed": 2}` (constant; dialogue is tempo-corrected) or
  `{"clip_id": …, "ramp": [{"u":0,"speed":1},{"u":0.4,"speed":4},{"u":0.6,"speed":4},{"u":1,"speed":1}]}`.
  - A ramp mutes that clip's dialogue, so use it for b-roll or "Event Recap" energy.
  - Slow motion (<1) blends neighbouring frames.
- Editor-app chips: Whip pan → `whip_*`, Smooth zoom → `zoom`, Light leak → `light_leak`, Glitch → `glitch`;
  Hard and Match cut → no transition.
- Demo: `projects/p4-transitions-demo` (6 transitions + a ramp on the Hormozi plate).
- **Beat sync:** `snap_to_beats {"tolerance": 0.12, "sfx_tags": ["whoosh","impact"]}` (needs a licensed music
  track, or pass `"beats": [...]`).
  - It moves each cut onto the nearest beat by trimming or extending the outgoing clip, **only where no
    spoken word is gained or lost**. Blocked cuts are reported.
  - It optionally moves SFX peaks onto beats (whoosh +0.10 s, riser +1.95 s).
  - Read the note it prints and check the diff.

## 6. QA (always)
Render a draft and look at frames at every graphic's entry, middle and exit:
- no front text on eyes, nose or mouth;
- the behind-subject word is occluded correctly, and ≥60 % of its letters stay readable;
- the safe area is respected (top 220, bottom 380, left 75, right 150 px at 1080×1920);
- the blends hold mid-move.

Fix every face-overlap warning you introduced. The owner's approved front words on the chest are known and
accepted.
