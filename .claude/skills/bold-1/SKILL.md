---
name: bold-1
description: "Bold 1" - the FULL Bold look, talking-head style from the owner's liked reel (Instagram DgKjt71xR3c, 2026-12-10). One heavy lowercase geometric sans (Montserrat 800/900) in two colours only, white + hot orange #F15A07; running captions are ONE white word at a time at chest height; key phrases become two-tier hero stacks that sandwich the head (small setup word over a huge payoff word behind the head, optional second stack in front of the chest); spoken numbers become stacks; fast digital punch-ins that hold until a pull-out; one black-and-white beat for the negative line with a white slash; spin-blur / white-flash cuts; low booms on big events only. Face-locked camera (nose held centred) with captions that ride the head and a subtle sway on the stacks. Use when the owner says "Bold 1", "full Bold", "the whole Bold look", or "like that agent reel with the orange words"; plain "Bold" = ask Bold 1 or Bold 2 (bold-2 = captions only). Not premium-reel mode A ("bold kinetic").
---

# Bold 1 (the full Bold look)

Saved as a style from the owner's liked reel (2026-12-10: "Create a new style for this called Bold"). On 2026-12-12
the owner split it into **Bold 1** (this skill: the whole reel look) and **Bold 2** (`bold-2`: the captions-only version
first used on the holiday promo - colour per video, no black text, no B&W beat).
- **Style board (outside git):** `References/style_boards/p1m-bold/` (`board.html` with 64 cited frames,
  `style_guide.md`, `style_tokens.json`, `check.json`). Text copies in `references/` here (no reel frames).
- **Plan template + engine test:** `reference_build/make_plan.py` (helpers `stack`, `lower`, `shot_camera`/`K`,
  `bw`, `slash`, `house`). **Start every Bold edit by copying it** and replacing the BEATS block.
- Measured numbers, frame evidence and the 20-rule rulebook: `references/style_guide.md`. This file is the build
  recipe.

Authority: owner's words > this skill / its board > premium-reel defaults (hard rules, safe area, faces, never
invent data, licensed sound). Premium-reel looks (gradients, glows, recipe C, pills, glass cards, varied word moves)
do NOT apply here: Bold is flat colour, one font, two colours.

## 1. The look in one paragraph
A face-locked agent talking head where the type does the shouting. The camera is a stabilizer locked on his
**nose**: the nose stays at the centre of the frame (x 0.50, y 0.44) the whole time and the room moves around him.
Under the chin, one white word at a time swaps on every spoken word, and that caption **rides the head**: it is
pinned 0.125 below the nose, so whenever the head moves on screen the caption moves with it (it is never parked
in one screen position). On the 5-7 lines that matter, a small white setup word lands on top of a giant orange
(or white) payoff word **behind** his head, and sometimes a second stack builds **in front** of his chest at the
same time, entering from the other side. The camera punches in hard on that line and holds; when the stack
leaves, it pulls back out. Spoken numbers are stacks too ("four properties", "six months / one year"). For the
negative line the whole frame drains to black-and-white while a white slash crosses out the idea; a white flash
cut brings the colour back. A low boom lands on each of those big moments and nowhere else.

## 2. Type and colour (tokens in `references/style_tokens.json`)
| Role | Font | Size | Colour | Layer / y |
|---|---|---|---|---|
| Running caption | Montserrat 800, lowercase as spoken, punctuation kept | caption `font_size` 0.115-0.13 | white #FEFEFE, soft shadow | captions, y 0.555 (reel) / just under the chin |
| Payoff word | Montserrat 900, tracking -0.03 | fit 0.7-0.9 W; may overflow the edges for the loudest word | orange #F15A07 (the point) or white | behind_subject, y 0.22-0.47 |
| Setup word | Montserrat 900 | ~0.5x the payoff, overlaps its top by ~35 % | white | behind_subject, above the payoff |
| Lower stack | Montserrat 900 | 0.10-0.20 W per line, negative leading | white + one orange payoff | foreground, y 0.45-0.66 |
| CTA number | Montserrat 800 | ~0.85 W wide | orange #F06A09, white shimmer | caption band |
- Fonts are **inferred** from letterforms (double-storey a, single-storey g, round dots); Montserrat is in
  `library/fonts/montserrat`. If the owner names the real font, swap it here and in the template.
- **Light backdrops** (white wall, cyclorama): the white tier on the backdrop becomes ink #141414; orange stays
  the payoff; captions and lower stacks stay white on the clothes. (Adaptation; the reel had a dark teal set.)
