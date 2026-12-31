---
name: phase1media-master
description: Router for every Phase1Media video task. Decides which Phase1Media skills to load (premium-reel style authority, p1m1, phase1media-style, phase1media-editor engine ops, p1m-sound, p1m-motion, p1m-reference-analysis, p1m-cloud-job) and in what order, and sets the creative-authority order. Use FIRST for any request to edit, revise, caption, animate, sound-design, render, analyse references for, or deliver a Phase1Media video, including a Lovable "video_edit" job in a routine-fire-payload, and whenever it is unclear which Phase1Media skill applies.
---

# Phase1Media master router

Load this skill first. Its job is to pick the right skills, say which one has the last word, and keep the
golden rules in front of every task. It does not edit anything itself. Read the repo `CLAUDE.md` before any
engine work; its golden rules are binding everywhere.

## 1. Creative authority (highest first)
1. **The owner's direct words** in this conversation or job. A Lovable job's `creative_direction` and
   `revision.requested_changes` count as the owner's words.
2. **The owner's Figma "Editing style training board"** (file `3Mcudxf8bCRZyqPyU9K7ZQ`, node `4:2`), transcribed
   in `premium-reel/references/figma_board.md`.
3. **`premium-reel`** and its **owner-confirmed preferences**:
   - recipe C colorized difference;
   - real iPhone taps on white words;
   - soft risers;
   - the chime chosen by audition only (currently none);
   - a different entrance and exit for every big word;
   - minimal numbered listicles, not pills.
4. **`p1m1` / `phase1media-style`**: older house styles.
   - `p1m1`: only when the owner says "P1M1" or "Premium Editorial Reel".
   - `phase1media-style`: leads for **property footage** (listing tours, neighbourhood promos, virtual
     staging), or when named.
   - **"My style", "like my references" and "make it premium" mean `premium-reel`**, the owner's newest and
     default style.
5. **Execution skills** (`phase1media-editor`, `p1m-sound`, `p1m-motion`, `p1m-reference-analysis`): these say
   *how* to do things and never override the style. Imported or third-party skills are execution-only too.

Reference videos are **inspiration, not templates**. Never copy another creator's exact layout or branding.

