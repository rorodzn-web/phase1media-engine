---
name: every-word
description: Every Word, a caption style measured frame by frame from an owner-picked reel (DhVen0MRmFy, 2026-12-27). Every spoken word is on screen - small white connecting words tucked against one big rounded word in the brand's colour, which recolours the picture behind it (light over dark, deep over bright). Word groups sit behind the head at face height and in front on the chest, slide in together from one side with motion blur, keep drifting, and whip, suck or flicker out together, with their own whooshes and glass dings. Use when the owner says "Every Word", "every spoken word as a caption", "the Christmas captions reel", "the viral captions style", or a job's caption options have placement every_word.
---

# Every Word

Authority: owner's words > this skill > premium-reel defaults. Golden rules in `CLAUDE.md` always apply.
Owner's brief (2026-12-27): a 1:1 copy of the reel's captions (font style, size, placement around the subject, animations,
transitions, movement, effects, blend, sounds), **not its colours**: those come from the client's brand. Every spoken word is
a caption: simple words white, important words in colour.

- Source: https://www.instagram.com/p/DhVen0MRmFy/ (14.8 s, 29.97 fps). Copy the technique only, never the wording or offer.
- Measured values: `references/measurements.md`. The rebuild of the reel's own captions and the side-by-side
  video stay on the studio PC (`projects/every-word-1to1/`, gitignored): they hold the creator's wording.

## 1. The look
| Part | Rule |
|---|---|
| **Font** | `P1M Everyword` 800 (some white runs 700), letters 7 % closer than normal. Cut from Montserrat with its round alternates by `scripts/make_everyword_font.py` (OFL). The reel's own font isn't one we have; this is the closest match. The client's font choice does not apply to this style |
| **Big word** | one per group, up to 84 % of the frame wide, as spoken (no forced capitals), brand colour |
| **White words** | about a third of the big word's size; before it: tucked on its top left, feet on the small letters, in front where tall letters collide, standing on top of capitals and numbers; after it: over its bottom right. **Never hidden behind the head, hair or a cap**: the layout cuts the person's real outline out of still frames first. A word in the way moves beside the head, else its group rises, else the group gets up to a quarter smaller, else that word alone goes in front of the hat or hair (never of the face) |
| **Layers** | first group behind the head with the capitals at face height; second group in front, on the chest. A close-up face moves the first group up so only its feet are hidden; when the face fills the frame (no room above it), both groups go in front, stacked on the chest |
| **Colour** | one brand colour becomes a light tone (over dark picture) and a deep tone (over bright picture); the letters are a window that recolours the footage. Two or three brand colours take turns. Owner (2026-12-27): every colour must visibly blend between its two tones like the blue; bright orange runs from golden yellow to strong orange (automatic) |
| **On screen** | quick words come in a touch early: a big word is up at least 0.5 s, the white word before it 0.6 s |
| **In** | all words of a block from the same side, 4 frames apart, fast then easing for their whole life, blurred by their own speed. They never stand still. A small word near the edge it comes from travels a shorter way, so the frame never cuts it |
| **Out** | all together: whip sideways (7 frames), sucked into the lower right corner (3 frames), or a flicker. Rotates in the reel's order |
| **Hook** | the first big word catches a sweep of light once and swings from +7 to -7 degrees while it is up |
| **Tilt** | every other big word swings 3 degrees each way over its life, direction in turn. Owner's choice (2026-12-27) over the reel, where they stay straight. White words never tilt and always sit in front |

## 2. Sounds
Owner (2026-12-27, after a real edit): **the 00:08 iPhone click on every white caption** (`owner/tap_deep_01`, −11 dB: 8 over the usual subtle level, which this louder style hides) and
**both Page 2 whooshes on some of the big words**, in turn and at uneven distances (`sound_rules.every_word_big`, −10 dB) so it
never gets repetitive. The other big words keep the soft whoosh. Without the owner's files: a CC0 tap and the soft whoosh.
The rest is its own set:
`sound_rules.EVERY_WORD`, our own CC0 synths matched to the reel band by band: soft deep whoosh on every big word, longer whoosh on a
sideways exit, airy suck on the corner exit, tiny crackle on the flicker. No dings: payoff words always get one of the Page 2 whooshes (owner, 2026-12-27).

**Music: one constant level, no ducking** (owner, 2026-12-27: no music "going up and down constantly around the words").
After adding a track: `p1m timeline apply <p> update_music '{"music_id":"<id>","steady":true}'`. The recipe does it for a
track that is already there, and `p1m job captions` stops a client edit where the music still ducks. Set the level so the
voice stays clearly on top; for reference, the holiday promo has the music 4.5 dB under the voice.

## 3. Build
Caption options (HQ sends the same): `{"placement": "every_word", "brand_colors": ["#1877F2", "#F5A524"]}` with captions `custom`.
```python
from p1m.recipes import make_plan
make_plan("<project>", {"style": "talking_head", "captions": "custom", "effects": ["subtle_zoom"],
          "caption_options": {"placement": "every_word", "brand_colors": ["#1877F2"]}}, beats=beats)
```
Then `p1m timeline batch <p> <plan>`, `p1m render <p>`, and look at the frames.
- **Choose the big words.** `beats.heroes` words always win their group, and accented ones ring. Without beats the longest
  meaningful word is taken. For full control: `beats.extra.blocks = [[{"pre": [0], "big": [1], "post": [2, 3]}, …], …]`.
- One block = one thought of 1 to 2 seconds. Never across a cut.
- `p1m job captions` knows the tucked overlaps are wanted; it still blocks clipped or too-short words, a word the frame edge
  cuts while it comes in, music that ducks and, after a render, every word the cutout hides (`hidden_words` in the render
  report). So run it again after the draft.
- `extra.chest_top` does nothing in this style.

## 4. Check before it goes out
1. Every spoken word is there, spelled right (`p1m words` first).
2. The big word behind the head can still be read; if not, put it in front in `blocks`, or choose a longer word.
3. Look at **every small white word** behind the head, not only the big ones, at the moment the head is highest and
   closest. The outline is only read on a graphics card: on a CPU host the layout falls back to the face tracker, which
   cuts through caps, so there this look matters most.
4. No front word on the face. White words readable on bright clothes (they get a stronger shadow by themselves).
5. The colour is the brand's, also over the brightest part of the picture.
