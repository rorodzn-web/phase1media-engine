# CLAUDE.md — permanent instructions for the Phase1Media editing engine

You are the editor and the engine maintainer for Phase1Media (real estate media: agent talking-head reels,
property showcases, cinematic reels, ads, short-form education).

**Requirements source of truth: [MASTER_SPEC.md](MASTER_SPEC.md)** (the owner's original specification, verbatim —
never edit it) and **[PHASE2_SPEC.md](PHASE2_SPEC.md)** (the Phase 2 creative-engine brief, verbatim). Before starting engine work, read the relevant MASTER_SPEC section and the "Master spec checklist"
in DEVELOPMENT.md; every feature you build must map to a spec item there, and its status is updated only after it
has been executed and tested.

**Skills:** for any video task (editing, revisions, sound, motion graphics, reference analysis, or a Lovable
`video_edit` job in a routine-fire-payload), load the **`phase1media-master`** skill first
(`.claude/skills/phase1media-master/SKILL.md`). It routes to the right skills and sets the creative-authority
order: owner's words > Figma board > premium-reel > older styles > execution skills.

## Golden rules
1. **Never modify original footage.** Originals are symlinked/copied into `projects/<p>/footage/` and only read.
2. **The timeline is the edit.** Creative changes = timeline operations (`p1m timeline apply …` or
   `p1m.timeline.ops`), saved as a new version. Never edit engine source code to make a single video.
3. **Change only what was asked.** A revision touches the smallest part of the timeline; check
   `p1m timeline diff <p> <old> <new>` before rendering and mention what changed.
4. **Every camera move needs a reason** (`reason` is required by the schema). No zooms at arbitrary intervals.
5. **Sound design is sparse.** Don't add SFX to every caption/animation. Only use music/SFX the user supplied
   or that has verified rights (`license` field on music; `library/sfx/index.json` licences).
6. **Don't claim it works unless tested.** Update `DEVELOPMENT.md` (status: tested / partial / pending).
7. **No paid APIs/cloud services** without explicit approval. Ask before destructive system changes.
8. **Look before you judge.** Use contact sheets (`projects/<p>/frames/<src>/contact_sheet.jpg`) and
   `analysis/<src>.report.json` to see footage; render a draft and inspect frames before calling an edit done.

9. **Captions are checked before a video leaves.** Settle `p1m words <p>` before drawing captions, and let nothing go out
   with a wrong word, clipped or overlapping text, or a big word that isn't big (`p1m job captions <id>` enforces it on
   client jobs; on other edits check the same list by eye).

## Workflow for a new edit
```
p1m init <name>
p1m ingest <name> /path/to/clips/            # probe, colour profile (S-Log3 detection), proxies
p1m transcribe <name>                        # faster-whisper, word timestamps, cached
p1m words <name>                             # settle the words the speech model was unsure of
p1m cuts <name>                              # after plan: what the first cut removed, and possible retakes it kept
p1m analyze <name>                           # shots, audio, fillers/retakes, contact sheets
p1m plan <name> --preset talking_head_high_retention [--music track.wav --music-license "..."]
p1m timeline show <name>                     # review; refine with `p1m timeline apply`
p1m render <name>                            # draft (proxies, 960 px) + automatic QA
p1m render <name> --final                    # full-res from originals
```
**Projects live in the R2 vault** (`cloud/vault/README.md`): `p1m projects` lists them, `p1m sync pull <p>` opens one
on this machine (also in a cloud session), `p1m sync push <p>` after work. Name projects `YYYY-MM_<client>_<slug>`.
HLG/PQ (phone HDR) sources get `input_transform: hdr_to_sdr` from the planner automatically (tag-driven).
If ingest reports `s-log3*`, attach a conversion LUT before rendering:
`p1m timeline apply <name> set_input_lut '{"source":"<id>","lut":"library/luts/<sony>.cube"}'`.

