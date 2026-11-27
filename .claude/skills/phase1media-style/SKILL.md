---
name: phase1media-style
description: The Phase1Media house editing style, measured from the owner's four reference reels (agent talking heads plus listing/neighbourhood promos). It covers the hero-word-behind-the-head typography system, running micro-captions, word-synced text timing, centred-face framing, colour grades, flash/spin/whip transitions, stat motion graphics, virtual-staging reveals, beat-cut b-roll, music ducking and sparse SFX. Use when the user says "phase1media style" or "the Phase1Media look", or asks to edit, plan, caption, grade or review a property-footage reel (listing tour, neighbourhood promo, virtual staging) in their real-estate house style. For talking-head reels "in my style", use premium-reel. Also use when they ask what the style's rules are (fonts, colours, text placement, timing, transitions, sound).
---

# Phase1Media Style

This skill is the house style guide, built from frame-level analysis of four reference videos (V1–V4, below). Use it
whenever you plan, edit, caption, grade or review a reel "in the Phase1Media style".

## How to use this skill

1. **Pick the template.** Decide whether the footage is an *authority talking head* (like V2/V3) or a *listing /
   neighbourhood promo* (like V1/V4). See section 9 below.
2. **Apply the rules in sections 2–8 and the cheat-sheet in section 10.** These are the measured, binding defaults:
   text tiers, positions, fonts, colours, timing, framing, transitions, motion graphics and sound.
3. **For a concrete example of any scene type** (hero text, micro-captions, b-roll text, motion graphics, transitions,
   montage, framing, audio), read `references/frame_by_frame_breakdown.md`. It lists every scene of the four
   reference videos with times, frame ranges, positions, colours and animation details, grouped by scene type.
4. **When editing with the p1m engine** (this repo, `phase1media-engine`), follow the engine's `CLAUDE.md` golden
   rules and workflow (`p1m ingest → transcribe → analyze → plan → timeline ops → render → frame QA`). Express this
   style as timeline operations, never as engine-code edits. The engine's existing `p1m1` skill is an earlier take on
   the same references; where the two differ, the measurements in this skill come from the full four-video analysis.
5. **Respect the hard limits:**
   - Never put foreground text over the eyes, nose or mouth.
   - Never show text before its word is spoken.
   - Graphics and stats only for things actually said, or supplied and confirmed by the user.
   - Use music and SFX only when the user supplied them or their licences are verified.
   - Keep SFX sparse.
   - Ask before using paid services.
