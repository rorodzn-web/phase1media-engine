---
name: premium-reel
description: The "Premium Reel" editing system for 9:16 short-form video (real-estate agents, videographers, agencies, personal brands, education, promo and skit reels). It's built from the owner's Figma training board plus frame-level analysis of 11 reference reels. It covers speech-synced kinetic captions (hero/support/micro tiers, 4 typography systems, gradients, Difference blend, colour animation), subject-aware placement and behind-the-subject masking, text entry/exit timings, hook construction for the first 0–5 s, UI listicles (neon pills, glass notifications, countdown timers), pop-ups, 3D card carousels, counters, charts, hologram/depth effects, transitions, grade and sparse SFX. Use it when the user says "premium reel", "Premium Reel style", "make it premium", "edit like my Figma board / training board", or asks to plan, caption, animate, hook or review a vertical reel with kinetic captions, UI listicles, counters or depth text. Also use it when they ask what the Premium Reel rules are.
---

# Premium Reel

A complete editing system for vertical short-form reels. Treat captions as **designed, speech-synced
typography**, not subtitles. Turn spoken information into **progressively built UI and proof media**, and make
the **first 5 seconds** a designed headline sequence. Every element on screen must serve the spoken message.

Sources (details in `references/`):
- `references/figma_board.md`: the owner's own written brief (Figma "Editing style training board",
  file `3Mcudxf8bCRZyqPyU9K7ZQ`, node `4:2`). **This is the authority.** Where the reels differ, follow the board.
- `references/video_findings.md`: catalogue of the 11 reference reels (V1–V11), a cross-video technique
  index ("which reel shows X") and measured defaults. It links each reel's full frame-by-frame findings.
- `references/engine_mapping.md`: how each technique maps to p1m timeline ops, effects and primitives.
- The older `phase1media-style` skill covers V1–V4 in more depth. Premium Reel is the superset; use it
  whenever the user asks for Premium Reel.

---

## 0. Workflow

1. **Read the footage first.** Transcribe with word timestamps, build contact sheets, and find the head/face box
   and the free negative space for each shot. Classify each shot as A-roll (speaker) or B-roll. Note props that
   can host graphics (laptop or phone screens, walls, signs) and set lighting colours.
2. **Choose the intensity mode** (section 1). It sets fonts, palette, motion and SFX density.
3. **Write a beat sheet** from the transcript, one row per phrase:
   `t | words | tier (hero/support/micro) | emphasis word(s) | zone | colour | animation | graphic? | sfx?`
   - Mark the hook (0–5 s) separately (section 5).
   - Mark every **list, step, number, brand, place, example, result, comparison, person or proof** in the
     dialogue. These are the only candidates for UI and graphics (sections 6–8).
4. **Place text per shot** using the placement system (section 3). Analyse each shot's composition before placing
   any type.
5. **Build in the engine** (this repo, `phase1media-engine`; read its `CLAUDE.md`). Use timeline ops,
   `add_effect` and `add_graphic`, never engine-code edits. See `references/engine_mapping.md`.
6. **Render a draft and run frame QA** against section 11. Fix, re-render, then deliver.

### Hard rules (never break)
- No **readable foreground text over the eyes, nose or mouth.** Hero words go above or behind the head. If a
  hero word crosses the face, it must be *behind* it (masked, as in V11).
- A caption is never **fully readable before its word is spoken.** A ghosted/blurred lead-in of ≤0.2 s is allowed
  (the reels do this). UI can pre-empt a punchline only when it shows the creator's own words (V9 notification).
- **Never invent numbers, stats, testimonials, comments, logos, maps or footage.** Graphics show only what's
  said, or what the user supplied and confirmed. Label demo values as demo.
- Respect the **safe area** (section 3.3).
- Use SFX and music only if the user supplied them or their licence is verified. Keep SFX sparse.
- Ask before using paid services or tools.

---

## 1. Intensity modes (pick one per video; the hook may run one step hotter)

