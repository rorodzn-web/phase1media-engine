---
name: p1m1
description: P1M1 - the owner's "Premium Editorial Reel" style (from their reference videos) for Phase1Media talking-head / agent reels - editorial mixed-font typography, hero keyword behind the presenter, light running captions, spoken-number graphics, floating cards, restrained sound, -14 LUFS. Use when the user says "P1M1" (any case) or "Premium Editorial Reel", or asks for that older editorial look by name. For "my style", "make it premium" or "like my references", use premium-reel (the owner's current default; see phase1media-master).
---

# P1M1 - Premium Editorial Reel

A repeatable recipe for the owner's reference style, built on the `p1m` engine. Read `CLAUDE.md` first; its golden
rules are binding. The **measured facts** behind every rule are in `styles/premium_editorial_reel.json` (it keeps
"observed" separate from "inferred" - do not present inferred items as measured). General editing steps (ingest,
revision ops, QA) are in the `phase1media-editor` skill; this skill adds the creative layer.

## The look in one paragraph
Three tiers of type. (1) **One hero word per page**, very large: condensed/high-contrast serif or heavy grotesque caps,
often a vertical gradient, ideally **behind the presenter's head** (hair occludes it). (2) **Connective words** composed
around it as a lockup: light upright sans or bold italic sans, small. (3) **Running captions**: 1-2 words, light
white sans, chest height. Words enter **on** the spoken word (<= 2 frames); the page leaves as a ~0.3 s blur-dissolve.
Accent colour = one per idea (lavender/purple default; teal, rose, gold or neon for contrast); everything else white.
Numbers that are *spoken* become graphics (counter pill, neon arc, percentage). Grade natural, slightly warm, airy.
Sound is sparse; loudness -14 LUFS.

## Inputs to confirm before starting (ask if missing - never invent)
- Footage (talking head; property B-roll optional). HLG/PQ phone footage is handled by `hdr_to_sdr` automatically.
- Owner media for cards (photos/clips of their listings) - **cards use owner-supplied media only**.
- Music + its licence text (optional). SFX come from `library/sfx` (licences in its index).
- Any figure that should become a graphic must be **said in the footage** (or the user supplies and confirms it).

## Recipe
1. **Prepare**: `p1m init <p>` → `p1m ingest <p> <files>` → `p1m transcribe <p>` → `p1m analyze <p>` (tracks the
   face/subject by default). LOOK at `projects/<p>/frames/<src>/contact_sheet.jpg`: where is the head, how much
   headroom, is there space above the head for a hero word?
2. **Base cut + captions**: `p1m plan <p> --preset luxury_agent_reel [--music f --music-license "..."]`.
   This gives the cut, light italic reveal captions (blur-in) and calm hook/emphasis push-ins.
3. **Beat sheet** (your judgement - write it out for the user before applying): read the transcript
   (`p1m timeline show <p>`) and split it into pages of one idea each (~1.5-4 s). For every page decide:
   - the **hero word** = the word the viewer should remember (payoff noun/adjective, place, number) - from the dialogue;
   - the **treatment** from the table below; at most one hero treatment on screen at a time;
   - whether the running caption must yield (`hide_captions` for that range) because the graphic shows the same words.
   Not every page needs a graphic: hook, 1-3 key beats and the payoff are usually enough for a 15-30 s reel.
   **No caption page shorter than ~0.6 s** (the blur-in reveal makes it unreadable): merge a short leftover into the
   neighbouring page (`merge_captions`) instead of splitting it off.
4. **Data graphics**: `p1m graphics suggest <p>` - apply only suggestions with evidence (`--apply` adds the auto-safe
   ones). Demo/sample numbers must be labelled on screen.
5. **Apply** each page with `p1m timeline apply <p> add_effect '{"effect":"<id>","params":{...}}' -m "<beat>"`
   (times are timeline seconds - find them with `p1m timeline find <p> "<phrase>"`), then
   `p1m timeline apply <p> hide_captions '{"start":a,"end":b}'` where a graphic replaces the caption (hidden items
   stay in the SRT/VTT sidecars). **On Windows PowerShell** write the args to a JSON file and pass `@path\args.json`
   - PowerShell 5.1 breaks quoted JSON that contains spaces.
   **A plan made elsewhere** (the P1M1 cloud skill writes `<video>-p1m1-plan.json` with phrase anchors): run
   `p1m timeline batch <p> <plan.json> --dry-run` (every phrase must be found), then without `--dry-run` - one new
   version, all-or-nothing. Then continue with the draft below; the plan was written without seeing frames.
   Time-based paging from a plan or by hand: `set_caption_page {"start":a,"end":b}`.
6. **Render a draft**: `p1m render <p>` (auto-switches to the Remotion compositor when graphics exist). Read the render
   report warnings: mask fallbacks (element moved to foreground), face overlaps, safe-zone issues. Fix them.
7. **Inspect frames** (mandatory): a frame grid every ~0.25 s across each hero page + full-res crops of the hero word
   edges. Check the QA list below. Iterate with `update_graphic` / `shift_graphic` / `remove_graphic` - smallest change.
8. **Final**: `p1m render <p> --final` (QA must PASS) + `p1m captions <p>` for SRT/VTT. Tell the user what each graphic
   is based on (the spoken words) and anything that fell back or was skipped.

