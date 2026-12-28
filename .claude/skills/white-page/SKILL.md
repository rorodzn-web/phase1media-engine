---
name: white-page
description: White Page style, a caption, page-cut and caption-animation style measured frame by frame from an owner-picked talking-head reel (2026-12-16). Small white Helvetica Bold captions, 1-3 words, each entering a different way in a fixed cycle (pop, left, top, right, pop, below) with a quick blur; emphasis words alone in Palatino bold italic; key phrases cut away to a full-screen off-white page that wipes up from the bottom, with a small grey spaced-out label and heavy black Inter capitals that rise out of a hidden line, the payoff word slamming in from large and blurred; hard punch-in cuts; a 4-frame negative flash at the start. No colour grade (that is the separate style slate-night). Use when the owner says "White Page", "white page cuts", "the Ridge reel captions", or asks for white pages with big black words. Not Gold Page (textured paper, gold words behind the head).
---

# White Page

Authority: owner's words > this skill > premium-reel defaults. Golden rules in `CLAUDE.md` always apply.
Owner's brief (2026-12-16): "Create the caption styles, page cuts, caption animations, almost a 1:1 replica. Not the
color grade though, make that a separate style." So **never add a grade here**; the grade is `slate-night`, only when asked.

- Source: https://www.instagram.com/p/DgvrvehgLng/ (99.8 s, 23.976 fps). Copy the technique only, never the creator's
  wording, logo, offer or screens.
- Every measured value: `references/measurements.md`. All tokens live in `build/white_page.py`; don't retype them.
- Test renders: `projects/white-page-test` (EyeFly clip), `projects/white-page-1to1` (the reel's words at the reel's
  times, for frame-by-frame comparison).

## 1. The look
| Part | Rule |
|---|---|
| **Captions** | 1-3 words, as spoken (no capitals for effect, commas dropped, full stops kept). Helvetica Bold, white, soft shadow, centred, baseline at 66.8 % of the height, on the chest |
| Caption size | by length: up to 7 characters 11.5 % of the width, 8-10 10.1 %, 11-14 8.9 %, 15+ 8 % |
| **Entrances** | strict cycle of six: pop, from left, from top, from right, pop, from below. 0.2 s, about 5 % overshoot, blur that clears in 2-3 frames. **No exits**: the next caption replaces it at once |
| **Emphasis word** | alone on screen, Palatino bold italic, shrinks from 1.4x out of a blur. About one every 15 s, on a word that carries feeling or proof, never on a page word |
| **Page** | off-white, soft darker edges. Wipes up from the bottom in 3-4 frames with a feathered edge |
| Page label | the lead-in words: Inter 600 capitals, grey #53544F, wide spacing that tightens as it fades in |
| Page lines | Inter 800 capitals, black, tight spacing, at most 87 % of the width. Every word rises out of a hidden line on its own onset |
| Page payoff | a single last word after a label or a smaller line: 1.45x and blurred, slams to size in 0.18 s |
| Page motion | the type grows 2.2 % per second; leaves by fading, blurring and growing over 3 frames |
| **Camera** | hard cuts between 1.0x and about 1.2x on new phrases, every 2-4 s. No smooth zooms, no whips |
| **Opening** | 3 normal frames, 4 negative frames, then the first caption |

## 2. Choosing the beats (the creative part)
- **Pages** carry the claim, the number, the pain or the offer, in the speaker's own words. The reel has 9 in 100 s:
  one every 6-12 s, 1-2 s each, and usually one in the first 4 s. Never two in a row without the speaker between them.
- Split a page as **label = lead-in, lines = the point**: "selling / PRETTY VIDEOS.", "show me / YOUR NUMBERS.".
  Keep lines to about 12 characters; longer lines shrink to fit and lose the punch. Two lines is normal.
- Payoff slams happen by themselves with a label + one word ("IT'S / FREE.") or a small line + one word
  ("THEY'RE GOING TO / CUT"). Force it with `"slam": true / false`.
- Numbers: `line_text` writes "$10–12K" for "ten to twelve thousand". Only what was said, never invented.
- `below` puts the small label under the number ("$10–12K / a month").
- Pages also hide jump cuts: prefer phrases that sit on one (`"until"` 0.13 s after the cut keeps the page up through it).
- **Several takes:** list the take changes in `"cuts"` and put a zoom change on each one (a decimal number = a time).
- **Speaker far from the camera** (waist or full-length shot): start tighter, e.g. `[0.0, 1.13]` with punches at 1.36, so
  the captions stay on the chest instead of running onto the background.
- Change the zoom under a page (a time while the page is up), never in the 0.2 s after it leaves.

## 3. Build
```powershell
p1m init <p>; p1m ingest <p> <clip>; p1m transcribe <p>; p1m analyze <p>; p1m plan <p>
.venv\Scripts\python.exe .claude\skills\white-page\build\base.py <p>                  # 1080x1920, hides stock captions
.venv\Scripts\python.exe .claude\skills\white-page\build\white_page.py <p> --words    # word numbers
.venv\Scripts\python.exe .claude\skills\white-page\build\white_page.py <p> projects\<p>\beats.json
p1m timeline batch <p> projects\<p>\plan.json; p1m render <p>
```
`beats.json` is documented at the top of `white_page.py`; `build/example_beats.json` is the EyeFly test. To rebuild,
save the base version again as the newest one first (the plan adds to whatever is there).
**Captions only:** leave out `pages`, set `"opening_flash": false, "punches": []`.

## 4. Sound
The owner's sound rules, not the reel's: deep tap on each caption, one Page 2 whoosh per page, the two in turn (`p1m/sound_rules.py`).
`--no-sound` turns both off.

## 5. Check before delivering
- Captions never touch the chin on the tight shots (move `face` y down to the chin, or lower `punch`).
- No caption runs under a page; wrong breaks are fixed with `groups`, casing with `text`.
- Every page word appears as it is heard, and the last page is readable for at least 0.4 s.
- Footage where the chest is bright: check the white captions still read.

## 6. Limits
- **Fonts:** Helvetica and Palatino are commercial fonts installed on the studio PC (`library/fonts/custom`, not in the
  public repo). Elsewhere the builder says so and falls back to Inter 700 and DM Serif Display Italic.
- **Split screen not built:** the reel also has a section with the speaker in a card and tilted screens above. It is
  measured in `references/measurements.md`; `swiss-split` has the card with the head breaking out as a starting point.
- Not in the HQ Editor's style list yet.
- Used on: `projects/img5842-gold` (holiday gift certificate promo, 3 takes; `build/make_white_page.py`).