## 2. Routing table
| Request looks like | Load (in order) | Notes |
|---|---|---|
| A `routine-fire-payload` or a PC-claimed payload (`jobs/<id>/payload.json`) with `"job": "video_edit"` (Lovable Editor) | **p1m-cloud-job**, then the style row its `editing_style` maps to, then **phase1media-editor**, **p1m-sound**, **p1m-motion** | Follow the job's `progress_reporting` / `video_delivery` exactly |
| The same payload with a `revision` block | **p1m-cloud-job** (revision section), **phase1media-editor** | Change only `requested_changes`. Sound-only → `p1m remux-audio`, no re-render |
| "Premium Reel", "make it premium", "like my Figma/training board", kinetic captions, depth text, UI listicles | **premium-reel**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | The owner's default style for talking-head reels |
| "Gold Page", "the EyeFly style", paper-page cutaways, gold words behind the head + textured page cutaways | **gold-page-cutaway**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | Owner-approved own edit (EyeFly v12); board `References/style_boards/p1m-gold-page` |
| "Gold Page Simple", simple gold captions, gold words behind the head + bold white chest captions, Gold Page on a podcast / multi-speaker clip, "like the GaryVee reels" | **gold-page-simple**, **gold-page-cutaway**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | Owner-approved caption rules (2026-12-07); speaker-cut plate method |
| "Swiss Split", speaker in the bottom third / card with graphics above, typed Swiss titles, the EyeFly v2 look | **swiss-split**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | Combined from two owner reels; board `References/style_boards/p1m-swiss-split` |
| "Bold 1", "full Bold", the whole Bold look, "like the agent reel with the orange words" | **bold-1**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | From the owner's liked reel DgKjt71xR3c (2026-12-10); board `References/style_boards/p1m-bold`. Face lock, captions riding the head, punch-ins, B&W beat, orange stacks. Not premium-reel mode A ("bold kinetic") |
| "Bold 2", "Bold captions (only)", "like the holiday promo" | **bold-2**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | Same board, captions only (first used on the img5842 holiday promo). Payoff colour per video; no black text; no B&W unless asked |
| Plain "Bold" | ask: **Bold 1** (full look) or **Bold 2** (captions only) | In a job where you can't ask, use the job notes; with no hint use Bold 2 (it changes the least) and say so in the summary |
| "White Page", white page cuts with big black words, small white Helvetica captions that enter a different way each time | **white-page**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | From an owner-picked reel (DgvrvehgLng, 2026-12-16). No grade in it. Not Gold Page |
| "Every Word", every spoken word as a caption (small white words + big brand-colour words that recolour the picture, sliding and whipping in and out), "the viral captions reel", caption options with `placement: every_word` | **every-word**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | From an owner-picked reel (DhVen0MRmFy, 2026-12-27). Colours from the client's brand; its own font and sounds |
| "Glass", hologram graphics on the spoken word (gift, house, calendar, cash, comment button), see-through words that go green for good and red for bad, "the hologram reel", caption options with `placement: glass` | **glass**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | From an owner-picked reel (Dd76h-2RpSv, 2026-12-31). Never tilted; its own sounds; holograms are picked from the words and placed in free space |
| "Slate Night", the dark slate-teal grade from the White Page reel | **slate-night**, **phase1media-editor** | Colour only; combines with any style. Never add it to White Page unless asked |
| "Gold Dusk", the dusk reel look, stacked headline lockups with one gold payoff word, warm dusk grade | **gold-dusk**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | From an owner-picked reel + owner overrides; board `References/style_boards/DfSU1lKPC2w`; generator `p1m recipe --style gold_dusk` |
| "KB Fast", fast montage / hype edit cut to the beat, training / sport / event b-roll, "like the kickboxing reel" | **kb-fast**, **phase1media-editor**, **p1m-motion**, **p1m-sound** | From an owner-picked reel; no reference grade; board `References/style_boards/DfsCvTYIsVV`; generator `p1m/recipes/styles/kb_fast.py` |
| Editor app selections (style / caption style / effects / intensity) or "build it with the recipe" | **phase1media-editor** (`p1m recipe`, `p1m catalog`), then the style skill the selection names | Recipes live in `p1m/recipes/`; the beat sheet (hero words, pages, lockups) is still your judgement |
| "Edit like the <name> board" (any style board) | that board's `style_guide.md` (+ its skill if listed in `References/style_boards/INDEX.md`), **phase1media-editor**, **p1m-motion**, **p1m-sound** | Board rules + owner overrides in INDEX.md |
| "P1M1", "my editorial/luxury look", "Premium Editorial Reel" | **p1m1**, **phase1media-editor** | The older editorial style (serif heroes, lavender) |
| "Phase1Media style/look", property footage: listing or neighbourhood promo, virtual staging, property stats | **phase1media-style**, **phase1media-editor**, **p1m-motion** | Real-estate house style. Property facts come from the dialogue or the owner; ask, never invent |
| Ingest / transcribe / cut / trim / pacing / captions text / reframe / render / QA / "what changed" | **phase1media-editor** | Engine operations only |
| Sound effects, risers, chimes, taps, music, loudness, "the sound is…" | **p1m-sound** (+ **phase1media-editor** to apply) | Licence gate. The owner auditions SFX choices |
| Motion graphics, text animation, blend modes, glow/light leak, counters, charts, behind-the-subject text, 3D | **premium-reel** (look), **p1m-motion**, **phase1media-editor** (apply), + **p1m-sound** if the element has sound cues | Registry first; no invented data |
| "Analyse this reference / what techniques does this reel use / match this video" | **p1m-reference-analysis** (+ **premium-reel** to file findings) | Measure, don't guess |
| A reel link + "make a style board / copy this style / analyse this reel I like", or `/reel-style-board <url>` | **reel-style-board** (+ **p1m-reference-analysis** for the measuring rules) | Downloads the reel, every frame, board with the Figma sections, style guide |
| "Edit this like the <name> board" (a saved style board) | that board's `style_guide.md` (see **reel-style-board**), **phase1media-editor**, **p1m-motion**, **p1m-sound** | The board sits between the owner's words and premium-reel in authority |
| Run or check the cloud setup, acceptance test, move a project PC ↔ cloud | **phase1media-editor** (cloud section) | `scripts/cloud_acceptance.sh`, `p1m bundle` |