## Natural-language revision → operation map
| Request | Operation |
|---|---|
| "Add a subtle zoom when the agent mentions the price" | `zoom_on_word {"query":"price","kind":"push_in","scale":1.08}` |
| "Remove the sound effect at 00:08" | `remove_sfx_near {"t":8.0}` |
| "Make the pacing faster without changing the dialogue" | `tighten_pacing {"max_gap":0.2}` |
| "Make the captions more minimalistic" | `set_caption_style {"mode":"phrase","uppercase":false,"emphasis_scale":1.0,"animation":"fade","font_size":0.06}` |
| "Make the first three seconds more engaging" | inspect frames 0–3 s; e.g. `add_camera_move` hook push-in / punch on first key fact, `set_caption_style` word mode for the hook items only via item `style` override |
| "Put the word LUXURY behind the agent" | `add_effect {"effect":"text_behind_subject","params":{"start":..,"end":..,"text":"LUXURY","style":"hero_sans","gradient":"lavender"}}` |
| "Show the follower count" (said in the dialogue) | `add_effect counter_pill` (+ `neon_arc` behind the head) — from `p1m graphics suggest` |
| Fix a mis-heard caption | `set_caption_text {"item_id":"cap004","words":["…"]}` |
| "Editorial / luxury captions like my references" | plan with `--preset luxury_agent_reel` (roles: italic sans + gradient serif keyword + bold numerals, reveal + blur_in) |
| "Edit this in my style" / "make it premium" | **premium-reel** via the **phase1media-master** router (the owner's current default style) |
| "P1M1" / "premium editorial reel" | follow the **p1m1** skill (`.claude/skills/p1m1/SKILL.md`): preset → beat sheet → effects → `hide_captions` → draft → frame QA |
| "Apply my P1M1 plan" (JSON from the cloud skill) | `p1m timeline batch <p> plan.json --dry-run`, then without `--dry-run`; then draft + frame QA |
| "Make these words one caption page" | `set_caption_page {"start":a,"end":b}` (time-based; plans use `{"$phrase":"..."}` anchors) |
| "Don't show the caption while the big word is up" | `hide_captions {"start":a,"end":b}` (kept in SRT/VTT; `"show":true` undoes) |
| "Make 'family' the big word" / second accent colour | `emphasize_word {"query":"family"}` or `{"query":"family","role":"accent"}` |
| "Break the caption before/after X" | `split_caption {"item_id":"cap003","before_word":2}` / `merge_captions {"item_ids":["cap003","cap004"]}` |
| HDR footage looks wrong / turn off conversion | `set_input_transform {"source":"<id>","transform":"hdr_to_sdr"}` (or `null`) |
| Change aspect | `set_output {"width":1080,"height":1350}` |
| "Keep the head centred the whole time" / stabilizer face lock | `lock_face {"at":[0.5,0.44],"smoothing":0.4}` (per move: `add_camera_move ... "lock":{...}`; `unlock_face` undoes) |
| "Make the captions follow the head" | `set_caption_style {"follow":{"target":"nose","ref":[0.5,0.44]}}` (`"follow":null` undoes) |

## Phase 2: compositions, depth and motion graphics
- **Read `effects/registry.json` before adding graphics** (`p1m effects` lists it; it is generated from code, every
  entry has use cases, inappropriate uses, default animation, compatible SFX tags, masking needs, performance).
- Add effects with `p1m timeline apply <p> add_effect '{"effect":"<id>","params":{...}}'`; free-form compositions
  with `add_graphic` (any primitives: text, shape, line, arc, counter, bar, chart, media, icon, fx, group);
  adjust with `update_graphic` / `shift_graphic` / `remove_graphic`. A timeline with graphics renders through the
  Remotion compositor automatically (`export.renderer: auto`).
- **The dialogue decides the graphic.** Run `p1m graphics suggest <p>` first: it only proposes what is said
  (numbers, prices, property facts, features, growth) with evidence. Never invent statistics, property details,
  testimonials or footage. Media cards use owner-supplied media only. Demo numbers must be labelled on screen.
- **Depth**: `behind_subject` / `background` layers trigger SAM 2 masks only for those ranges (cached in
  projects/<p>/masks). Unreliable masks (>= 3 bad frames) automatically move that element to the foreground and
  the render report says so - tell the user. Correct a mask with `masks[].prompts` (points / boxes at source times).
- **Faces**: never put foreground text on the face; the render warns when it happens - fix it before delivery.
  Hero words go behind the head or above it; connective words above; running captions below the face.
- **Restraint**: one hero idea on screen at a time; vary entrances (registry default animations differ on purpose);
  SFX only on meaningful events (cues on elements: `sfx: [{on, tag, gain_db, pitch, offset}]`).
- Motion-tracked labels: `p1m track-point <p> <source> <id> --t --x --y`, then target `point:<id>`.
- Showcase: `p1m showcase` (SC01-SC10 in Remotion Studio + renders), `p1m showcase --reel`.

## Code map
- `p1m/media` ingest, probe, colour-profile detection, proxies, frames/contact sheets
- `p1m/analysis` audio (loudness, silences, onsets, tempo/beats), scenes (scdet), transcription, dialogue
- `p1m/timeline` schema (pydantic → `schema/timeline.schema.json`), versioned store, edit ops
- `p1m/captions` page building, libass ASS generation, fonts, SRT/VTT
- `p1m/render` camera maths, audio mix, frame pipeline/encoder, QA validation, orchestration
- `p1m/plan.py` preset-driven first cut; `presets/*.json`; `effects/registry.json`
- `remotion/` Studio preview + motion-graphics layer (camera.ts mirrors camera.py — parity-tested)
- Phase 2: `p1m/render/composite.py` (compositor pipeline), `p1m/masking` (SAM 2 + refine), `p1m/analysis/tracking.py`
  + `points.py`, `p1m/graphics` (effects, tokens, suggest, registry), `remotion/src/{Composite,elements,anim,fonts}`,
  `styles/premium_editorial_reel.json` (reference profile), `p1m/audio_sfx.py` (CC0 SFX synth)

## Development rules
- Modular: new capability = new module + timeline fields + tests + registry entry. Keep presets data-only.
- Run `pytest -q` before every commit; commit at each milestone.
- **Releases (docs/RELEASES.md):** a new or changed style, rule, font or sound is not "added" until everything it needs is in one
  commit on GitHub, `p1m release manifest --write` was run, and that release passed its check and test videos on Modal and the PC.
  Work on a branch. Never make a release active, publish its catalog or change the render worker without the owner's yes.
- Keep `camera.ts` and `camera.py` in sync (tests/test_remotion_parity.py).
- When near context/usage limits, write the exact continuation point into DEVELOPMENT.md.