- Running caption = `set_caption_style {mode:"word", max_words:1, font_family:"Montserrat", font_weight:800,
  animation:"none", shadow:0.006, position_y:<nose y + drop>, follow:{target:"nose", ref:[0.5,0.44]}}`.
  `follow` moves every caption by (nose on screen - ref) each frame (rendered by the compositor). The drop is
  "just under the chin": 0.125 in the reel's mid shot, ~0.18 in a close-up (face radius ~0.2 of the width).
- The caption keeps running under an **upper-only** stack; `hide_captions` only while a **lower** stack fills the
  chest band (the template's `lower()` does it).

## 3. Motion
- Stacks enter in 3-6 frames with heavy directional motion blur: `rise` (single stack, payoff first, setup 2-3
  frames later) or, for a double stack, upper `slide_right` from the left + lower `slide_left` from the right at
  the same time. Exits are the same smear, 4-6 frames. Hold 1.2-2 s; clear both stacks together.
- The first stack is on screen from **frame 1** (no static opening frame).
- **Face lock (the stabilizer look, every shot):** each camera move carries
  `lock {"at":[0.5,0.44], "smoothing":0.4}`: the tracked nose (analysis/<src>.facelock.json, keypoint R-CNN +
  optical flow per frame, computed on the first render or with `p1m facelock <p>`) is held on `at`. The engine adds
  the constant base zoom the lock needs per clip (render log: "face lock camNNN: zoom needed 1.18") and the key
  scales multiply it, so punches stay punches. Smoothing 0.4 s leaves the reel's residual head motion (nose s.d.
  ~0.45 % of the width) and the captions/stacks ride it; 0 = rigid (head frozen on screen). Shortcut for a whole
  edit: `lock_face {"at":[0.5,0.44],"smoothing":0.4}` (locks every move and fills camera gaps). Stacks use
  `track {"target":"nose", "offset":[x-0.5, y-0.44], "lowpass":0.5}` so they ride the same path (template:
  RIDE_HEAD).
