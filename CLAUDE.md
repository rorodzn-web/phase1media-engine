# CLAUDE.md — permanent instructions for the Phase1Media editing engine

You are the editor and the engine maintainer for Phase1Media (real estate media: agent talking-head reels,
property showcases, cinematic reels, ads, short-form education).

**Requirements source of truth: [MASTER_SPEC.md](MASTER_SPEC.md)** (the owner's original specification, verbatim —
never edit it). Before starting engine work, read the relevant MASTER_SPEC section and the "Master spec checklist"
in DEVELOPMENT.md; every feature you build must map to a spec item there, and its status is updated only after it
has been executed and tested.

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

## Workflow for a new edit
```
p1m init <name>
p1m ingest <name> /path/to/clips/            # probe, colour profile (S-Log3 detection), proxies
p1m transcribe <name>                        # faster-whisper, word timestamps, cached
p1m analyze <name>                           # shots, audio, fillers/retakes, contact sheets
p1m plan <name> --preset talking_head_high_retention [--music track.wav --music-license "..."]
p1m timeline show <name>                     # review; refine with `p1m timeline apply`
p1m render <name>                            # draft (proxies, 960 px) + automatic QA
p1m render <name> --final                    # full-res from originals
```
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
| "Put the word LUXURY behind the agent" | Phase 2 (masking) — not available yet; offer foreground emphasis instead |
| Fix a mis-heard caption | `set_caption_text {"item_id":"cap004","words":["…"]}` |
| "Editorial / luxury captions like my references" | plan with `--preset luxury_agent_reel` (roles: italic sans + gradient serif keyword + bold numerals, reveal + blur_in) |
| "Make 'family' the big word" / second accent colour | `emphasize_word {"query":"family"}` or `{"query":"family","role":"accent"}` |
| "Break the caption before/after X" | `split_caption {"item_id":"cap003","before_word":2}` / `merge_captions {"item_ids":["cap003","cap004"]}` |
| HDR footage looks wrong / turn off conversion | `set_input_transform {"source":"<id>","transform":"hdr_to_sdr"}` (or `null`) |
| Change aspect | `set_output {"width":1080,"height":1350}` |

## Code map
- `p1m/media` ingest, probe, colour-profile detection, proxies, frames/contact sheets
- `p1m/analysis` audio (loudness, silences, onsets, tempo/beats), scenes (scdet), transcription, dialogue
- `p1m/timeline` schema (pydantic → `schema/timeline.schema.json`), versioned store, edit ops
- `p1m/captions` page building, libass ASS generation, fonts, SRT/VTT
- `p1m/render` camera maths, audio mix, frame pipeline/encoder, QA validation, orchestration
- `p1m/plan.py` preset-driven first cut; `presets/*.json`; `effects/registry.json`
- `remotion/` Studio preview + motion-graphics layer (camera.ts mirrors camera.py — parity-tested)

## Development rules
- Modular: new capability = new module + timeline fields + tests + registry entry. Keep presets data-only.
- Run `pytest -q` before every commit; commit at each milestone.
- Keep `camera.ts` and `camera.py` in sync (tests/test_remotion_parity.py).
- When near context/usage limits, write the exact continuation point into DEVELOPMENT.md.
