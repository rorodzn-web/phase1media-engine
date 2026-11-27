# Figma board: "Editing style training board" (Premium Reel, 9:16, v11/26/26)

Source: Figma file `3Mcudxf8bCRZyqPyU9K7ZQ`, frame node `4:2` ("Editing style training board"). It's the
owner's own written brief. **Where this board and the video measurements disagree, the board wins:
it's the owner's stated intent.** The text below is transcribed and lightly condensed from the board.
Example screenshots on the board come from the reference videos (see `video_findings.md`).

Board framing: "Your editing style, made explicit. A reusable visual brief for Claude." Built in
3 passes: collect screenshots + timestamps → explain what happens and why → summarise rules + exceptions.
"Look for the repeated pattern, not just the most striking example."

---

## 01 · Captions: "How to do the captions"
Source: instagram.com/p/DaLdv8hx87v (whole video). Breakdown frame = "If you're a videographer" hook.

**Typography & emphasis**
- Fonts: League Spartan Black, Archivo Black, or a similar heavy geometric sans. Weight 800–900.
- Case: sentence case or lowercase (not all caps by default).
- Oversized type for keywords, smaller white text for supporting words.
- Emphasise 1–2 important words per phrase with bright colours, gradients or bigger scale.
- Tight kerning and compact line spacing.

**Placement & readability**
- Dynamic placement based on where the subject is and where the negative space is. Captions go above,
  beside or across the subject's torso.
- Don't cover the eyes or mouth. Selectively mask text behind the subject for depth.
- 8–10 % horizontal safe margins; avoid social-media UI overlays. Break lines by spoken phrase.

**Timing & behaviour**
- 1–5 words per caption group. Reveal words one at a time in sync with speech.
- Smooth 150–250 ms scale, position or opacity animations with eased motion. Supporting words build
  into a complete phrase.
- Clear or transition the caption when the next phrase begins. Save bigger animations for important
  keywords; avoid excessive bouncing.

**Annotated example**
- WHAT: bold, oversized kinetic typography with bright gradient colours, varying text sizes, layered
  captions and selective subject masking.
- WHY: strong visual hierarchy, emphasises important spoken words, grabs attention, creates depth
  between subject and type.
- HOW: smooth scale and position animations, subtle glow, gradient fills, subject masking and
  **selective Difference blend-mode effects**. Sync individual words with the speaker's delivery.

Reference thumbnails: "This is your MOMENT" (orange, word cropped off both frame edges, tiny white
setup line above); "CREATE / Something" (orange hero above the head, white "Something" across the
chest, both partly behind the subject); "Make it GLOW" (white setup + cyan/blue gradient hero with
glow); "CONT|RAST" (word split across a black/white panel, each half inverted = Difference blend);
"Don't just MAKE a VIDEO." (white setup / orange hero / tiny white connector / cyan hero);
"Start → Start with → Start with a purpose." (word-by-word build; earlier words dim grey, the
new line white, final keyword orange).

**Core rule:** captions are a dynamic design element, not subtitles. Speech-synced kinetic typography,
selective keyword emphasis, contrasting colours, dynamic placement and subject masking reinforce the
message without distracting from it.

---

## 02 · On-screen UI listicles
Source: instagram.com/_k.elsie/reel/DewTzCzxR9q (00:21–00:24). Breakdown frame: neon pills
"Marketing Plan" (left of the subject) and "Strategy" (right) around a seated speaker, plus a small
"00:10" ring timer on her laptop and a thin running micro-caption ("convert") at the chest.

**Build sequence**
- Introduce each UI element when the speaker mentions that point. Keep earlier elements visible while
  they still add to the message.
- Build the composition progressively in the negative space around the subject.
- Clear all elements together when the speaker moves to a new topic.

**Motion & timing**
- Smooth scale-up, slide-in and opacity animations of 200–350 ms, triggered from word-level timestamps.
- Animate from 85 % to 100 % scale with Ease-Out Cubic or Expo. Stagger secondary elements by 80–120 ms.
- No exaggerated bouncing or abrupt moves.

**Hierarchy & sound**
- Highlight the active element with a brighter border, more glow or a slight scale-up. De-emphasise
  earlier elements when needed.
- Keep padding and spacing consistent. Pair entrances with subtle digital pops, clicks or soft whooshes
  that sit under the dialogue.

**Annotated example**
- WHAT: floating UI elements, rounded pill containers, neon borders, subtle glow, animated labels,
  graphics placed around the subject.