**How to combine rows:**
- Several rows can apply: load the **union** of their skills.
- A row's order is the **load order**: the job contract or method first, then the style, then the engine.
- When two loaded skills disagree, **§1 authority decides**, not load order.
- **Any change that has to be applied to a timeline also loads `phase1media-editor`**, even if the row
  doesn't list it.
- If nothing matches, use **phase1media-editor** and ask the owner one clarifying question.

**Payload specifics:**
- `references` non-empty → add **p1m-reference-analysis** (quick mode) for the references stage.
- Revisions: the payload repeats the original `editing_style`, `settings` and `creative_direction`, so keep
  the original style. Load the rows matching what `requested_changes` touches:
  - captions/cuts → editor;
  - sounds → p1m-sound;
  - graphics/text animation → p1m-motion.
- A revision is **sound-only** only if every requested change is sound. Then use `p1m remux-audio`.
  Otherwise re-render.

**Where to deliver:**
- A routine-fire-payload job → its `video_delivery` upload (never anywhere else).
- An owner chat (PC or cloud session without a payload) → `projects/<p>/exports/`, then send the file. In a
  cloud chat, push results to a `claude/…` branch and say so.

**Sound changes:**
- A level, timing or tone tweak to an *approved* sound ("make the riser softer") → just change it, tell the
  owner the new value, and offer an A/B.
- Replacing or choosing a sound the owner rejected or asked alternatives for → audition first (p1m-sound §5).

## 3. Lovable `editing_style` → style mode
The Editor app sends one of these display names. Map it to Premium Reel intensity modes (premium-reel §1).
The job's `creative_direction` can always override.

| `editing_style` | Style | Mode / notes |
|---|---|---|
| Talking Head | premium-reel | A (bold kinetic). Use B (editorial) if the direction says luxury, calm or authority |
| Fast-Paced Social | premium-reel | A; hook stack in the first 5 s |
| High-Energy Brand | premium-reel | A/C; glitch hits only if listed in `settings.transitions` |
| Cinematic Promo | property footage → **phase1media-style** leads, with premium-reel D for type; talking head → premium-reel D | Slow builds, long holds, light grade |
| Minimal Clean | premium-reel | D; almost no SFX |
| Event Recap | premium-reel | A. Speed ramps (`set_clip_speed` ramp), transitions and beat-snapped cuts (`snap_to_beats`, needs a licensed music track) |
| anything else / a saved custom style | premium-reel A + `creative_direction` | Note the assumption in the first progress report |

`settings` (chips from the app):
- **Aspect:** → `set_output`.
- **Pacing:** → `tighten_pacing` strength.
- **Text & captions:** → caption tiers.
- **Transitions:**
  - hard and match cuts exist;
  - whip pan, smooth zoom, light leak and glitch are clip transitions (`set_transition`, p1m-motion §7);
  - light rays (`set_light_rays`) are the owner-approved light for hero words.
- **Color grade:** natural, or a LUT if the library has one. Never invent a grade the engine can't render.
- **Music:**
  - "AI music match" and "Use my track" need a **supplied, licensed track**. None arrives in the payload today,
    so report it and continue without music.
  - "Ambient + SFX" → p1m-sound.
  - "No music" → none.

## 4. Always-on rules (all skills)
- **Golden rules** (`CLAUDE.md`):
  - never modify originals;
  - the timeline is the edit;
  - change only what was asked;
  - every camera move needs a reason;
  - sparse, licensed sound;
  - don't claim anything works until it's tested;
  - no paid services without approval.
