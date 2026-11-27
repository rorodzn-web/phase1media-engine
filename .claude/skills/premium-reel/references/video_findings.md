# Reference video findings (11 unique reels)

Source videos: on the owner's PC only (`Z:\Phase1Media-Editor\References\`, not in the repo). Every video is 720x1280 9:16 except V17957 (360x640).
`Video-93371.mp4` is a byte-identical duplicate of `Video-29481.mp4` (same MD5), so it's covered by V2.

Full per-video findings (frame-by-frame timings, hex samples, transcripts, best frames):
- V1–V4: `References\01_Reference_Findings_Report.md` + `02_Frame_by_Frame_Breakdown.md` (also summarised in
  the `phase1media-style` skill).
- New reels: **`references/videos/V<id>.md` in this skill** (copied from `References\_analysis\V<id>indings.md`;
  available in the cloud). PC only: contact sheets `_analysis\V<id>\sheet_NN.jpg` (2 fps,
  timestamped). Full-res frames: `_analysis\V<id>\f6\NNNN.jpg` (6 fps, t = (N-1)/6). Word timings:
  `words.txt` / `words.json`.
- Curated stills: `frames\` (the "If you're a videographer" hook, frame by frame), `frames_instagram\` (the
  "If you're on Instagram" hook build), `frames_403_ui\` (V3's 403 % neon bar + floating cards),
  `frames_simple_captions\` (V2's thin running micro-captions).

Font names are visual matches. Hex values are sampled from compressed frames (±8–10). SFX can't be heard
from frames and are never asserted here. Agent-measured timings were spot-checked against frames.

## Catalogue
| ID | File | Len | Creator / format | Mode | Signature techniques |
|---|---|---|---|---|---|
| V1 | Video-23131 | 71 s | agent listing promo, presenter + drone + interiors | B | serif/sans hero lockups behind the head, beat-cut B-roll, virtual staging, comment-keyword pill |
| V2 | Video-29481 (=93371) | 44 s | agent brand talking head | B | "LET ME" purple Didone, thin chest micro-captions, red strike-through, TOP 1 % neon, dot→pill keyword pills, DM-bubble CTA |
| V3 | Video-45139 | 46 s | agent social-media pitch | B/A | neon 403 % bar growing from the hand with a rolling counter, 3D floating cards, giant neon %, photo-wall flash, platform icons |
| V4 | Video-62535 | 54 s | neighbourhood promo | B/D | single Didone family, 3D text tunnel on an FPV push, drone reveal, LPF music out |
| V5 | Video-14457 | 72 s | editing-course ad as a mafia skit | C/A | colour-rotating hero stacks, smear/echo text animation, live grade demo + colour wheel, B&W ending with a colour CTA |
| V6 | Video-17957 | 52 s | videography agency origin story | B/A | **Difference-blend** thin micro-captions placed on the free side, scan-line **hologram ghosts**, slot stacks, bento grid, curved carousel, PiP over blurred room, gold logo bloom |
| V7 | Video-23291 | 28 s | caption-font skit (western bar) | C | 3-tier mixed type, colour sweeps/cycles, environment-matched fonts (marquee bulbs, neon), DOF-matched world-locked word, crosshair gag |
| V8 | Video-26076 | 35 s | agent intro (walking, 4 locations) | B/A | Montserrat Black UPPER hero + display serif place words, cool text on warm footage, flanking map cards, flyer carousel, DM "Im ready to BUY!" CTA |
| V9 | Video-34515 | 35 s | agent tips listicle ("under 30 seconds") | B/A | **live countdown timer on the laptop** as the list device, glass iOS notifications, neon ring→dot→capsule pills, Didone staircase, gradient italic serif, chat bubbles |
| V10 | Video-5119 | 31 s | videographer course funnel (2 speakers) | A | multi-hook stack, light-streak "videographer", STOP SCROLLING red, two-tier anchor/swap, head-only mask, per-letter AOC, frosted-glass CTA pill |
| V11 | Video-94859 | 46 s | agent brand / values | B | eye-level hero masked by the face ("g…al"), muted slate/charcoal/copper, Helvetica weight contrast, 3D reel carousel, comment-card flips, listing-photo ribbon behind the head |

## Cross-video technique index (where to look)

**Caption tiers**
- *Thin white micro-caption, one word, fixed at the chest (y 0.49–0.58):* V2, V8 (Poppins), V9 (~70 %
  opacity), V10, V11, V5 (Poppins SemiBold, y 0.53).
- *The same, but on the free side of the speaker and in Difference blend:* V6.
- *Micro-captions hidden while a hero build is up:* V9.

**Hero lockups (small white + giant colour + small white, negative leading −20 to −35 %)**
- V10: orange/blue gradient families.
- V5: a different hue per word, with overlaps tinted by a blend mode.
- V7: 3-tier sans + italic serif.
- V8: thin Montserrat over Montserrat Black UPPER.
- V6: thin-over-bold slot stack.

**Serif systems**
- *Didone hero / editorial:* V2, V4.
- *Didone staircase, one word per line:* V9.
- *Italic serif with a dark→light gradient:* V9 (purple, cyan, maroon).
- *Heavy display serif for place words:* V8.
- *Italic serif accent:* V7.

**Behind the subject**
- *Hero above/at the top of the head:* V1–V3, V8, V10.
- *At eye level, so the face hides the middle letters:* V11.
- *Hats and heads cut into the headroom type:* V7.
- *Foreground-object sandwich:* V7.
- *Photo ribbon or photos behind the head:* V11.
- *Map card behind the head:* V8.

**Colour**
- *Board palette and gradients:* V10 (Sunset/Electric).
- *Cool on warm:* V8 (indigo, violet and royal blue on golden hour).
- *Muted luxury:* V11 (slate #6A7A8E, charcoal #2B2A27, copper #864F33→#CE7E5A).
- *Luxe gradients:* V9 (plum, maroon→copper, ice-cyan).
- *Pulled from set lights:* V7.
- *Rotating neon:* V5.
- *One red word for a problem or interrupt:* V10 (STOP), V8 (HELP).

**Colour animation**
- *Pale→saturated fill:* V8 (HELP), V9 (unnecessary).
- *Coral→white ramp:* V11 (average).
- *White shine sweep:* V7 (cowgirl), V5 (captions).
- *Colour wave across a word:* V7 (really).
- *Per-beat colour cycle:* V7 (this!).

**Entrances**
- *Blur + scale-down 110–120→100 %, ghosted 30–60 %, 2–3 frames:* V8, V10, V11.
- *Light-streak birth:* V10.
- *Horizontal smear slide:* V5, V8, V10.
- *Vertical echo drop / echo trail:* V5, V7.
- *Per-letter fly-in:* V10.
- *Ticker window slide:* V6.
- *Rotated block:* V9.

**Exits**
- *Disperse/drop:* V8.
- *Slide right with streak smear:* V11.
- *Explode up:* V10.
- *Slit/streak glitch:* V7.
- *Block glitch:* V6.
- *Hard cut on a framing change:* V9.

**Anchor holds**
- *Hero holds 3–4 s while micro-captions run:* V8 (WHEN, MORE), V10 (WHY, Every Branding video).
- *CTA held 2.3–3.2 s:* V6, V7.

**UI listicle**
- *Neon pills ring→dot→capsule→label:* V9.
- *Dot→pill keyword pills:* V2.
- *Glass pills:* V3.
- *Countdown timer as the list spine:* V9.
- *Glass iOS notification per tip:* V9.
- *Chat bubbles:* V9.

**Proof media**
- *3D reel carousel:* V11, V6 (curved).
- *Comment cards flipping in:* V11.
- *Flyer carousel:* V8.
- *Map cards flanking the head:* V8.
- *Floating translucent reels:* V6.
- *Bento grid:* V6.
- *PiP over a blurred room:* V6.
- *Photo wall:* V3.
- *Framed wall photo:* V6.
- *Screen-recording band:* V5.

**Numbers**
- *403 % neon bar + rolling %, drains to 0 % on "without":* V3.
- *Giant neon %:* V3.
- *Giant "18" / "7 figures" / "$128,000":* V6.
- *Gold 3D "17" tracked to a laptop:* V6.
- *Red rising "overprice" gauge:* V9.

**Depth extras**
- *Scan-line hologram ghosts with mosaic build:* V6.
- *DOF-matched, world-locked word:* V7.
- *Environment-matched fonts:* V7.
- *3D text tunnel:* V4.
- *Virtual staging:* V1, V4.

**Transitions**
- *1-frame whip/blur/defocus/flash on every location change:* V6, V8, V10.
- *White flash + punch-in:* V9, V11.
- *Exposure flash + zoom-out settle:* V5.
- *Pixel-mosaic build:* V5, V6.
- *Bloom-in logo card:* V6.

**Cut rhythm**
- *Punch-in rhythm, creep-zoom then snap:* V9.
- *Long A-roll holds + 0.2–0.8 s B-roll bursts:* V6.
- *One take carried by graphics:* V11.

**CTA**
- *Frosted-glass pill:* V10.
- *DM/notification card:* V8, V2.
- *Quoted keyword held 2+ s:* V6, V7.
- *B&W fade, colour CTA only:* V5.
- *Gold logo end card:* V6.

**Hooks**
- *Audience call-out:* V10.
- *Negation:* V8 ("I did not STUMBLE").
- *Number/time:* V6 ("2 years ago today").
- *Authority + promise + visible timer:* V9.
- *Values + half-hidden word puzzle:* V11.
- *Cold-open conflict:* V5.
- *Self-referential product demo:* V7.

## Measured defaults (medians across the new reels)
- Hero cap height 5–9 % H (numbers up to 15 %); support 2.5–4 %; micro-caption cap 2.2–4 %.
- Hero entrance 0.17–0.5 s. Micro-captions swap on the word (lag 0–0.15 s). Heroes land −0.2…+0.3 s around the
  word (they're often slightly early in these reels; Premium Reel keeps "not before the word" as the rule and
  allows ≤0.2 s lead only for ghost-ins).
- Pop-up graphics land 0.1–0.35 s after their trigger word; multi-item stagger ≈0.17 s.
- ASL 1.7–6.5 s. Text events every 0.3–1 s carry the pace even when cuts are slow.
- Every location change gets a 1–2 frame whip/flash/defocus; hard cuts stay within a setup.