| Mode | When | Type system | Palette | Motion | SFX |
|---|---|---|---|---|---|
| **A. Bold kinetic** | education, videographer/agency promo, tips, hooks | League Spartan Black/Bold, Archivo Black, Montserrat (Alternates) Black, Poppins Bold; sentence/lower case | white + board brights (Sunset vs. Electric pair) | 150–250 ms blur/scale, word builds, light streaks, smears, whips | pop/click/whoosh on UI items and hook beats |
| **B. Editorial contrast** | agent brand, listings, lifestyle, authority | Didone (Bodoni Moda / Playfair / Instrument Serif / DM Serif) + Montserrat or Helvetica/Inter thin; italic serif accents | white + one muted accent family (slate, charcoal, copper, plum, maroon→copper, ice-cyan, royal purple) | blur-in 200–350 ms, long hero holds, eye-level masked heroes | shimmer for stats, soft whoosh, riser into reveals |
| **C. Expressive mixed** | skits, personality, curiosity hooks, comedy ads | Archivo/Poppins Black + bold italic serif or script, mixed sizes, rotations, environment-matched fonts | colours pulled from set lights; rotating hues per word | smears, echo trails, colour cycles/sweeps, glitch exits, ≤5 % overshoot | punchy but under the dialogue |
| **D. Minimal cinematic** | property tours, brand films, emotional | Inter/Helvetica light weights, tracked caps label + medium headline | white, soft greys, one muted accent | slow fades, long holds, no bounce | music-led, almost none |

From the board: **luxury and cinematic favour restraint; high-energy educational and promotional videos may use
more expressive motion and type.** Match hook intensity to the speaker, audience and goal.

---

## 2. Caption system

### 2.1 Three tiers (always together)
| Tier | Role | Size (% of frame height H) | Words | Typical font | Placement |
|---|---|---|---|---|---|
| **Hero** | 1–2 keywords per phrase: emotion, audience, claim, number | cap **5–10 % H** (numbers up to 15 %); width up to 90 % W, may bleed off the edges in hooks | 1–2 | mode font at 800–900, or Didone/italic serif | headroom (y 0.10–0.35) or at eye level behind the head; behind the subject when overlapping |
| **Support / connective** | small words completing the lockup ("If", "a", "on", "to learn", "be the first") | cap **2.5–4 % H** | 1–4 | same family Bold, or thin sans | above-left / below-right of the hero, overlapping it by 20–40 %; tucked into its shoulders/counters |
| **Micro / running caption** | every spoken word between hero moments | cap **2.2–4 % H** (x-height ≈1.2–1.6 % H in the thin style) | 1 (max 3) | thin/light sans (Inter/Helvetica Light, Poppins Light) in modes B/D; white bold sans (Poppins SemiBold) in A/C | chest/sternum, y ≈ 0.47–0.58, centred; or on the speaker's free side (V6) |

- **Phrase group = 1–5 words.** Break lines by spoken phrase. Never leave >2 s of speech without text.
- **Emphasise 1–2 words per phrase** with colour, gradient, scale, weight or slant. Everything else stays white.
- **Lockup anatomy** (board): `If` support (small white) → `you're` hero (oversized, Sunset gradient) →
  `a` connector (secondary, offset right) → `videographer` audience keyword (Electric, glow).
- **Mixing rules seen in the reels:**
  - heavy sans for the emotional word/verb, serif for the place/object word (V8);
  - bold sans for connectors, gradient italic serif for the emotional noun, roman Didone staircase for
    imperatives (V9);
  - weight/slant contrast instead of colour (Helvetica Bold hero + Light Italic support, V11).
- **Two-tier anchor/swap** (V10, V8): a top group at head level holds as an anchor ("WHY ?", "WHEN") while the
  bottom/chest tier swaps 2–3 times under it, or micro-captions keep running.
- **Slot stack** (V6): thin word on line 1 + bold anchor on line 2. A small slot word beside the thin word
  cycles through the filler words while the anchor holds.
- **Staircase** (V9): one word per line, alternating left/right offsets, ~20 % overlap. For imperatives
  ("Don't / listen / to them.").
- **One text tier at a time in calm modes:** hide micro-captions while a hero build is on screen (V9). In modes
  A/C both tiers may run together.
- Sentence or lower case by default. ALL CAPS only for shouts/interrupts ("STOP SCROLLING", "WHY"), Montserrat
  Black heroes in mode B (V8), or serif heroes ("LET ME"). Tight tracking (−1 to −3 %), leading 0.8–0.95.

### 2.2 Colour
**Board palette:** White #FFFFFF · Orange #FF7835 · Amber #FFA500 · Electric blue #00A8FF · Cyan #00E5FF ·
Lime #C5FF36 · Purple #A855F7 · Black #000000.

**Board gradients** (left→right or top→bottom, never rainbow): **Sunset** #FF7835→#FFA500 · **Electric**
#00A8FF→#00E5FF · **Neon** #00E5FF→#C5FF36 · **Violet** #6366F1→#D946EF · **Fire** #FF3838→#FFAD00 ·
**Ice** #FFFFFF→#70D6FF.

**Measured families** (pick one per video, plus white):
- *Warm vs. cool hook pair (A):* orange #F5D027→#F48847→#EE6A24 vs. blue/aqua #3A9CF6→#5DF6FA (V10);
  "you're" #FE8B40→#FE9B12, "videographer" #41ADFB→#1CBEFA with cyan glow.