## Treatment table (effect ids from `effects/registry.json`; params are tested defaults)
| Page type | Treatment | Params that match the references |
|---|---|---|
| Hook / headline word (0-3 s) | `text_behind_subject` | `text` in caps, `style:"hero_sans"` (or `"hero_serif"`), `gradient:"lavender"`, `size:0.24-0.30`, `y:0.24-0.27`; `front:[{"text":"<connective words>","style":"light","size":0.05}]` (sits above the head) |
| Emotional / value payoff | `editorial_stack` | `y:0.62-0.70`, lines: `{"style":"light","size":0.075}` → `{"style":"hero_serif","size":0.15}` → spans `[{"style":"bold_italic","size":0.06},{"style":"hero_italic","size":0.19,"gradient":"lavender"}]` |
| Single luxe keyword in front | `gradient_text` | `style:"hero_italic"` or `"display_serif"`, `gradient:"teal"/"rose"/"gold"`, `texture:"shine"` or `"foil"`, `size:0.16-0.2`, `y:0.6-0.75` |
| Bold statement / contrast word | `keyword_reveal` (+ `underline`) | `style:"hero_sans"`, `gradient:"lavender"`, `y:0.3-0.6`; underline `x0:0.2,x1:0.8` just below |
| Spoken count (followers, homes sold) | `counter_pill` (+ `neon_arc` behind head) | pill `x:0.3,y:0.45-0.52`, `label`; arc `layer:"behind_subject"`, `radius:0.3`, `progress:0.85-0.9`, `track:{"target":"face","offset":[0,0.02],"smoothing":0.6}` |
| Spoken percentage / growth | `percentage` (behind head) or `stat_bar` | `gradient:"neon"`; only the stated value |
| Spoken price / beds-baths-sqft | `price_display` / `property_stats` | from `graphics suggest` evidence only |
| Quick list ("buy, sell, invest") | `kinetic_words` | `style:"bold_italic"`, `size:0.085`, `y:0.55-0.65` |
| Negation ("is NOT") | `strike_through` over a `keyword_reveal` | render-verify: built, not yet frame-verified |
| Feature in the shot (pool, view) | `feature_callout` with a point track | `p1m track-point <p> <src> <id> --t --x --y`, then `target:"point:<id>"` |
| Owner listings / social proof | `floating_card` / `card_stack` / `parallax_cards` (+ `depth_blur`) | owner media only; `parallax_cards` is a `background` layer (presenter stays in front via the mask) |
| Accent on a reveal | `light_sweep`, `glow_orb` (behind head) | one per video section, not per page |

Fonts/colours come from `p1m/graphics/tokens.py` (style names: `hero_serif`, `hero_italic`, `display_serif`,
`editorial_italic`, `hero_sans`, `light`, `regular`, `bold_italic`, `numeric`, `grotesk`; gradients: `lavender`,
`purple`, `teal`, `rose`, `gold`, `olive_gold`, `neon`, `white_silk`). Custom fonts: `p1m fonts import <files>`
(the owner confirms the licence covers social/video use).

## Placement and timing rules
- Safe area for 9:16 Reels: x 0.06-0.87, y 0.115-0.78. Nothing important in the bottom ~20 %.
- Faces: never foreground text on the face. Hero behind/above the head; connective above; captions below the face.
- Enter on the word: start a graphic 0-0.4 s **before** its word for heroes, on the word for running/connective text.
- Hold a hero ~1.5-3 s (across ~6 following words); exits are the registry defaults (blur dissolve) - don't hard-pop.
- One hero idea at a time; vary entrances between pages (the registry defaults already differ).
- Camera: preset push-ins only on important words (`reason` required). Beat-cut only B-roll with a confident beat.

## Sound (restraint)
At most one cue per graphic page, on meaningful events only: hero reveal `impact` or `whoosh` (-12 to -16 dB),
counter `pop` + soft `digital` (-12 / -18 dB), sweep `shimmer` (-16 dB), cut `whoosh` (-20 dB). Add with
`update_graphic <id> {"sfx":[{"on":"enter","tag":"impact","gain_db":-14}]}`. No SFX under running captions.

## QA before calling it done (look at frames)
- [ ] Hero word occluded correctly by hair/head; no halo or flicker across the page (full-res crops, 3+ frames).
- [ ] No text over the face; all text inside the safe area; nothing clipped at frame edges.
- [ ] The running caption never duplicates a hero graphic's words on screen (use `hide_captions`).
- [ ] Every number/fact on screen was said in the footage (or confirmed by the user); samples labelled.
- [ ] Entrances land on the spoken word (step frames around the word time).
- [ ] Render QA PASSED (A/V sync, -14 LUFS, true peak <= -1 dBTP); render report warnings fixed or reported.

## Worked example (verified 2026-11-24 on project `img0088-test`, timeline v13-v17)
Dialogue: "What if you can give your child something that lasts a lifetime?" (3.4 s). Beat sheet: page 1 = running
reveal captions "what if you can give your child" (0.08-1.58 s); page 2 = payoff: `text_behind_subject` "LIFETIME"
(`hero_sans`, `lavender`, size 0.28, y 0.26, front "something that lasts a" light 0.05) 1.55-3.35 s, with
`hide_captions` 1.58-3.4 s. `graphics suggest` found no data (correct: nothing numeric is said). Draft QA PASSED,
frames inspected: LIFETIME occluded by the head, no duplicate caption, hook hands off to the hero page.
Effect-level references: `p1m/showcase.py` SC01 (editorial_stack), SC02 (text_behind_subject "LIFETIME"), SC03-SC05, SC09-SC10 are the
reference implementations of this table, rendered and inspected; `exports/showcase/SC00-reel.mp4` shows them all.