- **Which owner preferences apply where:**
  - The sound decisions (iPhone taps on white captions, soft riser, no chime unless auditioned) apply to every
    style that uses those sounds.
  - Recipe C, the varied word moves and the minimal listicles are **Premium Reel looks**. Don't push them into
    p1m1 or phase1media-style unless asked.
- **Never invent** numbers, testimonials, logos, footage, or the owner's preferences. Graphics show only what
  is said, or media the owner supplied.
- **Look before delivering:** render a draft, inspect frames (face never covered by front text, depth correct,
  safe area), fix what the render report warns about, or explain it.
- **SFX/music choices are the owner's.** When a sound was rejected, offer an audition of options instead of
  assuming (`p1m remux-audio` makes 5 variants in seconds).
- **Secrets:** never print, log, commit or echo callback tokens, signed URLs, or API keys.
- **Cloud (CPU only):**
  - SAM 2 masks cost about 3 s per frame. Keep behind-the-subject ranges purposeful (hook, thesis, payoff),
    or reuse cached masks.
  - Tell the owner when a request would be slow.
- **Status honesty:** features marked pending or partial in `DEVELOPMENT.md` are not available. Say so and offer
  the closest tested alternative.

## 5. Skill map
| Skill | Kind | What's in it |
|---|---|---|
| `premium-reel` | style (authority) | caption tiers, palette, blends incl. recipe C, placement, animation, hooks, listicles, QA; `references/` = Figma board, 11 reels, engine mapping |
| `p1m1` | style | Premium Editorial Reel (older), `styles/premium_editorial_reel.json` |
| `phase1media-style` | style | real-estate house style from 4 reels |
| `gold-page-cutaway` | style | owner-approved EyeFly edit: gold behind-head heroes + paper-page cutaways; reference build + board |
| `gold-page-simple` | style | Gold Page variant: gold words only behind the head, bold white chest captions, no support line; speaker-cut plates, mask QA |
| `swiss-split` | style | speaker card in the bottom third + Swiss typed-title stage, interface sounds; reference build + board |
| `bold-1` | style | Bold 1, the full reel look: face-locked camera, captions riding the head, one white word at a time + orange/white hero stacks, punch-ins, one B&W beat, low hits; plan template + board |
| `bold-2` | style | Bold 2, captions only: one white word on the torso + hero stacks around the head, colour per video, no black text, no B&W; reference build (holiday promo) |
| `white-page` | style | off-white page cuts with heavy black type, cycling white captions, italic emphasis words, hard punch-ins; builder + measurements |
| `every-word` | caption style | every spoken word on screen, white + brand-colour words in layers around the head, own font, motion and sounds; automatic layout + 1:1 rebuild |
| `slate-night` | colour grade | dark slate-teal look LUT fitted to the clip's skin tones; nothing else |
| `gold-dusk` | style | stacked dusk lockups, gold payoff word behind the head, warm dusk grade; generator + reference build + board |
| `kb-fast` | style | beat-cut action montage (speed-ramp hangs, punch-ins, whips, music-led, no grade); clip scorer + generator + board |
| `phase1media-editor` | engine ops | p1m CLI workflow, revision ops, batch plans, render/QA, bundles, remux, cloud |
| `p1m-sound` | execution | SFX library and licence gate, owner sound choices, mixing gains, sound-only revisions |
| `p1m-motion` | execution | effect registry, primitives, motion presets, depth layers, recipe C effect, moves, light |
| `p1m-reference-analysis` | execution | `p1m analyze-ref` (automatic measurement: text events, colours, placement, motion, timing, SFX) + what to verify by eye |
| `reel-style-board` | workflow | `p1m ref-board fetch/render`: liked reel → every frame measured → style board (Figma sections) + 1:1 style guide |
| `p1m-cloud-job` | execution | the Lovable `video_edit` job contract: stages, delivery, revisions, failure rules |