- *Cool on warm footage (A/B):* indigo #211890, violet #6648FF, royal blue #1E51FF, serif gradient
  #7A6CFF→#3A4AC1 (V8).
- *Muted luxury (B):* slate #6A7A8E→#8696AE, charcoal #2B2A27, copper #864F33→#CE7E5A, ice-silver
  #6B7682→#B8CCD8 (V11).
- *Luxe gradients (B):* plum #381849→#C59ACE, ice-cyan #4B8B9B→#BCEEF0, maroon→copper #6C0029→#B97A57 (V9).
- *Rotating neon per word (C):* blue #5F87F9, pink #F467FA, amber #F6AC08, lavender #9180F8, magenta #F151F8 (V5).
- *Set-light palette (C):* sample the scene's practical lights/signs (bulb amber, neon blue) and use their
  complements (V7).
- *Problem/interrupt word:* solid red #EE2620 ("STOP") or #E61107 ("HELP"). **One red word per video.**
- *Numbers:* lime #9DFF6E, orange #EC8323, gold #895E2C→#CEA45F, neon pink #FC48C1 with glow, cyan #5CE1FF.

**Finish:**
- Glow only on the accent keyword, numbers and UI borders (screen-blended outer glow, ≈1.5–2.5 % H).
- A soft dark drop shadow (≈30–40 % black, small blur) is fine on heavy white/colour type over bright
  backgrounds (V8, V10). No outlines or boxes on hero type.

