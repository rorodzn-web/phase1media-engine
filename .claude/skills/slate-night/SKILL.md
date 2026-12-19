---
name: slate-night
description: Slate Night, a colour grade only, matched to the dark slate-teal look of an owner-picked talking-head reel (2026-12-16). Deep near-black shadows leaning slate teal, muted natural skin, capped highlights, quiet background. Builds a look LUT fitted to each project's own skin tones. Use when the owner says "Slate Night", "the dark teal grade", "the grade from the White Page reel", or asks for that moody dark office look. It changes colour only, never captions, cuts or sound, and combines with any caption style.
---

# Slate Night (colour grade only)

Authority: owner's words > this skill. Split off from `white-page` on the owner's request (2026-12-16: "Not the color grade
though, make that a separate style"). Source: https://www.instagram.com/p/DgvrvehgLng/.

## Targets (measured on 24 speaker frames of the reel)
| Part | Value (L*a*b*) |
|---|---|
| Blacks | L* 0.8-2, slightly teal (a* -1.2, b* -0.6) |
| Dark walls, shirt (L* 10-20) | a* -2.9, b* -2.5 |
| Skin | middle L* about 40-45, chroma about 15, hue 45 degrees |
| Brightest skin | L* about 65; almost nothing above 70 |
| Whole picture | half of it is darker than L* 8 |

## Use
```powershell
.venv\Scripts\python.exe .claude\skills\slate-night\build\make_lut.py <p> --preview check.jpg
p1m timeline apply <p> set_look_lut '{"lut":"<path it prints>"}'          # null removes it
```
- It measures the skin in the clip and bends the tones to the targets, so run it **per project**.
- Log or HDR footage: render an ungraded draft first and pass it with `--sample` (the LUT runs after the conversion).
- `--strength 0.6` = lighter version. `--background 0` leaves the background brighter. `--box` if the face isn't central.
- **Bright rooms** (white walls, windows, ceiling lights): add `--bright-room`. Without it pale skin, windows and white
  objects break into hard-edged patches. Start at `--strength 0.85`.
- **Project already has a white-balance LUT:** `--after <that .cube>` with a `--sample` rendered with it; a timeline holds
  one look LUT, so both are baked together.
- Pages, captions and graphics are not graded, only the footage.

## Check
- Look at the preview and 3-4 rendered frames: skin still looks alive (not grey or green), eyes readable, no blotches on
  plain walls, lips not grey.
- **Earlier owner feedback on dark grades (Gold Dusk):** don't darken the person as much as the background, keep skin warm.
  If they say it's too dark or dull, go to `--strength 0.7` first.
- Bright rooms don't turn into the reel's dark office: the reel was shot dark. Say so instead of crushing the picture.

Tested on the EyeFly clip (dark grey backdrop) and the holiday promo (bright yellow room, iPhone HDR, `--bright-room`).
