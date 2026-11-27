# Premium Reel → p1m engine mapping

Engine: this repo (`phase1media-engine`) (read its `CLAUDE.md` first). Express every technique as a timeline
op saved as a new version. Never edit engine code for a single video. Check `p1m effects` /
`effects/registry.json` for current params. The snippets below were written against the registry and
schema as of 2026-11-26, so **dry-run before rendering** (`p1m timeline batch <p> plan.json --dry-run`).

Element fields (schema `Element`): `type` (text | shape | line | arc | counter | bar | chart | media | icon | fx |
group), `start`, `end`, `layer` (background | behind_subject | foreground | overlay), `x`, `y`, `anchor`, `width`,
`height`, `scale`, `rotation`, `rotate_x`, `rotate_y`, `perspective`, `opacity`, `track`, `quad` (four-corner
pin: `{corners, targets, smoothing}`), `props`, `style`,
`enter`/`exit` (Motion: `preset`, `duration`, `delay`, `easing`, `unit` element|word|char|line, `stagger`,
`distance`, `blur`, `motion_blur`), `idle`, `keyframes`, `sfx`, `children`, `reason` (required).
Motion presets: none, fade, rise, drop, slide_left, slide_right, scale, pop, blur, wipe_left/right/up/down,
mask_reveal, typewriter, draw, grow, stretch, swing, flip, zoom_through. Easings include out_cubic, out_expo,
out_back, spring_soft, silk, snap, overshoot.
**Blend modes:** any element `style.blend` maps to CSS `mix-blend-mode` (`difference`, `soft-light`, `screen`,
`overlay`…), so the board's Difference effect is `"style": {"blend": "difference"}`.

