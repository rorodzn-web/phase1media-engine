---
name: bold-2
description: "Bold 2" - the owner's captions-only Bold (style board made 2026-12-10 from an agent talking-head reel; first used on the img5842 holiday promo, saved by the owner the same day). One white word at a time on the speaker's torso (Montserrat 800, lowercase as spoken, hard swaps), and on every key phrase a two-tier hero stack - a small white setup word overlapping the top of a huge Montserrat 900 payoff word that sits BEHIND the head - with an optional second stack IN FRONT at the chest, so the head is sandwiched between type. Payoff colour is the board's hot orange by default; the owner swaps it per video (aqua/green on the holiday promo). No face lock, no B&W beat, no black text unless asked. Use when the owner says "Bold 2", "Bold captions", "Bold captions only", "like the holiday promo"; plain "Bold" = ask Bold 1 (full look, bold-1) or Bold 2.
---

# Bold 2 (Bold captions only)

The owner named this version **Bold 2** on 2026-12-12. **Bold 1** (`bold-1`) is the full reel look: face-locked
camera, captions riding the head, punch-ins, the B&W beat. Same board, same type system.

Authority: owner's words > this skill > the Bold board > premium-reel defaults. Everything in `premium-reel` this
skill doesn't override still applies (never text on the face, safe area, never invent data, sound decisions).

- **Board:** artifact https://claude.ai/artifact/1q4V1rT8TCFoyMQg3kF7zN ("Bold style board", made 2026-12-10 from
  https://www.instagram.com/reel/DgKjt71xR3c/). Local copy: `References/style_boards/DgKjt71xR3c/board.html` and
  `board_text.txt` (the 10 sections and the rulebook as plain text). No measure folder or frames were kept.
- **Reference render (owner-approved to save as the style):** `projects/img5842-gold/exports/img5842-gold_v0032_final.mp4`
  (preview `img5842_holiday_promo_v3_bold_preview.mp4`).
- **Reference build:** `reference_build/make.py` → `bold_captions()` (run with `P1M_VARIANT=bold`). **Start every
  new Bold edit by copying that function**; it only needs `el`, the word list `W`/`T`, the head-top values and the
  camera `zmax`.

## 1. Owner overrides (these win over the board)
From the first use (2026-12-10): "use our new Bold style. But instead of big orange text, make it big aqua/green
text. no black text at all, only white for the smaller words. Also do not do any black and white frames. I just want
the caption styles from Bold." Then: "Yes, save it."
- **Payoff colour is per video.** Board default orange `#F15A07` (deep `#F04C05`); the holiday promo used the aqua/green
  gradient `#4DFFE4 → #1FE58E` + glow `#2AF5C066`. Ask or follow the owner's colour words; one accent colour per video.
- **No black text.** Setup words, running captions and white-only stacks are white `#FFFFFF`. Accent only on payoffs.
- **No black-and-white drain** unless the owner asks for it (the board has one B&W beat; the owner turned it off).
- **"Caption styles only"** means: keep the video's own camera, transitions, grade, graphics and sound; change only
  the type system below. The board's camera/transition/sound rules (sections 7, 8, 10) belong to Bold 1 (`bold-1`).
- **On request only:** the head-centred camera (`lock_face`) and captions that follow the head
  (`set_caption_style follow`) are documented in `bold-1` §3; add them only when the owner asks.

## 2. Type system (from the board, measured)
| Role | Font | Size | Colour | Layer / position |
|---|---|---|---|---|
| Running caption | Montserrat 800 | 0.115 W, fit ≤ 0.84 W | white, shadow `0 3 10 rgba(0,0,0,.35)` | foreground, **on the torso** (y 0.625 on the holiday promo; board 0.555 is just under the chin, too high once punch-ins enlarge her) |
| Payoff (upper) | Montserrat 900, lowercase | fit 0.56–0.94 W (≤ 0.94/zoom); may bleed off the edges on the loudest word | accent gradient + glow | behind_subject; baseline ~30 % of the x-height below the head top (`y = head_top − 0.28·capH`) |
| Setup word | Montserrat 900 | 0.5× the payoff (fit ≤ 0.9 W) | white, soft shadow | same layer as its payoff, bottom ~35 % overlapping the payoff's top (`y = payoff_top − 0.15·capH_setup`) |
| Lower stack | Montserrat 900 | fit 0.4–0.66 W | white or accent | foreground, cap centre y 0.645 (chest band 0.61–0.68), above it an optional white setup word |
`capH = size · 1080/1920 · 0.70` (Montserrat cap height). Text is lowercase as spoken; sentence capitals and
punctuation kept ("season,", "for free.", "Holidays!").

## 3. Behaviour
- **Running caption:** one word per page, start = word onset (hard cut, no entrance/exit), held until the next word or
  0.9 s in a pause, never across a clip cut. It keeps running under an upper-only stack (duplicates are fine) and is
  **hidden only while a lower stack fills the chest band**.
- **Stacks:** payoffs are the script's key words (the owner's highlighted words, numbers, dates, the offer, the
  sign-off); setup words are words spoken with them, never invented. Hold 1.2–2 s, then clear together. Spoken
  numbers become stacks, never counters.
- **Motion:** 0.16 s entrances / 0.12 s exits with motion blur (`motion_blur: true`, blur 8). Single stack: payoff
  `rise`, setup `rise` +0.08 s, exit `drop` (up). Double stack: upper `slide_right` (enters from the left), lower
  `slide_left` (from the right), both exit the way they were moving. Last stack holds to the end.
- **Sound:** board rule is silence on the running captions and a low hit (`impact`, −18 dB) on each stack entrance.
  On the holiday promo the owner's existing iPhone taps (−12 dB on each white word) were kept; ask if unsure.

## 4. Build steps
1. Base timeline + word timings as usual (`phase1media-editor`); measure the head top per stack (`heads()` in the
   reference build) so the payoffs tuck behind the hair.
2. Copy `bold_captions()`, list the stacks (`upper(setup, payoff, start, end, width)` / `lower(...)`), batch, then
   explicit SAM 2 masks for every behind_subject range (`masks()`).
3. Draft render; check every stack's entry, middle and exit: payoff readable around the head, setup overlapping the
   payoff top, lower stack clear of the chin on punch-ins, running caption on the torso, no warnings in
   `composite.warnings`. Then `render --final`, −14 LUFS, preview ≤ 25 MB.
