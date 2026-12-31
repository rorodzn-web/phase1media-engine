---
name: glass
description: Glass, a caption and graphics style measured frame by frame from an owner-picked reel (Dd76h-2RpSv, 2026-12-31). See-through glass words that recolour the picture and change colour with what is said (green for money and good news, red for bad news, aqua and blue or the brand's colours for the rest), thin and bold white words tucked around them, quick lines that run one word at a time, and glowing glass hologram graphics (gift, house, camera, calendar with the date, cash burst, route, growth chart, comment button) that come up on the spoken word that names them, in the free space next to the person. Its own soft sounds. Always flat, never tilted. Use when the owner says "Glass", "the hologram style", "hologram graphics", "the glass captions", or a job's caption options have placement glass.
---

# Glass

Authority: owner's words > this skill > premium-reel defaults. Golden rules in `CLAUDE.md` always apply.
Owner's brief (2026-12-31): recreate the reel 1:1, "including the hologram graphics so the future edits can get a graphic
created based on the spoken word and based on where it fits best"; "I especially like the sounds with the captions"; "I do
not like the tilted/perspective captions".

- Source: https://www.instagram.com/reel/Dd76h-2RpSv/ (40.6 s, 29.97 fps). Copy the technique only, never the wording,
  offer or branding. Measured values: `references/measurements.md`. The rebuild of the reel's own captions and the
  side-by-side video stay on the studio PC (`projects/glass-1to1/`, gitignored).

## 1. The look
| Part | Rule |
|---|---|
| **Font** | `P1M Everyword`, big words 600, letters 5 % closer than normal. The client's font choice does not apply |
| **Big word** | one per group, up to 84 % of the frame wide, as spoken, see-through and recoloured by the picture behind it |
| **Colour = meaning** | green or lime: money, numbers with $ or %, good news. Red: mistakes, problems, loss. Everything else aqua, blue, cyan in turn, or the brand's colours (`brand_colors`). Two groups on screen together get two colours |
| **White words** | connecting words thin (400), words that carry something bold (600), side by side in one line; top left before the big word, lower right after it |
| **In** | a whole block flies in at once, its words 1 to 2 frames apart, in place after 6 frames. Both groups from the left, or the upper from the top and the lower from the bottom |
| **Out** | all together: blink, whip left or right, whip up, shrink, fade |
| **One word at a time** | now and then a plain connecting line runs as single white words on the chest: hard cuts, or flying through from left to right. At most every 4th block, never on a line with a number, a payoff or a hologram |
| **Flat** | never tilted, never in perspective, never the corner "genie" exit (it bends the words) |

## 2. Hologram graphics
`p1m/graphics/hologram.py` reads the spoken words and proposes a graphic for the ones that name something:
- **61 glass objects** (`hologram.names()`): camera, phone, house, key, dollar, gift, calendar (shows the day that is said),
  clock, trophy, shield, belt, certificate, tooth, car, food, and so on. **Light graphics**: `cash` (notes fly out from
  behind the head), `confetti`, `route` (arc between two places), `growth` (rising chart), `pill` (the button for
  "comment GUIDE").
- **Which:** the clearest word wins, one at a time, at least 2.4 s apart, never the same one twice.
- **Where:** `recipes/glass.py free_space` tries the largest size first and takes the spot nearest the face that is clear of
  the captions and almost clear of the person's real outline. The captions of that line stay on the chest so the space next
  to the head is free. No room, or too short a line: no hologram, and the recipe says so in its notes.
- It stands behind the person, faces them, switches on out of a blur, flickers a little, floats, and fades.
- **By hand** (`beats.extra`): `"holograms": [{"word": 9, "name": "gift"}, {"word": 30, "kind": "cash"}]`, optional `label`,
  `tone` (ice, green, red, gold), `until`, `x`, `y`, `w`. `[]` = none. `"single": [4]` picks the one-word blocks,
  `"colors": {"12": "red"}` one word's colour, `"blocks"` the grouping (as in Every Word).
- A hologram shows what is said. Never add one for something the speaker didn't mention, never an invented number.
- A thing that isn't in the list: add a model in `remotion/src/holo/models.ts` and its words in `hologram.py` (same name in
  both; a test compares them). Never a still picture or a downloaded icon.

## 2b. Moving light behind a word
The reel has it once, on "real estate" in the first line. The letters themselves throw soft rays; the light rises from below
the words to just past their line, so the rays swing down until they lie flat. **Never a lens flare or a streak** (owner,
2026-12-31: a flare is wrong, and an earlier ray effect of ours was too strong). `props.everyword.rays`:
`{"from": [x, y], "to": [x, y], "strength": 1}`, the light's place in frame fractions: about 0.08 of the height below the
word, ending 0.02 above its middle, near the middle of the line. Strength 1 is the reel's own; don't go above it. The
light takes the word's colour. **Every Glass edit opens with it** (owner, 2026-12-31): the recipe puts it on the first big
word. By hand: `beats.extra` `"rays": [word indexes]`, `[]` = none. Not on later words unless asked. Close under a face it
comes from above, so it never washes over the face; big letters on a dark picture get less of it.
**Close shots:** two groups that don't both fit under the chin take turns, or become one when the first is too quick to read.
A word never shows more than about 0.6 s before it is said.

## 3. Sounds
Owner likes the reel's caption sounds. `sound_rules.GLASS`: our own CC0 synths, matched to the reel band by band.
`word` a soft round whoomp as a group lands · `flutter` when a block is thrown out sideways · `conveyor` under words that fly
past · `rise` or `air` up to a cut or a payoff, rarely · `chime` very soft, on every third block · `holo` when a graphic switches on.
No Every Word clicks or Page 2 whooshes here. **Music: one constant level, no ducking** (owner's rule for all styles).

## 4. Build
Caption options: `{"placement": "glass"}` with captions `custom`, optional `"brand_colors": ["#1877F2"]`.
```python
from p1m.recipes import make_plan
make_plan("<project>", {"style": "talking_head", "captions": "custom", "effects": ["subtle_zoom"],
          "caption_options": {"placement": "glass"}}, beats=beats)
```
Then `p1m timeline batch <p> <plan>`, `p1m render <p>`, and look at the frames.

## 5. Check before it goes out
1. Every spoken word is there, spelled right (`p1m words` first); `p1m job captions` passes.
2. Each hologram matches what is being said at that moment. A word with two meanings ("book a call", "key point") can pick
   the wrong thing: replace or drop it by hand.
3. No hologram on the face, on the captions or cut by the frame; a big word behind the head can still be read.
4. The meaning colours are right in context: "no more stress" is good news although "stress" is red.
5. White words readable on bright clothes.