## Technique → op
| Premium Reel technique | Engine |
|---|---|
| Micro / running captions | caption track: `set_caption_style {"mode":"word" or "phrase","max_words":3,"font_family":"Inter","font_weight":300,"position_y":0.52,"animation":"blur_in"}` (bold white League Spartan in mode A) |
| Hero word behind the head | `add_effect text_behind_subject {text, style, gradient/color, size, y, front:[support lines], front_position}` |
| Hook lockup (If / you're / a / videographer) | `add_graphic` text with `props.spans` (per-span font/size/colour/gradient/dx/dy/break), `enter.unit:"word"` + stagger matching word onsets, hero span on `behind_subject` when it crosses the head; or `add_effect editorial_stack` |
| Hide captions while a hero lockup carries the words | `hide_captions {start,end}` |
| Emphasis colour on a caption word | `emphasize_word {"query":"…","role":"accent"}` |
| Light-streak reveal | `fx light_sweep` or a thin `shape` (pill, height ≈0.004, accent glow) scaling `width` 0→0.7 over 6–8 f, then the word with `enter {"preset":"blur","blur":18,"duration":0.25}` |
| Difference "CONTRAST" word | text element `style.blend:"difference"`, white fill, over a split background shape |
| Neon pill listicle (ring → dot → capsule → label) | `add_effect neon_pill_list {end, items:[{text, start, x, y}]}` — one pill per item, `start` = the item's word, all pills leave together at `end` with the reverse build (see example) |
| Glass iOS notification (one per tip) | `add_effect glass_notification {start, end, name, body, avatar}` — body = the creator's own words; `avatar` = owner media (an initial tile if omitted); `layer:"behind_subject"` + `y≈0.2` puts the card behind the hair like V9 |
| Countdown timer on a laptop / phone screen | `add_effect countdown_screen {start, end, seconds, corners, targets, hold}` — see example; only when the speaker promises a time |
| Scan-line hologram ghost | `add_effect hologram_ghost {start, end, src, x, y, w, h}` — `src` = owner cut-out (transparent PNG / matted clip), layer `background` (default) or `behind_subject`; `start` on the pronoun, `end` at the clause end (mosaic build 0.33 s in, block disintegration 0.33 s out); `track` to world-lock it |
| Checklist / step cards / tree | group of `shape` (rounded) + `icon` (check) + text; active item via `keyframes` (scale 1.04, glow up) |
| Counter | `add_effect counter_pill` or `counter` primitive `props {from,to,duration:1.0,prefix,suffix,separator}` |
| Big % / stat | `add_effect percentage` (behind subject, neon) / `stat_card` / `stat_bar` (hand-anchored bar: set x/y near the hand, `enter grow`) |
| Bar chart | `add_effect bar_chart` / `chart` primitive with `stagger` |
| 3D carousel / floating cards | `add_effect card_stack` / `floating_card` / `parallax_cards` (owner media only) |
| Testimonial / DM pop-up | `add_effect glass_notification` (frosted) or a group: rounded white `shape` + avatar `media` + text, `enter pop` 0.25 s, beside the head |
| Photo wall behind the speaker | `add_effect background_wall` + `flash` at its start |
| Punch-in on hero word | `zoom_on_word {"query":"…","kind":"punch_in","scale":1.15}` (reason required) |
| Flash / whip transition | `add_effect flash`; whip = camera keyframes with motion blur, or a `fx` flash + cut |
| SFX on an element | `sfx: [{"on":"enter","tag":"pop","gain_db":-20}]` (library/sfx, CC0) |

## Example: neon pill listicle ("Marketing Plan" / "Strategy", framing the subject)
```json
{"op": "add_effect", "why": "the two parts of the plan as neon pills, cleared together on 'come in'",
 "args": {"effect": "neon_pill_list", "params": {
   "end": {"$phrase": "when they come in", "edge": "end"},
   "items": [
     {"text": "Marketing Plan", "start": {"$phrase": "marketing plan", "edge": "start"}, "x": 0.24, "y": 0.39},
     {"text": "Strategy", "start": {"$phrase": "strategy", "edge": "start"}, "x": 0.76, "y": 0.58}]}}}
```
Defaults match the board/V9 spec (fill #080808, 2.5 px #FF35BE border, #D600FF glow, white Inter 700 label,
`build` 0.5 s); override `border`, `glow`, `height`, `label_size`, `font_family`. The label lands ≈0.33 s after
`start`, so start each item on its word (or up to 0.3 s before it, like V9, if the label must land on the word).
A step-level `"sfx"` only attaches to the first pill; add per-pill `pop` cues with `update_graphic` on
`<inst>_pill1`, `<inst>_pill2`….

## Example: countdown timer pinned to the laptop screen (tracked)
```
p1m track-point <p> <source> scr_tl --t 4.2 --x 0.04 --y 0.63    # repeat for scr_tr, scr_br, scr_bl
```
```json
{"op": "add_effect", "why": "the 'under 30 seconds' promise becomes a visible timer on her laptop",
 "args": {"effect": "countdown_screen", "params": {
   "start": {"$phrase": "in under 30 seconds", "edge": "start"}, "end": {"$phrase": "save this", "edge": "end"},
   "seconds": 30, "hold": 0.4,
   "corners": [[0.04, 0.63], [0.37, 0.64], [0.37, 0.79], [0.04, 0.78]],
   "targets": ["point:scr_tl", "point:scr_tr", "point:scr_br", "point:scr_bl"]}}}
```
`corners` (TL, TR, BR, BL; output-normalised) set the screen proportions and are the fallback where a corner
track has no data; `targets` follow the screen through punch-ins. The digits show ceil(remaining) and reach
00:00 at `start + hold + seconds` — make that land on the CTA. Optional `sublabel` (e.g. "00:00").

## Example: audience-first hook lockup
```json
{"op": "add_graphic", "why": "hook: name the audience",
 "args": {"element": {
   "type": "text", "start": {"$phrase": "if you're", "edge": "start"}, "end": {"$phrase": "stop", "edge": "start"},
   "x": 0.5, "y": 0.30, "layer": "behind_subject", "reason": "audience-first hook lockup",
   "props": {"align": "center", "line_height": 0.9, "spans": [
     {"text": "If", "font": "League Spartan", "weight": 800, "size": 0.035, "color": "#FFFFFF", "break": true},
     {"text": "you're", "font": "League Spartan", "weight": 900, "size": 0.085, "gradient": ["#FF7835", "#FFA500"], "break": true},
     {"text": "a", "font": "League Spartan", "weight": 800, "size": 0.035, "color": "#FFFFFF", "dx": 0.12}
   ]},
   "enter": {"preset": "blur", "unit": "word", "stagger": 0.18, "duration": 0.22, "blur": 16, "easing": "out_cubic"}}}}
```
Put the audience keyword ("videographer") in a second element on the `foreground` layer at y ≈ 0.58 with
the Electric gradient (#00A8FF→#00E5FF), `glow {"color":"#00E5FF","blur":18}`, entering with the
light-streak reveal on its spoken onset. Then hide the caption track for the hook window.
