---
name: p1m1
description: P1M1 - the owner's "Premium Editorial Reel" style for Phase1Media real-estate / agent reels (editorial mixed-font typography, hero keyword behind the presenter, light running captions, spoken-number graphics, floating cards, restrained sound). Use when the user says "P1M1" (any case), asks for "my style", "the editorial / premium / luxury look", or wants a reel planned in this style. Produces a beat sheet and a P1M1 edit plan (JSON) that their Phase1Media editing PC applies with `p1m timeline batch`.
---

# P1M1 - Premium Editorial Reel (cloud edition)

This is the portable copy of the P1M1 skill. The full editing engine (`p1m`: transcription, SAM 2 masks, Remotion
rendering) runs only on the owner's Phase1Media editing PC. **Here you plan; the PC renders.**

- If `p1m` is available in this environment (`p1m --help` works), follow the full local skill in the repository
  (`.claude/skills/p1m1/SKILL.md`) instead of this file.
- Otherwise your deliverables are (1) a **beat sheet** for the user to read and (2) a **P1M1 plan file** they apply on
  the PC. Never claim anything was rendered or checked on frames.

## Inputs (ask for what is missing - never invent)
- The **words spoken** in the video: a transcript, captions file, or the script as delivered. Timings are optional
  (the plan anchors on phrases). If the user only uploads a video and you cannot transcribe it here, ask for the text.
- Rough framing: where the presenter's head is (most agent reels: head top-centre, y 0.25-0.40), anything on screen
  worth pointing at, whether they have listing photos/clips for cards (file names they will use on the PC).
- Any figure that becomes a graphic must be **said in the video** or supplied and confirmed by the user.

## Process
1. Read `references/style_profile.json` (measured from the owner's reference videos - keep "observed" vs "inferred").
2. Split the transcript into pages of one idea (~1.5-4 s of speech, ~4-10 words). Choose **one hero word** per key page
   (payoff noun/adjective, place or spoken number) - from the dialogue. Hook, 1-3 key beats and the payoff are usually
   enough for a 15-30 s reel; other pages are plain running captions.
3. Pick a treatment per hero page from the treatment table below; parameters and allowed values are in
   `references/effects.json` (every effect, its parameters, use cases and inappropriate uses) and
   `references/design_tokens.json` (style names, gradients, colours).
4. Write the beat sheet (table: page, words, hero word, treatment, why) and show it to the user.
5. Write the plan file (format below) and give it to the user as `<video>-p1m1-plan.json`.
6. Tell them how to apply it on the PC:
   `p1m plan <project> --preset luxury_agent_reel` (base cut + captions), then
   `p1m timeline batch <project> <video>-p1m1-plan.json --dry-run` (checks every phrase is found), then without
   `--dry-run`, then `p1m render <project>` and look at the frames (or ask Claude on the PC to run P1M1 QA).

## Plan file format (`p1m timeline batch`)
```json
{"name": "P1M1 plan - <video>", "style": "p1m1",
 "steps": [
  {"op": "set_caption_page", "why": "hook as one page",
   "args": {"start": {"$phrase": "what if", "edge": "start"}, "end": {"$phrase": "something", "edge": "start"}}},
  {"op": "add_effect", "why": "payoff: hero word behind the head",
   "args": {"effect": "text_behind_subject", "params": {
     "start": {"$phrase": "something that lasts", "edge": "start", "offset": -0.03},
     "end": {"$phrase": "lifetime", "edge": "end", "offset": 0.67},
     "text": "LIFETIME", "style": "hero_sans", "gradient": "lavender", "size": 0.28, "y": 0.26,
     "front": [{"text": "something that lasts a", "style": "light", "size": 0.05}],
     "reason": "payoff page: hero word behind the head"}}},
  {"op": "hide_captions", "why": "the hero page carries these words",
   "args": {"start": {"$phrase": "something", "edge": "start"}, "end": {"$phrase": "lifetime", "edge": "end", "offset": 0.7}}}
 ]}
```
- **Phrase anchors** `{"$phrase": "...", "edge": "start"|"end", "occurrence": 0, "offset": seconds}` resolve to the
  timeline time of those spoken words on the PC. Use 1-3 distinctive consecutive words, spelled as spoken (no
  punctuation needed); use `occurrence` (0-based) if the phrase repeats. Plain numbers are timeline seconds (only if
  the user gave you timings of the final cut).
- Ops usable from a plan: `add_effect {effect, params}`, `hide_captions {start, end}` (hidden on video, kept in
  SRT/VTT), `set_caption_page {start, end}` (make those words one caption page), `emphasize_word {query, role?}`,
  `zoom_on_word {query, kind:"push_in", scale:1.06-1.08}`, `set_caption_style {...}`, `add_graphic {element}`.
  Every effect needs a `reason`. Every camera move needs a reason (zoom_on_word adds one).
- A hero page should start 0-0.4 s before its hero word and hold ~1.5-3 s; hide the running captions it duplicates.
- No caption page shorter than ~0.6 s - merge short leftovers into the neighbouring page with `set_caption_page`.

{{section:The look in one paragraph}}

{{section:Treatment table (effect ids from `effects/registry.json`; params are tested defaults)}}

{{section:Placement and timing rules}}

{{section:Sound (restraint)}}
In a plan, put cues on the step that adds the graphic: `{"op": "add_effect", "args": {...}, "sfx": [{"on": "enter",
"tag": "impact", "gain_db": -14}]}` (`on`: enter / exit / seconds after the start as a string, e.g. "0.25").
Tags: whoosh, impact, pop, digital, shimmer, click, swipe.

## Honesty rules
- Never invent statistics, prices, property details, testimonials or footage. Demo numbers must be labelled.
- Effects marked `"status": "built"` in `references/effects.json` exist but have not been frame-verified yet - tell the
  user they need a closer look on the PC.
- You cannot see the final frames here: say "planned", not "done".