6. **QA against the references.** Render a draft and check frames against section 10. If needed, open the contact
   sheets in `Z:\Phase1Media-Editor\References\_analysis\V<id>\` to compare (owner's PC only).

### Confidence notes (don't overstate these)
- Font names are **visual matches** (e.g. Instrument Serif / Playfair Display / Bodoni Moda for the Didone serif;
  Helvetica Neue / Inter Thin for the thin sans). The exact commercial fonts are unknown.
- Hex colours were sampled from compressed frames and are approximate.
- Blend modes on semi-transparent words are inferred (Normal at reduced opacity, or Soft Light), not confirmed.
- SFX and music calls came from spectrograms and band-energy analysis, not listening. Treat them as strong
  indications.

---

# Reference findings (measured from V1–V4)

**Source videos (owner's PC only: `Z:\Phase1Media-Editor\References\`)** — scene-level detail for every video is in `references/frame_by_frame_breakdown.md`.

| ID | File | Length | Format | Topic |
|---|---|---|---|---|
| V1 | Video-23131.mp4 | 71.40 s | 720×1280 (9:16), 29.97 fps, H.264 + AAC 44.1 kHz stereo | New-construction listing, Mooresville NC ("Carrigan Farms" lot) – presenter + drone + interior tour |
| V2 | Video-29481.mp4 | 44.12 s | 720×1280, 30 fps | Agent personal-brand piece ("Let me be the first to say…") – talking head only |
| V3 | Video-45139.mp4 | 46.37 s | 720×1280, 29.97 fps | Social-media marketing pitch with statistics – talking head + motion graphics |
| V4 | Video-62535.mp4 | 53.75 s | 720×1280, 30 fps | South End (Charlotte) lifestyle + listing promo – presenter walk-and-talk + drone/FPV + interior tour |

All four are the same presenter and the same editing house style. V2/V3 are "talking-head authority" pieces; V1/V4 are "listing / neighbourhood" pieces. The same typographic system runs through all four.

**How this was measured.** Speech was transcribed with faster-whisper large-v3 (word timestamps). Frames were sampled at 2 fps for the whole of every video (contact sheets), at 4 fps for automated stats, and at every 1–2 frames around 14 key moments (text timing and transitions). Face/subject position came from the engine's Keypoint R-CNN tracker at 4 fps. Colour was measured in CIE Lab on every 4-fps frame. Audio was analysed with per-band energy, onset detection and spectrograms. **I can't listen to audio.** The sound-effect calls come from the spectrogram and transient analysis, so treat them as strong indications, not confirmed by ear. Font names are visual matches, not confirmed files (the videos don't contain font metadata).

Working files (contact sheets, frame strips, spectrograms, JSON data) are in `Z:\Phase1Media-Editor\References\_analysis\V<id>\` (owner's PC only, not in the cloud).

---

## 1. Word-for-word spoken transcripts

Times are seconds from the start of each video. Where Whisper mis-heard a word and the on-screen text shows the correct one, the on-screen spelling is used and marked †.

### V1 – Video-23131 (listing, Mooresville)
- **[0.00–3.08]** Every neighborhood has a lot that's better than the rest, and this is it,
- **[3.08–5.12]** and it's five minutes from Carrigan† Farms.
- *(5.12–13.04: music only, drone + exterior b-roll)*
- **[13.04–16.18]** New† construction like this is hard to come by in Mooresville, North Carolina.
- **[16.46–19.98]** The quality speaks for itself, but its location is worth paying attention to.
- *(20.0–27.48: music only, interior b-roll)*
- **[27.48–31.40]** Five minutes from Carrigan† Farms, meaning five minutes from swimming at the quarry,
- **[31.48–34.56]** strawberry picking in the spring, and pumpkin patches every October.
- **[34.76–36.30]** That's what weekends look like here.
- *(36.3–61.12: music only, interior tour)*
- **[61.12–65.40]** Inside, you'll find four bedrooms, three bathrooms, and just over 3,000 square feet
- **[65.40–68.86]** of custom finished work. And if you'd like more information, comment "Mooresville."

† Whisper heard "Kerrigan" and "No construction"; the on-screen captions read "Carrigan Farms" and "New construction".

### V2 – Video-29481 (agent brand)
- **[0.00–4.48]** Let me be the first to say your property deserves the investment from your real estate agent.
- **[4.68–9.82]** There are a lot of things I stand by as non-negotiables for my clients, but the most important one is transparency.
- **[10.48–14.40]** Being in the top 1% of agents in North Carolina is not something I take lightly.
- **[14.90–20.02]** I've invested heavily in my client's success, and that investment goes far beyond what you can see.
- **[20.44–29.42]** Yes, Zillow Showcase, Homes.com, retargeting ads, and maximum exposure, but it's the internal work, my negotiation skills, and how I show up every single day.
- **[29.78–31.96]** Because far more goes into this than what's visible.
- **[32.50–37.74]** Your agent's character, their integrity, and how they show up for themselves will always reflect on how they treat you and your family.
- **[38.14–40.26]** I would be honored to get to know you and serve you.
- **[40.60–43.46]** Whether you're buying, building, or selling, click the link in my bio.

### V3 – Video-45139 (social-media pitch)
- **[0.00–4.46]** People say you can't sell real estate from social media. I've sold several solely from Instagram,
- **[4.46–9.64]** and I have the data to back it up. Listings with video get 403% more inquiries than homes without,
- **[9.64–14.04]** and 74% of homeowners say they'd rather list with an agent who markets their home with videos.
- **[14.34–18.90]** I'm blessed and honored that my profile reaches more than five million people every single month on Instagram alone,
- **[19.18–23.64]** and what that creates is real exposure, real demand, and real opportunities for my clients that is simply unmatched.
- **[24.28–25.96]** And this matters even more in luxury.
- **[26.28–33.40]** 73% of affluent buyers say social media has influenced them to purchase a particular property, from Instagram, YouTube, and TikTok leading the way.
- **[33.56–34.16]** But here's the thing:
- **[34.38–36.10]** views don't sell homes. Attention does.
- **[36.60–40.74]** And capturing someone's attention in the first three seconds isn't luck. It's craft, and it takes practice.
- **[41.06–45.66]** So if you're looking for an agent who knows how to get the job done and has the results to back it up, let's work together.

### V4 – Video-62535 (South End promo)
- **[0.00–4.24]** What if this… and this… and this… minutes from your front door?
- *(4.24–10.44: music only, drone + lifestyle b-roll)*
- **[10.44–14.06]** With South End right up the street, this Albrecht estate is where you want to be.
- *(14.06–28.44: music only, exterior + interior b-roll)*
- **[28.44–32.52]** If location is everything in real estate, this one is a smart investment.
- *(32.52–53.75: music only. Whisper also returned "For more information, visit www.southend.com" at 49–53 s. That is a hallucination: the spectrogram shows no speech after 36 s, only music fading out.)*

---

## 2. Overall editing DNA (the rules that hold across all four videos)

1. **Every sentence gets typography.** No video goes more than a few seconds with spoken words and no text on screen. Two systems run at once: big **hero words** (1–3 keywords per sentence) and tiny **running micro-captions** (every word or two).
2. **Text lives around the head, not over the face.** Hero words sit at the top of the head, composited *behind* the subject's head and hair (depth matte). Support lines sit at chest or shoulder height. No text ever covers the eyes, nose or mouth.
3. **The face is locked to the horizontal centre.** In talking-head shots, face centre x = 0.497–0.499 of frame width (standard deviation 0.7–1.1 %), even while the presenter walks. That's either deliberate reframing (crop + track) or very disciplined gimbal work.
4. **Generous headroom is reserved for type.** The top of the head sits at about 26 % of frame height (median 0.258–0.274). The eyes/face centre sit at 34–36 % of frame height. The top quarter of the frame is "text space".
5. **One accent colour family per video, plus white.** V1: purple/olive/pink. V2: royal purple and teal (plus one neon). V3: neon pink, teal, lavender, gold, red, blue (the most colourful). V4: white plus a single plum. Gradients are used inside words (two-tone fills).
6. **Serif + sans pairing on every phrase.** A high-contrast Didone/condensed serif (regular, italic or black) carries the emotion. A thin grotesk sans carries the connective words ("and I", "that's", "from your"). A bold or italic sans carries punchy words ("BUT", "You", "to back it up.").
7. **Talking-head cuts land on sentence boundaries.** The cut alternates framing: wide ↔ medium ↔ tight (punch-in/punch-out, face scale changes up to about 1.6×). Some changes are animated zooms (about 0.3 s).
8. **B-roll cuts land on the music grid.** V1 runs at about 132 BPM and cuts every 2 beats (0.91 s) or every bar (1.82 s). V4 runs at about 140 BPM and cuts every 2 beats (0.86 s) or every bar (1.71 s).
9. **Music swells into the gaps and ducks under the voice.** In the listing videos the low-band music energy drops about 12–15 dB under speech and comes back to full level the moment speech stops (V1 at 5.8 s, 20.3 s, 36.8 s and 69.3 s; V4 at 4.8 s).
10. **Transitions are energetic but short (0.1–0.5 s).** Exposure flash, rotational spin blur, directional whip blur, a camera pass across a wall, and a white flash into a photo collage. They are always motivated by a beat, a sentence end or a camera move.
11. **Listing videos use virtual-staging reveals.** An empty room furnishes itself item by item (rug unrolls, sofa, chair, lamp, curtains, art, plant) and the white balance warms as it does. This appears in V1 three times and V4 twice.
12. **Each video ends with a social CTA graphic or a scenic aerial.** V1 uses a comment-keyword pill ("Mooresville") then an aerial. V2 uses a DM-style "Click the link in my bio." bubble. V3 ends on a plain talking head with micro-captions only. V4 ends on a drone skyline reveal with the music low-pass fading out.

---

## 3. Visual style and colour grade

| | V1 (listing) | V2 (brand) | V3 (social pitch) | V4 (South End) |
|---|---|---|---|---|
| Look | Light & airy, faded blacks, pastel; drone shots teal & orange | High-key, bright, warm skin, crisp | Warm, moody, saturated, golden-hour exteriors | Cinematic teal & orange autumn; darker interiors |
| Median L* (brightness) | 55.7 | 59.6 (brightest) | 49.0 | 47.5 (darkest) |
| Black point (1st percentile L*) | **11.0 – lifted / matte** | 3.9 | 2.7 – deep | 3.9 |
| White point (99th percentile L*) | 89 – highlights rolled off | 94.9 – near clip | 88.6 | 87.8 |
| Mean saturation (HSV) | 0.18 – muted | 0.27 | 0.32 – most saturated | 0.24 |
| Lab a* / b* (tint) | −0.4 / +4.3 – neutral-cool | +4.7 / +7.4 – warm-magenta skin | +0.5 / +8.8 – warm/yellow | −1.2 / +8.0 – teal shadows + orange |

Common traits:
- **Shallow depth of field** on every talking head (background lights become bokeh balls). Fast lens and/or a portrait-mode look.
- **Skin is protected.** The grade pushes the environment (teal skies, orange leaves, olive grass) while skin stays natural and warm.
- **Soft bloom/halation on highlights**, especially windows and lamps in V2 and V4.
- **Interior b-roll** has a slight vignette and darker corridors (V1 49.5–51.5 s, V4 43.5–44.5 s). The bright room at the end of a corridor becomes the "reveal".
- **Drone footage** is the most saturated (orange dirt or autumn leaves against a teal sky) with crushed shadows in the tree lines.
- Delivered as a 720×1280 export (probably downscaled from 1080×1920 by the platform). Bitrate 1.4–2.2 Mb/s.

---

## 4. Typography system

### 4.1 Three text tiers

| Tier | Role | Size (at 1280 px frame height) | Vertical position (0 = top) | Layering | Typical fonts |
|---|---|---|---|---|---|
| **T1 – Hero word** | 1–2 key words per sentence ("BETTER", "LET ME", "BUT", "73%", "location") | Cap height 60–120 px (**5–9 % of frame height**); word width 50–90 % of frame width | **0.10–0.32**, straddling the top of the head (the head top sits at about 0.26) | **Behind the subject** (hair/head occludes letters) | Didone serif (regular/italic/black), extra-bold sans caps, bold italic sans |
| **T2 – Support line** | Completes the phrase ("than the rest.", "deserves the", "don't sell homes.") | Cap/x-height 30–60 px (**2.5–5 %**) | **0.45–0.57**, chest or shoulder height; occasionally 0.25–0.30 (neck) when T1 sits higher | In front of the body, often still behind the long hair | Condensed serif white, italic serif in the accent colour |
| **T3 – Micro-caption** | Running caption, 1–3 words at a time, every word | x-height about 12–16 px (**1–1.5 %**), cap about 2–2.5 % | **0.40–0.60**, centred on the sternum/chest; follows the subject | Foreground, never behind | Thin/light grotesk sans in white; a bold sans for stressed words ("one,", "the", "to say,") |

### 4.2 Fonts (visual matches)
- **Condensed high-contrast Didone serif** (hairline serifs, tall x-height). Closest free matches: *Instrument Serif*, *Playfair Display*, *Bodoni Moda*. Commercial look-alikes: *PP Editorial New*, *Canela Condensed*. Used for: "AND THIS / IS IT.", "than the rest.", "LET ME", "deserves the", "I would be", "What if / this?", "and this?", "Views / don't sell / homes.", "Attention / does.".
  - **Italic** version, often in the accent colour: "neighborhood,", "investment", "TRANSPARENCY.", "honored", "visible.", "practice.", "luxury.", "I take lightly.", "goes far beyond,".
  - **Black/heavy** version, caps: "QUALITY / SPEAKS / ITSELF", "BUT ITS / LOCATION,".
- **Thin / ultralight geometric-grotesk sans** (Helvetica Neue UltraLight or Light, *Inter Thin*, *Montserrat Thin*). Used for: "Every,", "that's", "from", "and it's", "from your", "and I", "have", "and that", "and it takes", and *all* T3 micro-captions.
- **Extra-bold / black wide sans** (Montserrat ExtraBold, Archivo Black, *Inter Black*). Used for: "BETTER" (olive), "YOUR PROPERTY" (purple caps), "AGENT" (teal), "TOP 1%" (neon), "IS NOT", "BUT", "INVESTMENT", "CAN SEE", "73%/74%", "5 Million".
- **Bold italic sans** (Helvetica Neue Bold Italic or *Inter Bold Italic*), mostly V3: "You", "can't sell", "who", "markets", "with", "to / back / it up.", "isn't".
- **Medium grotesk** (SF Pro / Helvetica Medium) for V1 "Carrigan Farms," and "5 minutes,", with a soft glow.
- **UI-style sans** (SF Pro/Inter Semibold) inside graphics: pills, DM bubble, counter labels.
- **V4 uses one family only** (Playfair-style Didone, regular). It's the most "luxury editorial" of the four.

### 4.3 Colour palette sampled from the frames (approximate hex)
| Use | Colour |
|---|---|
| Default type | White #FFFFFF at roughly 85–100 % opacity |
| Royal purple (V2 "LET ME", "YOUR PROPERTY") | #6D2E7D / #632472 |
| Lavender→violet italic (V1 "neighborhood", V2 "honored", V3 "the data") | #9C73BE → #654A7C; V3 #D78BC4 → #C9A6F0 |
| Plum (V4 "location") | #4D1C50 |
| Teal (V2 "investment", "AGENT"; V3 "markets") | #2F778C (deep) / #3EB5C8 (bright) |
| Olive (V1 "BETTER") | #686B13 |
| Hot pink (V1 "LOCATION,") | about #FF6FC8 |
| Neon pink with glow (V3 "74%", "73%", 403 % bar) | #FC48C1 core, magenta outer glow |
| Neon magenta→cyan (V2 "TOP 1%") | #FF66E6 → #A0F0FF |
| Metallic gold/bronze gradient (V3 "can't sell", "luck") | #A5702C → #5D3503 |
| Red (V3 "Views", strike-through in V2) | #FB2102 / about #E62020 |
| Blue italic (V3 "practice.", "craft", "here's") | #1074B0 → #23A4EA (blue→purple gradient on "here's / thing") |
| Pill accent (V2) | Charcoal #2E2E2E fill, yellow #EFCB2E outline |
| Pill accent (V3) | Translucent violet glass, lavender outline glow, dark-purple label |
| CTA pill (V1) | Translucent warm taupe/beige (#B89C8A at about 70 %), white label |

### 4.4 Blend, opacity and finish
- Most type is **Normal blend at 85–100 % opacity**. Some hero words read as semi-transparent or "soft light" against the background: V3 "People say:" (pale blue-grey), V2 "INVESTMENT" and "CAN SEE" (grey, about 60–70 %), V3 "profile", "blessed,", "honored" (dark translucent). I can't tell from the export whether these use reduced opacity or an Overlay/Soft-Light blend. Reproduce them with about 65 % opacity Normal, or Soft Light, and pick by eye.
- **Neon numbers** (73 %, 74 %, TOP 1 %, the 403 % bar) have a coloured outer glow (screen/additive, radius about 15–25 px at 1280 px tall).
- **Gradient fills** run vertical or diagonal two-tone across the word, never rainbow.
- **No drop shadows, outlines or boxes** on hero text. The only boxes are UI-style pills and bubbles.
- **Depth layering.** Hero words are placed behind a subject matte, so hair strands cross the letters (visible on "LET ME", "YOUR PROPERTY", "BUT", "TOP 1%", "73%", "location", "markets", "the data"). On b-roll the same trick puts words behind door frames or foreground objects (V1 "SPEAKS" at 17.25 s).

### 4.5 Layout relative to face and frame
- **Horizontal:** text is centred on the face (x = 0.5) because the face is centred. Width is usually 55–80 % of the frame with about 8–15 % side margins. Big words may run edge to edge ("neighborhood,", "honored", "blessed,").
- **Stacked phrase pattern:** a small connective word sits *above or left-offset* of the big word ("that's" over "BETTER"; "and I" over "the data"; "If" over "location"; "who" over "markets"; "and this" over "matters"). The small word overlaps the top-left of the big word by about 20–40 % of its height.
- **Diagonal stagger:** V3 "to / back / it up." steps down-right, about 0.05 frame height per line.
- **Side placement for lists:** when the speaker lists things, the items go **left and right of the head at eye or shoulder level** (V2 "retargeting" left, "maximum" right, "exposure," right; the Zillow logo left of the head, Homes.com right; the pills Character left, HOW right, Integrity at the chest; V3 Instagram left, YouTube at the chest, TikTok right; V3 Exposure left, Demand centre, Opportunities right).
- **Safe zones respected:** nothing below about 0.62 except CTA graphics, and nothing in the far top 6 %, so platform UI doesn't cover text.

### 4.6 Text animation
- **Entrance (default):** fade from 0 % plus Gaussian blur (about 10–20 px) to sharp over **4–8 frames (0.13–0.27 s)**, with a slight scale-down from about 105–110 % to 100 %. Measured: "IS TRANSPARENCY." is fully in within 6 frames; "If location" ramps over 8 frames (28.97–29.23 s).
- **Word-by-word build** inside a hero line: "AND" → "AND THIS" (V1 2.5–3.0 s); "Character" → "Integrity" → "HOW".
- **Crossfade between hero phrases:** about 3–4 frames with blur ("Every, / neighborhood," → "that's BETTER than the rest." at V1 1.27–1.40 s).
- **Exit:** fade plus blur over 3–5 frames, or the text leaves with a hard cut. Hero words often **hold through the next 1–2 micro-captions** ("BUT" holds 25.6–27.3 s while "it's the" and "internal" change below it).
- **Scale with the camera:** when the shot zooms out (V1 5.0 s) or punches in (V2 25.8 s), the hero text scales *with* the plate, so it reads as part of the scene.
- **Special animations:** a red strike-through line draws left→right across "IS NOT" (V2 13.5 s) and retracts (15.0 s). A circle grows and morphs into a pill (V2 33.0–35.0 s). A neon bar fills with a rolling % counter (V3 6.5–9.5 s). 3D photo cards swing in on both sides (V3 7.0–8.5 s). Platform icons pop in with an overshoot scale (V3 32–33 s). A 3D "text tunnel" scales lines toward the camera and blurs them past the lens during an FPV push (V4 31.2–34.0 s).

### 4.7 Timing of text against speech (frame-measured)
| Example | Word onset (Whisper) | Text fully readable | Offset |
|---|---|---|---|
| V1 "better" → "BETTER" | 1.44 s | 1.40–1.47 s | **0 to −0.04 s (on the word)** |
| V2 "one," micro-caption | 9.16 s | ≤ 9.40 s | about +0.1–0.2 s |
| V2 "is" → "IS" | 9.42 s | 9.73 s | +0.3 s |
| V2 "transparency" → "TRANSPARENCY." | 9.82 s | 9.93 s | **+0.11 s** |
| V2 "but" → "BUT" | 25.30 s | fades 25.53, full 25.73 s | +0.2–0.4 s (lands with the punch-in zoom) |
| V3 "73" → "73%" hero | 26.28 s | flash cut 26.60, glow full 27.2 s | +0.5–0.9 s (micro-caption "73% of" lands first at 26.6) |
| V3 "views" → "Views" | 34.38 s | 34.80 s (with the cut) | +0.4 s, lands on the cut |
| V4 "location" → "If location" | 28.92 s | 29.0–29.23 s | +0.1–0.3 s |

**Rule:** text **never appears before the word** (allowing for about 0.1 s of Whisper jitter). Micro-captions land on the word onset (0–3 frames after). Hero words land within 0–0.4 s, and when a cut or zoom falls near the word, the hero waits and lands *with* the cut or zoom. Big stat graphics can trail by 0.5–0.9 s so the number is "said, then shown big".

---

## 5. Framing, camera and face tracking

| Metric (talking-head frames) | V1 | V2 | V3 | V4 |
|---|---|---|---|---|
| Face centre x, mean (sd) | 0.50 (with presenter) | **0.497 (0.011)** | **0.499 (0.007)** | 0.50 in presenter shots |
| Face centre y, median | 0.347 | 0.359 | 0.341 | 0.37–0.40 (wider, walking) |
| Top of head (person box), median | 0.272 | 0.274 | 0.258 | 0.33 |
| Person bottom | 0.99 (cut at the shins or below the frame) | 0.99 | 0.985 | 0.965 (full body, walking) |
| Face size (radius / frame width) | 0.11–0.15 | 0.10–0.20 | 0.07–0.21 | 0.07–0.23 |

- **Centred subject, vertical-native composition.** The presenter is always dead centre. In walking shots (V3 rooftop, V4 market/porch, V1 porch) the camera tracks backwards on a gimbal and holds her centred while she walks toward it.
- **Shot sizes:** wide (full or ¾ body, face radius about 0.10–0.12), medium (knees up, about 0.15) and medium-close (waist up, about 0.19–0.21). Consecutive talking-head cuts change size by about 1.3–1.6×.
- **Punch-in zooms** are used as emphasis on a hero word (V2 "BUT" at 25.8 s, an animated zoom of about 0.3 s; V2 2.0–2.5 s). Push-outs re-establish ("Carrigan Farms" at V1 5.0 s).
- **Multiple setups per video:** V2 uses 5 locations (sofa, hallway, kitchen island, armchair by a teal wall, living room); V3 uses 5 (indoor stairs, rooftop walkway, rail, patio sofa, bright living room). A location change resets attention every 5–10 s.
- **B-roll camera language:** FPV drone through yards and over grass (heavy motion blur, fisheye), smooth drone orbits and rises, gimbal push-ins through doorways, foreground parallax (stair balusters, columns, fireplace edges), and low angles with sun-star flares.

---

## 6. Transitions catalogue

| Name | Where | Duration | Mechanics |
|---|---|---|---|
| **Exposure flash cut** | V2 20.47 s, 29.97 s; V3 26.60 s; V2 4.83 s (bloom) | 3–5 frames | Outgoing frame blows out to white with blur, 1 blurred white frame, incoming frame starts overexposed and settles. Often has a high-frequency "flash/whoosh" transient. |
| **Spin / rotational blur** | V1 7.47–7.87 s; V1 28.5 s | 12 frames (about 0.4 s) | Outgoing zooms in and rotates about 180°+ with radial blur; incoming continues the rotation and decelerates (ease-out). Drone → drone. |
| **Whip / directional blur** | V1 12.1–12.3, 12.97–13.10, 39.5, 27.5 s; V4 15.0–15.2 s | 3–6 frames | Heavy directional motion blur matching the camera move direction. Mixes real FPV motion blur with added blur. |
| **Wall-pass wipe** | V4 14.2–14.4 s | about 6 frames | The camera pans fast across a brick wall that fills the frame, then reveals the empty porch. A riser SFX builds into it (13.5–14.25 s). |
| **Flash into photo collage** | V3 2.44–2.53 s | 3 frames | White blurred flash, then the background is replaced by a wall of her Instagram thumbnails behind the cut-out presenter. Push-in on the collage (3.0–3.3 s). |
| **Animated punch-in** | V2 25.6–26.0 s, V2 2.0–2.5 s | 6–12 frames | Fast scale-up (about 1.3×) on the plate and the hero text together. |
| **Jump cut with framing change** | All talking-head cuts | 0 frames | Hard cut on the sentence boundary, alternating wide/medium/tight. |
| **J-cut (audio leads)** | V4 28.44 → 28.80 s | Voice leads by 0.36 s | The voice starts over the b-roll, then cuts to the speaker. |
| **Beat cuts** | V1 46.78/47.68/48.58/49.52 s; 56.79–60.39 s; V4 6.5/7.4/8.23 s, 26.27–28.83 s | — | Hard cuts every 2 beats (0.86–0.91 s) or every bar. |
| **Music-drop cut** | V1 5.80 s; V4 4.80 s | — | Speech ends, the music hits full and the cut to a drone shot happens on the downbeat. |

---

## 7. Motion graphics catalogue
1. **Neon progress bar with counter** (V3 6.5–9.5 s): horizontal pink gradient bar with glow at chest height, filling left→right, white % label at the right end rolling 373 % → 403 %. Small caption "Listings / get 403%" above it.
2. **Floating 3D photo/video cards** (V3 7.0–8.5 s): 2–3 phone-ratio thumbnails, perspective-tilted about 20–30°, swing in from left and right at waist height and drift.
3. **Giant neon stat number** (V3 "74%" 10.5–12.5 s at chest height; "73%" 26.8–30.0 s above the head): extra-bold sans, pink core plus glow, behind the hair.
4. **Neon gradient headline** (V2 "TOP 1%" 11.0–12.5 s): magenta→cyan, glow, above the head.
5. **Brand logos as text** (V2 Zillow + "Showcase" badge left of the head 21.3–22.2 s; Homes.com right 22.5–23.0 s): official logos, pop in on the word.
6. **Platform icons** (V3 Instagram 32.0 s left, YouTube 32.5 s chest, TikTok 33.0 s right): app-icon style, scale-pop.
7. **Keyword pills** (V2 33–36 s: charcoal + yellow outline, "Character", "Integrity", "HOW", each starting as a dot and morphing into a pill; V3 21–23 s: violet glass pills "Exposure", "Demand", "Opportunities").
8. **Strike-through** (V2 "IS NOT", red line draw-on/draw-off).
9. **Photo-mosaic background replacement** (V3 2.5–4.4 s).
10. **Virtual staging reveal** (V1 44.0–46.6, 52–53, 54–56.5 s; V4 44.5–46.5, 47.0–50.2 s): AI-generated furnishing. Items appear one by one about every 0.2–0.4 s (rug unroll, sofa slide, chair, lamp, curtains, art, plant) and the colour temperature warms from cool to warm daylight.
11. **3D text tunnel** (V4 31.2–34.0 s): lines appear small at the vanishing point (the house) and travel toward the camera with growing blur, timed to the FPV push and the spoken words.
12. **CTA graphics**: V1 comment-keyword pill **"Mooresville"** (translucent taupe pill, chest height, 68.2–69.3 s); V2 DM-style bubble (round avatar + grey translucent bubble "Click the link in my bio.", 43.0–44.1 s).

---

## 8. Sound design and music

| | V1 | V2 | V3 | V4 |
|---|---|---|---|---|
| Music | Instrumental, about 132 BPM; full in gaps, ducked about 12 dB under VO | Soft continuous bed, barely under the voice | Quiet bed under the voice | Instrumental, about 140 BPM, hi-hat-driven; thin/filtered under the opening VO |
| Music events | Downbeat with the first drone cut at 5.80 s; dropout 9.0–9.4 s → whip at 9.44 s; music cut out about 66–69 s so the CTA is dry; returns wide-stereo on the final aerial 69.3 s | Sub-bass swell 1.6–4.0 s under the hook | Music stops 5.3–6.1 s (silent beat before the first stat) | Full drop at 4.80 s on the drone reveal; low-pass filter fade-out 50.5–53.7 s |
| SFX (from the spectrogram) | Snare-like hits every 1.82 s are part of the music; no obvious added SFX | Sharp broadband transient about 10.9–11.0 s ("TOP 1%" neon, glitch/zap); transient about 13.3 s (strike-through swipe); bursts at the 20.47 and 29.97 s flashes (flash whoosh) | High shimmer/sparkle 6.1–7.0 s (403 % bar build) and 9.7–10.4 s (into 74 %); short whistle about 24.8 s; **low boom/impact at 35.0 s on "Views"** | **Riser** 13.5–14.25 s into the wall-wipe; riser about 20.3–21.0 s before the cut to interiors |
| VO treatment | Clean, close, compressed; no reverb | Same | Same | Same |

**Pattern:** sound effects are **sparse**, roughly one per 8–15 s. They mark three kinds of moment: (a) a big stat or graphic entrance (shimmer or zap), (b) a transition (riser, whoosh or flash) and (c) the thesis line (boom on "Views"). Micro-captions never get SFX. The music does the heavy lifting, and its arrangement (drops, dropouts, filter sweeps) is cut to the picture.

---

## 9. Pacing and structure templates

**Authority talking head (V2, V3):** hook line with a hero word in 0–0.5 s (no blank intro). A new hero phrase every 1.5–3 s, a framing change every 2–5 s, a location change every 5–10 s, a graphic beat every 6–10 s and a CTA in the last 2–3 s. Average shot length: V2 about 3.5 s, V3 about 4 s for talking-head setups, with punch-ins inside them.

**Listing / neighbourhood (V1, V4):** presenter hook with hero text (4–6 s), then a music drop into a drone reveal (5–8 s of b-roll), presenter context lines, then b-roll montage cut on the beat with occasional hero words *on b-roll* (QUALITY / SPEAKS / ITSELF, BUT ITS LOCATION, the text tunnel). Then a long music-only interior tour with staging reveals (20–25 s), presenter specs and CTA (V1), and an aerial outro.

---

## 10. Parameter cheat-sheet (for the future skill)

```
canvas: 1080x1920 (9:16), 30 fps (29.97 ok)
subject: face_cx = 0.50 ±0.01 (track + crop), head_top ≈ 0.26 H, eye/face centre ≈ 0.34–0.36 H
shot sizes: wide (face r≈0.11) / medium (≈0.15) / tight (≈0.20); change size every talking-head cut
hero_text:   y 0.10–0.32 H, behind subject matte, cap height 5–9 % H, width ≤ 0.9 W, centred x
             fonts: didone serif (reg/italic/black) | extra-bold sans caps | bold italic sans
             colour: white or ONE accent (+ optional 2-tone gradient); neon only for numbers