- WHY: organises the spoken information visually, reinforces key points, helps retention, holds attention.
- HOW: elements appear one at a time in sync with speech, with smooth scale/position animation, subtle
  glow, staggered timing and matched sound effects, arranged in the free space around the subject. They
  can be any colour that suits the scene.

**Neon pill spec:** dark fill #080808, neon border #FF35BE (pink), soft outer glow #D600FF (violet),
white bold sans text #FFFFFF, fully rounded (capsule) corners.

**Animation spec table**
| Animation | Behaviour | Duration |
|---|---|---|
| Scale In | scale 85 → 100 %, opacity 0 → 100 % | 250 ms |
| Slide In | horizontal offset 30–60 px → 0 | 300 ms |
| Rise In | vertical offset 30–50 px → 0 | 300 ms |
| Blur Reveal | blur 12 px → 0, opacity 0 → 100 % | 250 ms |
| Active Highlight | scale 100 → 104 %, more glow | 200 ms |
| Counter | animate start → final value | 500–1200 ms |
| Progress Fill | bar or ring fills to target | 400–800 ms |
| Group Exit | fade and subtle scale-down | 200 ms |

Listicle layouts on the board: zig-zag neon pills (Marketing Plan / Strategy / Execution); a checklist
(Plan ✓, Create ✓, **Publish** active with a blue dot and brighter border, Optimize greyed); a "Monthly
reach 24.8K ↑32 % growth" card with a green bar chart; a purple org-chart tree (Content → Distribution →
Organic | Paid); numbered step cards (01 Capture, **02 Edit** active in green, 03 Deliver); keyword pills
round a standing presenter (Character / HOW / Integrity).

**Core rule:** turn important spoken information into animated UI components that build progressively
in sync with the dialogue, with intentional placement, clear hierarchy, smooth motion and subtle sound.

---

## 03 · UI pop-ups, numbers & counters
Source: instagram.com/_k.elsie/reel/DWliGfXEV2M and other videos (timestamps vary). Breakdown frame: a
3D carousel of portrait video cards ("Town Brookford") fanned at chest height, with the thin caption
"content." above it.

**Trigger & purpose**
- Trigger graphics when the speaker names a statistic, brand, service, example, result or concept.
- Pick media that directly supports what's being said. Use visual proof and contextual graphics, never
  decorative elements without a purpose.

**Build & movement**
- Smooth scale, position, opacity and 3D-rotation animations. Build multiple elements with staggered
  entrances.
- Use perspective and depth for floating or rotating compositions. Animate numbers up to their final
  value. Let graphics settle before they transition out smoothly.

**Finish & restraint**
- Rounded corners, realistic soft shadows, subtle motion blur, selective glow. Keep styling and depth
  consistent across graphics.
- Pair major entrances with soft whooshes, digital pops or impacts.
- Avoid unnecessary graphics, excessive effects, covering the speaker, or info unrelated to the dialogue.

**Annotated example**
- WHAT: floating image/video cards, 3D carousels, social-media previews, testimonial pop-ups, animated
  numbers, contextual motion graphics.
- WHY: visual proof, reinforces the spoken point, showcases examples, simplifies complex ideas, keeps
  engagement through visual storytelling.
- HOW: graphic entrances synced to the relevant spoken keywords; 3D perspective, smooth scaling,
  rotation, depth, rounded corners, subtle shadows, motion blur and complementary SFX.

Reference board frames: video card swinging out of the chest in perspective; white testimonial /
comment cards popping in beside the head; a row of house-photo cards behind the subject's shoulders;
a wall of social thumbnails behind the subject; the neon-pink 403 % progress bar with cards; a walking
b-roll shot with "the biggest brands" in mixed white/blue type.

**3D carousel spec** (board widget): card rotation ≈ 56°, horizontal spacing ≈ 95 px, depth separation
≈ 40 px; featured centre card face-on and larger, side cards angled and receding, rounded corners,
soft drop shadow.