- **Ride the head smoothly, never 1:1.** Copying the tracked nose every frame copies the tracker's jitter and
  reads as choppy (owner, 2026-12-12). Captions: `follow.smoothing` 0.5; stacks: `track.lowpass` 0.5 (zero-phase
  Gaussian: no lag, the head's real moves stay). Result on the fixture: captions glide at 0.34 px/frame median
  @1080 (reel: 0-1.5), max 1.9.
- **Stack sway (measured):** a held stack never sits still. After its slide-in it keeps creeping ~1-2 px/frame
  @720 (about 2 % W / 1.2 % H over a 1.5 s hold), grows or shrinks ~2-3 % and tilts ~0.5-1 deg, smoothly
  (#135-160, #211-249, #705-740, #925-956). Engine: element `idle {float_x 0.018, float_y 0.010, rotate 0.8,
  scale 0.025, period 5, phase}` shared by a stack's pieces (it moves as one), direction alternating per stack
  (template `sway()`). The running caption does NOT sway in the reel (0-1 px/frame): it only rides the head.
- Camera: one `keyframes` move per shot. Punch +18-45 % over 0.4-0.8 s, `ease_out`, about the locked nose, landing
  on the payoff word; **hold** it; pull out (to ~x1.0) as the stack leaves. About one camera event every 5 s.
  End on a close punch (~x1.4) for the share/CTA line. Every key needs a reason (the move's `reason`).
- Shimmer (optional, CTA or held number): `fx light_sweep` across white-on-orange. The reel's orange-over-white
  sweep is **not built** (closest: skip it).

## 4. Graphics
- **No** pills, cards, counters, glows, gradients-as-look or UI. Numbers the speaker says become stacks.
- **One drawn icon at most**, only for something the speaker names (the reel: a house for "your house"): round-cap
  orange stroke ~38 px @1080 drawn from one point in ~0.6 s (`house()`), behind the head.
- **Negative line**: white slash drawn upper-left -> lower-right in ~8 frames (`slash()`), plus the B&W beat.

## 5. Colour and cuts
- Grade: bright, natural, normal contrast (reel L 59-65). No look LUT unless the owner asks.
- **Owner override (2026-12-12, holiday promo review): "there should be no Black & White transitions."** Do not
  add the B&W beat (or its flash) unless the owner asks for it in that edit. The negative line keeps its slash and
  punch-in only.
- **HDR colour (cloud):** iPhone HLG needs libplacebo. Without a GPU, run `apt-get install -y mesa-vulkan-drivers`
  (software Vulkan) before rendering. The zscale fallback gives grey, flat skin; the owner rejected it. On software Vulkan the engine
  switches off libplacebo's contrast recovery, which draws line grids there.
- **B&W beat** (only when the owner asks; once per reel): `bw()` = full-frame grey shape on the overlay layer with `style.blend:"saturation"`,
  0.23 s fade in, held to the end of the negative line; return to colour on a cut, dressed with
  `set_transition flash` if the edit has one there.
- Real cuts only at section boundaries (~1 per 15 s), each dressed once: `set_transition zoom` (closest to the
  reel's spin blur; the rotation is not built) and `set_transition flash`.

## 6. Sound
- Low boom/impact on each stack entrance, the B&W drain, big camera punches and the CTA number (about 2 per
  10 s): `sfx: [{on:"enter", tag:"impact", path:"library/sfx/real/bass_boom_lordhannes_hit.wav", gain_db:-14}]`
  (CC0). **Nothing** on the running one-word captions.
- The reel runs a quiet music bed ~10 dB under the voice; music only if the owner supplies a licensed track.
- Master -14 LUFS (the reel measures -14.2).

## 7. QA (before delivery)
- Upper stacks read on the backdrop (ink on light walls) and the head occludes them cleanly; if SAM 2 drops a
  range the render report says so: tell the owner.
- No foreground text on the face; lower stacks sit on the chest and the caption is hidden under them.
- Only two colours on screen; one hero idea at a time; one B&W beat; at most one icon.
- Check the first frame (stack already moving), every stack's entrance frame, and the B&W start/end at full res.

## 8. Engine test (2026-12-10)
Template run on the `hormozi-dialed` fixture (first 11.5 s, white cyclorama): hook stack from frame 1, chest stack
with punch-in and boom, "six / months" + "later" double stack, B&W + slash + punch on "isn't". QA passed.
- **Works:** behind-the-head stacks (SAM 2 small, 0 flagged frames), captions running under upper stacks and hidden
  under chest stacks, held punches + pull-out, the `saturation`-blend B&W beat, boom cues.
- **Learned (now in the template):** caption `font_size` 0.115 (0.072 is a third of the reel's size); short
  payoffs (<= 3 letters) go above the head top or the head hides them; the slash and setup words are ink on light
  backdrops; lower-stack lines need (0.36 x size + 0.42 x next size) x 9/16 spacing.
- **Engine fix it needed:** word-mode captions in the compositor now use per-word layouts (`word_layouts`), so a
  long caption page no longer shrinks its words.

**Face lock + captions riding the head (2026-12-11/12, owner: "the face tracking keeps the speaker's head in the
centre the whole time … the captions follow that same tracking").** Measured on the reel (every 3rd frame, nose
by keypoint R-CNN, caption by OCR): shots 1 and 3 hold the nose at (0.50, 0.44) with s.d. 0.44-0.51 % of the width
while the background moves up to 13 %; in shot 2, where the head does move on screen, each caption copies the
nose's motion within ~0.2 % ("because": caption -0.042/-0.023, nose -0.041/-0.023). Captions sit 0.125 below the
nose. No head-roll lock is evident (the `rotate` option exists, off). Engine: CameraMove `lock`,
`captions.style.follow`, track target `nose`, ops `lock_face`/`unlock_face`, `p1m facelock`. Fixture re-run
(v48): nose on the centre line in every checked frame, base zoom x1.18/x1.23, caption offsets range +-2.6 % across
the cut, QA passed.
**Owner footage (2026-12-12): the img5842 holiday promo** (mid shot, three takes, light wall + tree), built from
the Bold 2 edit by `projects/img5842-gold/build/make_bold1.py`. This is the pattern for turning an existing Bold 2
edit into Bold 1:
- Re-colour the payoffs to flat orange; a double stack's lower line goes white.
- Track every stack and running caption to the nose: offset = old y - the old on-screen nose y.
- Add the stack sway and replace the camera with face-locked keyframe moves.
- Remove stickers.
- Keep the stack timing, so the PC's masks are reused (`p1m sync push --masks` on the PC).

What the frame check found:
- Mid shot: caption drop 0.14, lower stacks 0.16. The face lock needed only x1.13-1.16.
- The hook stack must start at 0.0, and long payoffs sit about 0.10 above the nose, so the head tucks into them.
- With no negative line, the B&W beat can serve as contrast for the reward line: it ends in a white flash on the
  payoff (the owner hasn't reviewed this yet).

Status: partial. The owner's first review rejected the B&W beat and the zscale colour (v34); v35 fixes both and awaits review. See DEVELOPMENT.md ("Bold style",
"Bold 1 on owner footage").