### 2.3 Blend modes and colour animation
- **Normal** for most type.
- **Difference** (board + V6):
  - Thin white micro-captions in Difference read on any background (white over a white laptop turns black).
  - Contrast words across a split light/dark panel ("CONT|RAST").
  - White over white in a stack can tint the overlaps (V5 #A300F6).
  - Use it as a system choice for micro-captions, or 1–2 times for effect.
- **Colorized Difference ("recipe C", the owner's chosen look for big bold words IN FRONT of the subject):**
  stack the same word 4×, all 100 % unless noted:
  1. white fill, `difference`;
  2. gradient fill, `color`;
  3. gradient fill, `soft-light`;
  4. gradient fill, `screen` at 22 %.

  Background texture (shirt, beard, hands) shows as light/dark inside the letters while the hue never changes.
  Never use plain Difference (it shifts orange → purple/blue) and never use reduced opacity.
  - Colours: orange `#FFC61A→#FF7A3D` (a touch deeper than ref `#FFDD00→#FF884D`), blue `#00BFFF→#4A86FF`
    (ref `#00C8FF→#528DFF`).
  - Keep these words over the subject (fit ≈ 0.58 W). Over a bright wall the stack goes dark.
  - Glow and lights go ABOVE the stack or behind the subject; under it they turn the letters muddy.
  - No CameraMotionBlur on blended layers (it isolates them); use preset blur instead.
  - **Use the registry effect `colorized_difference`.** It adds the 4 layers above plus a soft screen glow
    copy (18 %, blur 22). Gradient tokens: `sunset_deep` (orange) and `electric_deep` (blue). Pass the word's
    own `enter`/`exit`/`keyframes` moves.
    `p1m timeline apply <p> add_effect '{"effect":"colorized_difference","params":{"start":..,"end":..,"text":"dialed.","gradient":"sunset_deep","size":0.34}}'`
    Tested to produce the same element stack as the approved hand-built V2 words
    (`tests/test_colorized_difference.py`).
- **Motion light = volumetric light rays** (owner pick 2026-11-27, after the ProRays reference): rays stream out
  of the hero word's glyphs from a light behind it that travels left → right. The intensity is owner-approved:
  use `set_light_rays` defaults (p1m-motion §4). Use it on 1–3 hero words per reel. Text glow stays subtle
  (≈40 % alpha, small blur).
- **Reduced opacity (≈40–75 %) / Soft Light:** ghost or echo words, older lines in a build, translucent heroes
  (V8 "STUMBLE"), muted slate heroes (V11 ~85–90 %).
- **Colour animation (animate the colour, not the position):**
  - *pale→saturated fill* ≈0.5 s: "HELP" pink→red, "unnecessary" pale pink→maroon;
  - *coral→white ramp* on a comparison word ("average");
  - *white shine sweep* left→right 0.2–0.5 s ("cowgirl", "captions");
  - *colour wave* ~2 letters wide across a white word ("really");
  - *per-beat colour cycle* on a held word, white→orange→amber→yellow ("this!");
  - *dim earlier lines* to 35–50 % grey and keep the newest line white ("Start → Start with → a purpose.").

### 2.4 Fonts in the engine library
League Spartan, Archivo Black, Anton, Montserrat, Poppins, Inter, Manrope, Space Grotesk, Bodoni Moda,
Playfair Display, Instrument Serif, DM Serif Display, Cormorant Garamond (`phase1media/library/fonts`).

Seen in the reels but not in the library (ask the user before adding licensed fonts):
- Montserrat Alternates (single-storey a/g);
- Gilroy, Helvetica Neue / SF Pro (use Inter);
- Cooper/Recoleta-style soft serif;
- marquee-bulb and neon-script display fonts.

---

## 3. Placement (subject-aware)

### 3.1 Placement zones (analyse every shot; pick the best)
| Zone | Use when |
|---|---|
| **Upper headline** | there's negative space above the speaker (hooks, hero lockups; y 0.10–0.33) |
| **Behind subject, head-top** | big headline that benefits from depth; the head/hair/hat cuts the bottom or middle of the word (y ≈ 0.18–0.38) |
| **Behind subject, eye level** (mode B) | one huge word per sentence across the head; the face hides the middle letters, the ends stay readable (V11 "g…al") |
| **Torso** | supporting captions during dialogue (y 0.45–0.62) |
| **Left / right / free side** | subject sits off-centre; list items; micro-captions parked beside the speaker (V6) |
| **Split composition** | words at different emphasis levels: setup above the head, keyword at the chest |
| **Environmental** | B-roll or sets with walls, skies, screens, signs (text on the surface, behind foreground objects, DOF-matched) |
| **Motion-tracked / world-locked** | walking subjects, pans, punch-ins: pin the type to the plate so it moves and scales with it |

- Centred talking heads: face centre x ≈ 0.50, y ≈ 0.34–0.42 H; head top ≈ 0.26–0.33 H. Keep the top quarter
  free for type.
- **A-roll:** protect the face and expressions; hands and gestures may overlap text. Let the talent gesture
  toward side graphics (V8 map cards).
- **B-roll:** protect the product, architecture or feature; type frames it.
- Hero lockups move *with the plate* during punch-ins and zooms. Micro-captions may stay screen-fixed.

### 3.2 Behind-the-subject masking
- Put hero words on a layer behind the person (SAM 2 mask) wherever they cross the head, hair, hat or shoulder.
  Keep enough of each word visible to read it: ≥60 % of letters at head-top, or the first and last letters at
  eye level.
- Mask variants:
  - head-only, with hair and shoulders in front of the text (V10);
  - full head + hair (V2, V11);
  - **foreground sandwich**: text between a blurred foreground object and the subject (V7);
  - photo/map graphics behind the head (V8, V11).
- Support words, micro-captions and UI cards stay in front.
- If the mask is unreliable (fast hair, motion blur), move the word above the head rather than ship a broken matte.

### 3.3 Safe area (1080×1920)
- Preferred text area: inside **top 220 px, bottom 380 px, left 75 px, right 150 px** (the right margin clears
  the action icons; the bottom clears the caption/UI band).
- Normal text keeps 8–10 % side margins. Only deliberate hook bleeds may break this, and the meaning must
  survive the crop.
- Keep the lower ~30 % (hands, legs, platform UI) free of text except CTA graphics.

---

## 4. Text animation

| Animation | Spec | Use |
|---|---|---|
| **Blur-scale in** (default hero) | from 110–120 % scale, 30–60 % opacity, 12–20 px blur → 100 % sharp in 150–350 ms (2–3 frames at 6 fps), out-cubic/expo | hero words, all modes |
| **Blur reveal** | blur 12 px→0, opacity 0→1, 150–250 ms | support and micro words |
| **Word-by-word build** | each word on its onset (stagger ≈0.17 s); earlier words remain | hooks, lockups, staircases |
| **Light-streak birth** | a white-hot horizontal bar with an accent glow at the baseline that resolves into the word in ≈0.3 s; glow decays to a halo | the audience keyword of a hook |
| **Smear slide** | 1–2 frame horizontal motion-blur push in/out (rainbow-tinted trails in mode A) | bottom-tier swaps; hiding a dialogue cut |
| **Echo drop / trail** | 4–5 stacked offset ghost copies that settle in 1 frame | punch words (mode C) |
| **Per-letter fly-in** | letters arrive blurred/oversized/rotated, ~1 frame stagger, slight overshoot | CTA keyword, brand word |
| **Ticker window** | word slides right→left through a feathered window ~0.4 W wide | long words in a story beat |
| **Rise / slide in** | 30–60 px → 0, 250–300 ms | side items, support lines |
| **Colour animations** | section 2.3 | emphasis without movement |
| **Active highlight** | scale 100→104 %, glow up, 200 ms | current list item |
| **Exits** | fade+blur 3–5 f; disperse/drop (words split and drift, 0.3–0.5 s); slide right with streak smear (1–2 f); explode up (130–150 %, 1–2 f); slit/streak or block glitch (1 f); group exit (fade + scale 96 %, 200 ms); or hard cut on a framing change | match to mode: disperse/smear in B, glitch/explode in A/C |

- **Timing:**
  - Micro-captions swap on the word (0–0.15 s).
  - Heroes land between −0.2 s (ghost lead-in) and +0.4 s of the word; snap them to a nearby cut or punch-in.
  - Big stats may trail the number by 0.5–0.9 s.
- **Holds:**
  - Most heroes hold 1–1.6 s.
  - **Anchor heroes hold 3–4 s** while micro-captions run.
  - **CTA keywords hold 2–3+ s.**
- No excessive bouncing. Overshoot (≤5 %) only in modes A/C and on UI pops.

---

## 5. Hooks (first 0–5 s)

Treat the opening seconds as a **designed visual experience**: no logo, no intro, no empty frame. Frame 1 already
has the speaker mid-action and type entering.

| Beat | Window | Job | Typical treatment |
|---|---|---|---|
| 01 Immediate attention | 0–0.5 s | motion + type on frame 1 | ghosted hero already blurring in; a giant number; a cold-open argument |
| 02 Keyword emphasis | 0.5–1.5 s | enlarge and colour the key word | gradient hero behind the head; light-streak audience word |
| 03 Value reinforcement | 1.5–3 s | add UI, proof, a stat or a second keyword | IG profile card swinging into 3D; laptop timer; hologram ghosts; logo |
| 04 Curiosity / continuation | 3–5 s | open a loop or transition into the body | "WHY ?", "and that's because…", start the countdown, whip to the next speaker |

**Hook types** (built from the spoken opening line; never rewrite what was said):
- **Audience-first:** "If / **you're** / a / **videographer**" (V10).
- **Desire:** "If you / **want** / to learn / to make / **videos**" (board).
- **Problem:** "Stop making / **THIS** / **mistake.**" + red-outline pill (board).
- **Pattern interrupt:** "**STOP** / SCROLLING" (red + white heavy caps, V10).
- **Results:** "How I got / **250K** / views" + lime bars (board; only with a real result).
- **Number / timeframe:** "**2** years / ago today," + hologram "this guy… this guy" (V6).
- **Negation / identity:** "I did not / **STUMBLE** / into / *real estate*" (V8).
- **Authority + promise + visible challenge:** "top listing agent… **in under 30 seconds**" + the timer
  starts (V9).
- **Values + puzzle:** a huge half-hidden word ("g…al") that the eye completes (V11).
- **Cold-open conflict / skit:** "Claudio, you **cannot** **release** this!" (V5); "Every *cowgirl* needs her
  **captions!**" (V7).

**Patterns:**
- PROMISE (desirable outcome right away);
- CONTRAST (type/scale/colour, before/after, expectation vs. reality);
- PAYOFF (visual proof within seconds).

**Avoid:** slow intros, logo stings, generic subtitles, pauses, and giving away the whole message early.

- Hook captions are **animated headlines**: bigger, more colourful and more layered than body captions.
- **Multi-hook stacking** (modes A/C):
  - 2–4 lockups in the first 6 s, each on its own shot or speaker;
  - joined by 1–2 frame whips;
  - each with a different colour pair.
- After the hook, body captions calm down to micro-captions plus occasional heroes.

---

## 6. UI listicles (spoken lists, steps, tips)

Trigger: the speaker lists items, steps or tips. One element per item appears on that item's word (a build may
start ≤0.3 s early, with the label landing on the word).

- **Build progressively** in the negative space (zig-zag or diagonal around the head/torso, or a column beside
  the subject). Earlier items stay visible while they matter.
- **Clear the whole group together** at the topic change: reverse build or group exit, within ~0.1 s.
- **Motion:** 85→100 % scale + opacity, 200–350 ms, out-cubic/expo; stagger secondary parts 80–120 ms.
- **Active item:** brighter border, more glow, or 104 % scale. Dim earlier items to ≈60 %.

**Styles:**
- **Neon pill** (board + V9):
  - Look: fill #080808 (or #000000), 2–3 px border #FF35BE / #D939CD, outer glow #D600FF, white bold sans label
    (~1.6–2.2 % H), capsule radius.
  - Build: **ring → dot → capsule → label** over ≈0.5 s; exit in reverse.
  - A faint glow spills onto the nearby subject.
- **Glass notification** (V9):
  - Look: iOS banner ≈0.70 W × 0.065 H, pill radius, frosted grey (~70 %, background blur), avatar, bold name +
    body text in the creator's own words.
  - Motion: pops from a small pill to full width in 1–2 frames (Dynamic-Island style), drifts slowly, collapses to
    exit.
  - Use: **one per tip.**
- **Countdown timer as the list spine** (V9): a timer composited onto a laptop or phone screen in the shot
  (tracked), ticking one digit per real second, with a thin depleting ring, reaching 00:00 on the CTA. Only when
  the speaker promises a time ("under 30 seconds").
- **Checklist:** dark rounded rows, check icons on done items, the active row with a blue border/dot and white
  text, pending rows greyed.
- **Numbered step cards:** "01 Capture / 02 Edit / 03 Deliver"; the active card is tinted.
- **Tree / flow:** rounded purple-outlined boxes joined by thin lines, built top-down.
- **Keyword pills around the speaker:** small dark pills flanking the head/chest, starting as dots (V2).
- **Metaphor graphic per claim:**
  - red capsule gauge rising on "overprice";
  - 4 "Client: Hello, any update?" chat bubbles around the head on "you shouldn't have to ask" (V9).
- **Sound:** a subtle pop/click per item, or one soft whoosh per group. Never louder than the voice.

---

## 7. Proof media, pop-ups and numbers

Trigger graphics only when the speaker names a **statistic, brand, place, service, example, result, person or
concept**, and only with real, supplied media. Pop-ups land **0.1–0.35 s after** the trigger word (place cards
may lead it by ≈0.2 s). Multi-item stagger is ≈0.17 s.

**Cards and carousels:**
- **3D carousel:**
  - Portrait 9:16 reel cards on a cylinder: centre card face-on, side cards rotated ≈56–75°, ≈40 px depth,
    ≈95 px spacing at 1080 w, radius ≈14 px, thin glass rim.
  - Steps one card per phrase (~1 s) with a 2-frame motion-blur spin. Exits by dropping/scaling down with blur.
  - Placed on the torso (V11), or **curved above the head** sweeping in with motion blur (V6).
- **Floating translucent cards:** 2–3 reel thumbnails (~70–80 %) around the head at different depths, staggered
  fade-ins (V6).
- **Comment / testimonial cards:** real comment screenshots (white, small radius), **Y-axis flip-in** from
  edge-on, staggered left → bottom → right, flipping out on the next phrase (V11).
- **Map cards** (V8):
  - Google-Maps crops (dark or light mode) flanking the head, left then right, each ≈0.2 s before its place name.
  - The talent gestures to them. They wash in from grey.
- **Flyer / listing carousel:** a row of real marketing flyers scrolling right→left at the waist with motion blur
  (V8); or a curved **listing-photo ribbon behind the head** (V11).
- **Bento grid on black** for team/scale claims: 3/1/3 rows, rounded tiles, 2 % gutters, tiles fly in, blur-out
  after ~1.7 s (V6).
- **PiP case study:** a portrait card (rounded, soft shadow) over a **blurred, enlarged copy of the A-roll room**,
  cutting inside the card every ~0.5 s (V6).
- **Photo wall** behind the masked speaker, entered with a white flash (V3).
- **Screen-recording band** across y 0.33–0.67, scrolling, framed by hero text above and below (V5).

**Numbers** (each deserves its own graphic):
- **Counter:** grey tracked caps label (~1.4 % H) over a big bold number (cyan #5CE1FF or accent), counting
  500–1200 ms (default 1000) with tabular figures.
- **Large metric / giant numeral:** 8–15 % H in an accent colour with a small bold label tucked against it
  ("18 years old", "7 figures"). It may sit behind the head.
- **Percentage ring / progress bar:** neon gradient with glow. It can **grow out of the speaker's hand** with a
  rolling % at the tip, and **drain to 0 %** on a contrasting word (V3).
- **Tracked 3D numeral:** e.g. a gold "17" on a laptop screen (V6).
- **Time callout:** "24 HRS" + amber bar, timer ring or clock.
- **Bar chart:** staggered growing bars ("Monthly reach 24.8K ↑32 %").

**Finish:** rounded corners, realistic soft shadows, motion blur on fast moves, selective glow, consistent depth.

**Restraint:** one graphic idea at a time; never over the face; nothing unrelated to the dialogue; let graphics
settle (≥0.4 s) before they leave.

---

## 8. Depth and compositing extras
- **Text behind subject** (section 3.2): the signature. Use it on most hero lockups that touch the head.
- **Scan-line hologram ghost** (V6) for "this guy / my past self / the people I'm talking about":
  - a half-body cut-out composited on the back wall, ~75–85 % opacity, natural colour;
  - horizontal scan lines with a period of ≈0.47 % H (6 px at 1280); the bottom ~15 % fades to lines only;
  - builds in a **pixel-block mosaic** (~0.33 s) on the pronoun and disintegrates in blocks at the clause end;
  - world-locked with parallax.
- **DOF-matched, world-locked words:** blur a set-dressing word to the background focal plane and track it
  through a pan (V7 "Font?").
- **Environment-matched type:** render a word in the style of the set's signage (marquee bulbs over the real
  sign, neon script) so the scene appears to change (V7).
- **Live technique demo:** when the speaker names a technique, show it. E.g. flatten the grade to LOG-like, then
  regrade it live with a colour-wheel and slider pop-up (V5 "color grading").
- **Background replacement / photo wall**, **3D text tunnel** on a push (V4), **virtual staging** for empty rooms
  (V1/V4).

---

## 9. Edit rhythm, transitions, grade, sound
- **Cuts:** on sentence/phrase boundaries in talking heads.
  - Alternate wide ↔ medium ↔ tight (1.3–1.6×). Punch in on hero words (1.1–1.4×).
  - Use a slow creep-zoom (5–10 % over ~4 s), then a snap reset on each new point (V9).
- **Location changes always get a 1–2 frame transition:** whip/directional blur, radial zoom blur, defocus, or an
  overexposed white flash (V6, V8, V10). Hard cuts stay within a setup.
- **Proof bursts:** long A-roll holds (4–7 s) alternating with 0.2–0.8 s B-roll bursts on each proof claim (V6).
  A single take can be carried entirely by graphics (V11).
- **Section openers:** exposure flash + zoom-out settle (0.5–0.7 s decay), a single white flash frame, or a
  pixel-mosaic build for "secret" reveals (V5). B-roll cuts follow the music grid (2 beats / 1 bar).
- **Endings:**
  - frosted-glass CTA pill (keyword in cyan #17CCF7, letters first, then the plate; V10);
  - incoming DM/notification card ("Im ready to BUY!") on "send me a message" (V8);
  - quoted CTA keyword held 2+ s (V6, V7);
  - subject leaves the frame, the shot desaturates to B&W over ~1 s, and only the CTA stays in colour (V5);
  - gold logo bloom-in on a dark warm card with wide-tracked thin sub-text (V6);
  - aerial outro (V4).
- **Grade:**
  - talking heads: bright, airy, soft contrast, warm natural skin, shallow DOF, creamy bokeh;
  - golden-hour exteriors: teal/orange;
  - mode C sets: moody and saturated;
  - archival B-roll may be letterboxed and flatter to read as "the past".
  - Keep the text palette in deliberate contrast with the grade (cool on warm), or pull it from the set.
- **Sound:**
  - Music ducks ≈12–15 dB under the voice and swells into the gaps.
  - SFX: modes B/D ≤1 per 8–15 s; modes A/C up to one per UI item or hook beat, always quiet (−18 to −24 dB
    under the voice).
  - Mapping: pop/click = UI item; whoosh = whip/group; shimmer = stat build; low impact = thesis line or big
    number; riser = into a reveal.
  - Library: `library/sfx` (CC0, see `index.json`).
  - **Owner's sound choices (high-energy reels):**
    - Real iPhone keyboard tap on every white word: `real/iphone_typing_caitlin_0N.wav`, rotate through
      01–06, about −12 dB.
    - **Risers stay subtle.** Use `real/riser_rizzard_soft.wav`, made with `p1m sfx-source soften`: band
      120 Hz–5 kHz, a cosine ease-out that ends *on* the hit at 1.95 s, and a 1.4 s reverb tail. Mix it around
      −20 dB, starting 1.95 s before the hit. Never let a riser peak into the hit.
    - **Chime:** the owner picks from an audition. Never assume one. Candidates are jofae, ding_greenvw,
      glass_ding (single hit) and bell_short_3_joao, all level-matched to about −30 dB, or no chime. The rejected
      Joao_Janz bell 504816 and the synthesized chimes must not be reused.
  - **Sound-only revisions never re-render.** Use `p1m remux-audio <p> --base <rendered version>`. It remixes
    the audio and stream-copies the picture (≈5 s instead of minutes) and refuses if the picture changed.

---

## 10. Structure templates
- **Videographer/agency funnel (A):** multi-hook stack 0–6 s → problem → proof (cards, numbers, bento, PiP) →
  method/list → CTA ("comment X", glass pill). Hero every 1.5–3 s; a graphic beat every 5–8 s.
- **Agent tips listicle (A/B):** authority hook + promised time → visible countdown → one UI artefact per tip
  (notification, pills, gauge, chat bubbles) + a Didone staircase for each imperative → "save this" CTA at 00:00.
- **Agent intro / brand (B):** negation or values hook → origin beats with heroes behind the head → place/proof
  cards (maps, flyers, carousel, comments) → differentiator (language, service) → DM-card CTA.
- **Agency origin story (A/B):** number/timeframe hook + hologram people → logo reveal at ~5 s → proof bursts
  (bento, carousel, PiP) → big numbers → held CTA → logo end card.
- **Listing / neighbourhood (B/D):** presenter hook → music drop into drone → beat-cut B-roll with environmental
  text → specs graphic → comment-keyword CTA → aerial outro.
- **Skit / ad (C):** cold-open conflict → villain/twist cutaway → turn to camera with the offer; mixed
  expressive type, colour animation, environment-matched fonts, one gag graphic, CTA woven into the joke,
  sign-off lockup.

---

## 11. QA checklist (on rendered frames, not in your head)
1. Frame 1 has motion and type; the hook reads in ≤1.5 s with the sound off.
2. Every phrase has typography; no >2 s of speech without text (except deliberate cinematic holds).
3. One hero idea at a time; 1–2 coloured words per phrase; everything else white (or the mode's neutral).
4. No readable text over the eyes, nose or mouth; behind-subject mattes are clean (no halo/flicker); masked words
   stay readable.
5. Everything sits inside the safe area (top 220 / bottom 380 / left 75 / right 150 px at 1080×1920).
6. No caption is fully readable before its word; UI lands on its own word; groups clear at topic changes; CTA held
   ≥2 s.
7. Animations are 150–350 ms with ease-out; no stray bouncing; every location change has a 1–2 frame transition.
8. Every graphic, number, comment, logo, map and card is real, said, and supplied or confirmed.
9. Colours come from one family (plus white and at most one red word); blend modes are intentional.
10. Audio: voice clear, music ducked, SFX sparse and quiet, nothing clipped.

---

## 12. Parameter cheat-sheet
```
canvas 1080x1920, 30 fps; safe area top 220 / bottom 380 / left 75 / right 150 px
modes: A bold-kinetic | B editorial-contrast | C expressive-mixed | D minimal-cinematic
hero:    cap 5-10 % H (numbers to 15 %), weight 800-900 or Didone; lower/sentence case; tracking -1..-3 %;
         leading 0.8-0.95; zone = headroom / behind head-top / behind at eye level (mode B) / split
support: cap 2.5-4 % H, white, overlaps hero 20-40 %; thin-over-bold slot stack; Didone staircase
micro:   cap 2.2-4 % H, 1 word, white (thin in B/D, bold in A/C), y 0.47-0.58 or the free side; Difference ok
colour:  board palette/gradients or one measured family; one red word max; glow on accent/numbers/UI only
colour-anim: fill pale->sat ~0.5 s | shine sweep 0.2-0.5 s | colour wave | per-beat cycle | dim old lines 35-50 %
enter:   blur-scale 110-120 %->100, opacity 30-60 %->100, blur 12-20 px->0, 150-350 ms out-cubic/expo
         streak birth ~0.3 s | smear 1-2 f | echo 1 f | per-letter 1 f stagger | ticker window
exit:    fade+blur 3-5 f | disperse 0.3-0.5 s | streak slide 1-2 f | explode | glitch 1 f | group 200 ms | on cut
timing:  micro on word (0-0.15 s); hero -0.2..+0.4 s; stats +0.5-0.9 s; anchor hold 3-4 s; CTA hold 2-3 s
UI:      neon pill #080808/#FF35BE/#D600FF ring->dot->capsule->label 0.5 s; glass notification 0.70 W pop 1-2 f;
         stagger 80-170 ms; scale 85->100 % 200-350 ms; clear groups together
proof:   pop-ups +0.1-0.35 s after the word (maps -0.2 s); carousel rot 56-75 deg, step ~1 s; comment flips;
         bento 3/1/3 on black; PiP over blurred room; counters 500-1200 ms; bars/rings 400-800 ms
depth:   behind head/hair/hat; sandwich; hologram scanlines 0.47 % H + mosaic build 0.33 s; DOF-matched words
hook:    0-0.5 attention | 0.5-1.5 keyword | 1.5-3 value | 3-5 curiosity; animated headlines; multi-hook stack
cuts:    phrase boundaries; size change 1.3-1.6x; creep-zoom then snap; 1-2 f whip/flash on every location change
sfx:     A/C <=1 per UI item or hook beat (quiet); B/D <=1 per 8-15 s
```