**Numbers & counters** ("recognise when a number deserves its own animated graphic rather than a
caption"):
- Revenue counter: count upward with currency formatting ("REVENUE GENERATED $24,500 ↑32 % growth",
  green).
- Large achievement metric: oversized type with a soft impact ("250K+ / VIEWS GENERATED", cyan label).
- Percentage indicator: sync the ring fill with the number (violet ring, "75 % COMPLETED").
- Time-based callout: progress bar, timer or clock ("TURNAROUND TIME 24 HRS", amber bar).
- Counter widget: small grey tracked caps label ("TOTAL VIEWS") over a big bold cyan (#5CE1FF-ish)
  number, 1000 ms count-up by default.
- **"Illustrative metrics only. Claude should never invent numerical claims for actual videos."**

**Core rule:** use contextually relevant animated media, UI pop-ups and numerical callouts to reinforce
the speaker, creating depth through smooth motion, perspective, layering and intentional composition
without interrupting the narrative.

---

## 04 · Hook viewers with captions & UI
The hook sequence, in four beats:
1. **Set up the idea**: "If you're a videographer" (audience call-out).
2. **Highlight the key word**: "If you're on Instagram" (big gradient keyword at the chest).
3. **Show the visual proof**: "if you want to learn to make videos" (desire statement + proof).
4. **Open the next question**: "how do y'all do these?" (expressive mixed type, curiosity).

**What makes the hook work**
- Spoken line: immediately identify the target audience, introduce a problem, present a desirable
  outcome, or ask a compelling question.
- Visual emphasis: oversized keywords, bright gradient colours, dynamic text arrangements, subject
  masking and contextual UI elements reinforce the most important part of the hook.
- Curiosity: give a clear reason to keep watching (a question, a promised result, or teased visual
  proof) without revealing the whole answer.

**Translate into a rule**
- DO: build a visually engaging composition immediately. Sync oversized keywords, contrasting colours,
  smooth kinetic type and relevant UI to the opening sentence. Build the hook progressively toward a
  clear reason to keep watching.
- AVOID: slow intros, logo animations, generic subtitles, unnecessary pauses, excessive effects,
  revealing the whole message too early.
- EXCEPTION: for luxury, emotional, educational or cinematic content, favour intentional pacing and
  refined typography over aggressive motion. Match hook intensity to speaker, audience and goal.

**Hook timeline (first 5 s)**
| Beat | Window | Job |
|---|---|---|
| 01 Immediate attention | 0–0.5 s | Engaging frame, dialogue or caption entrance. No intro. |
| 02 Keyword emphasis | 0.5–1.5 s | Enlarge and colour the most important word or phrase. |
| 03 Value reinforcement | 1.5–3 s | Add relevant UI, media, statistics or extra typography. |
| 04 Curiosity & continuation | 3–5 s | Leave an open question or transition naturally into the content. |

**Hook typography & composition**: hook captions should feel like animated headlines, unlike the
regular captions in the body of the video.
- Audience-first hook: "If / **you're** / a / **videographer**". Emphasise who should watch.
- Desire-based hook: "If you / **want** / to learn / to make / **videos**". Emphasise what the viewer wants.
- Problem-based hook: "Stop making / **THIS** / **mistake.**" + red-outline pill "Low engagement".
  Highlight a mistake, frustration or pain point.
- Results-based hook: "How I got / **250K** / views" + lime bar chart. Credibility via a genuine,
  measurable result.

**Hook anatomy** (the "If you're a videographer" stack):
| Line | Role | Treatment |
|---|---|---|
| "If" | Supporting word | small, neutral white |
| "you're" | Hero word | oversized, colour (Sunset gradient orange→amber) |
| "a" | Connecting word | secondary scale, white, offset right |
| "videographer" | Audience keyword | accent colour (electric blue/cyan) |

**Phase1Media example** (spoken hook "If you're a real estate agent and your listings look like
everyone else's, you're missing a huge opportunity."):
- 0–1.5 s: identify the audience ("If you're a / **real estate agent**", white + orange).
- 1.5–3.5 s: show the problem (three identical house cards + "look like / **everyone else's**", red-orange).
- 3.5–5 s: give the desired outcome ("you're missing / **huge** / **opportunity**", electric blue + a
  premium property image card).
- Combines kinetic type for the audience, floating media cards for the problem, contrasting colours for
  problem vs. opportunity, and quality property footage for the payoff. Timings are illustrative; sync
  them to the actual recording.

**Core rule:** treat the opening seconds as a designed visual experience. Speech-synced kinetic type,
oversized keywords, strategic colour emphasis, subject masking and contextual graphics establish
relevance, communicate value and create curiosity.

---

## 05 · Caption extras: text placement & stronger hooks
**Placement decisions** (A-roll example: "LET ME" in a purple Didone serif above the head, "be the
first / to say," small white at the chest; B-roll example: thin white "who knows" beside a walking
subject):
- Subject / focal point: identify the speaker, facial features, gestures and important visual details
  that must stay visible. Use selective masking for depth without blocking the focal point.
- Text zone: put text in the negative space above, beside, behind or across the torso. Dynamic
  compositions, not fixed caption positions.
- Adaptation: on A-roll, prioritise the face and expressions. On B-roll, place text around important
  environmental details, architecture, products and camera movement. Adapt scale, contrast and position
  to each shot.
- Safe area: keep screen margins and avoid platform UI. Keep important words readable throughout the
  animation.

**Dynamic text placement system** (analyse every shot and pick the zone with the best readability,
balance and impact):
| Placement | When to use it |
|---|---|
| Upper headline | Negative space exists above the speaker |
| Torso placement | Supporting captions during dialogue |
| Left aligned | Subject occupies the right side |
| Right aligned | Subject occupies the left side |
| Behind subject | Large headlines that benefit from depth |
| Split composition | Several words at different emphasis levels (e.g. "Learn to / CREATE" above, "VIDEOS" at the chest) |
| Environmental placement | B-roll with usable walls, floors, skies or open spaces |
| Motion-tracked placement | Moving subjects or moving cameras |

**9:16 caption placement guide** (1080 × 1920): preferred text area is inside these margins:
top 220 px, bottom 380 px, left 75 px, right 150 px (the right side is bigger because of the like /
comment / share icons; the bottom is reserved for the caption and UI). Example: "Your next / LISTING"
headline above the head, "deserves better." across the torso.

**Typography combinations** (Claude should have several systems available, not only heavy sans):
| # | System | Fonts | Use for |
|---|---|---|---|
| 01 | Bold kinetic | League Spartan Black + League Spartan Bold | energetic hooks, education, promo |
| 02 | Editorial contrast | Bodoni Moda / Playfair Display + Montserrat | luxury property, lifestyle, personal brand ("LET ME / be the first / to say,") |
| 03 | Expressive mixed | Archivo Black + bold italic or script accent | personality-driven content, playful curiosity hooks ("how / do / *you* / do this?") |
| 04 | Minimal cinematic | Inter / Helvetica-style sans with lighter weights | premium property tours, refined commercial video ("DESIGNED TO / Stand Out.") |

**Hook pattern library**
- PROMISE: immediately communicate a desirable outcome, solution, improvement or valuable information.
- CONTRAST: create visual or conceptual contrast through type, scale, colour, before/after footage, or
  expectation vs. reality.
- PAYOFF: follow the hook with relevant visual proof, examples, demonstrations or actionable info.
  Deliver on the expectation set in the opening seconds.
- REUSABLE RULE: find the strongest idea in the opening dialogue and turn it into an intentional visual
  composition (kinetic type, selective keyword emphasis, contextual graphics, subject-aware placement).

**Core rule:** analyse the composition of every shot before placing type. Adapt position, scale, font
combination, colour and animation to the environment while preserving the focal point and reinforcing
the spoken message.

---

## 06 · Complete inspiration board (reference library)
Rows: 01 captions/emphasis (thin running micro-captions at chest height in V2: "There are", "stand
by", "non-negotiables", "invested", "heavily in", "the work", "day", "reflect on"); 02 UI/lists/counters
(V3 403 % neon bar + floating cards; 3D card carousel swinging out of the chest); 03 hooks/combinations
("If you're a videographer" light-streak reveal; "If you're on Instagram" build).

**Library notes**
- PATTERNS: speech-synchronised animation, oversized keyword emphasis, dynamic type, contrasting colours,
  subject-aware placement, selective masking, progressive UI builds, 3D media compositions, smooth
  easing, contextual sound design. Every visual element serves a purpose in the narrative.
- EXCEPTIONS: font combinations, colour palettes, animation intensity, graphic density and placement
  vary with the footage, audience, brand, pacing and emotional tone. **Luxury and cinematic videos
  favour restraint. High-energy educational and promotional videos may use more expressive motion and
  type.**

---

## Palette & gradients (board swatches)
| Name | Hex |
|---|---|
| White | #FFFFFF |
| Orange | #FF7835 |
| Amber | #FFA500 |
| Electric blue | #00A8FF |
| Cyan | #00E5FF |
| Lime | #C5FF36 |
| Purple | #A855F7 |
| Black | #000000 |

| Gradient | Stops |
|---|---|
| Sunset | #FF7835 → #FFA500 |
| Electric | #00A8FF → #00E5FF |
| Neon | #00E5FF → #C5FF36 |
| Violet | #6366F1 → #D946EF |
| Fire | #FF3838 → #FFAD00 |
| Ice | #FFFFFF → #70D6FF |