support_text: y 0.45–0.57 H, 2.5–5 % H, white condensed serif or accent italic serif
micro_caption: y 0.40–0.60 H (sternum), 1–3 words, thin sans white 90 %, bold sans for stressed words,
               x-height ~1.2 % H, on word onset (0–3 frames), fade+blur in 3–4 frames
connective words: thin sans, smaller, offset above-left of the hero word, overlapping 20–40 %
entrance: opacity 0→100 %, blur 15→0 px, scale 108→100 %, 4–8 frames, ease-out
exit: fade+blur 3–5 frames, or exit on the cut; hero holds through the next 1–2 micro-captions
timing: never before the word; hero +0–0.4 s; snap the hero to a nearby cut/zoom; big stats may trail 0.5–0.9 s
lists: items placed L / centre / R around the head at eye–shoulder height, appearing on each word
transitions: flash (3–5 f), spin blur (≈12 f), whip blur (3–6 f), wall-wipe, punch-in zoom (6–12 f)
b-roll cuts: on the music grid (2 beats or 1 bar); music up in VO gaps, duck ≈12–15 dB under VO
sfx: ≤1 per 8–15 s; shimmer for stats, riser/whoosh for transitions, boom for the thesis line
grade: per video – airy-matte (lifted blacks 10 L*) | high-key warm | warm moody saturated | teal-orange cinematic
```
