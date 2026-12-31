# DEVELOPMENT.md — status, decisions, known issues, continuation point

Requirements: [MASTER_SPEC.md](MASTER_SPEC.md) (owner's original spec, verbatim). The **Master spec checklist** below
is the authoritative status; the older "Phase 1 checklist" further down keeps the detailed test evidence.

Last update: 2026-11-24 (session 2, local Windows editing machine) — Phase 1 verified on real hardware,
GPU stack installed, Windows port fixed, render optimised, MASTER_SPEC restored and audited; session 3: first
real-footage test, HDR→SDR, editorial caption typography; session 4: Phase 2 creative engine (Remotion compositor,
SAM 2 depth, typography, motion graphics, showcase + reel, 4K). **107/107 tests passing** (`pytest -q`, ~2.5 min).

## Session 3 — first real-footage test (IMG_0088.mov, project `img0088-test`)
Owner's iPhone clip: HEVC 10-bit **HLG / BT.2020**, stored 1920x1080 with a −90° display matrix (portrait), 4.07 s,
one hook line. Owner supplied 4 reference stills (editorial serif keyword + italic sans + bold numerals, gradients).
Pipeline result: ingest/probe/rotation ✅, faster-whisper large-v3 12/12 words ✅, analysis ✅, plan ✅, render + QA ✅.
Found and fixed (all tested):
- **HDR footage rendered flat/grey-green** (no HLG→SDR conversion existed) → `sources.<id>.input_transform=hdr_to_sdr`,
  set by the planner only from HLG/PQ stream tags; libplacebo BT.2390 on the GPU (Vulkan), zscale+mobius CPU fallback.
  Compared hable / mobius / reinhard / BT.2390 on the clip: BT.2390 keeps the warm-white wall and skin natural.
- Ingest advised an **S-Log3 LUT for HLG** footage → corrected message.
- **Payoff cut on the last syllable** → `pacing.end_hold` (extends the last shot into real footage, keeps the final
  caption up).
- Caption engine (spec §5): typography **roles** (per-role font/weight/italic/colour/**gradient**/scale/case/outline/
  stacking), real italic faces, **stacked lines** with controllable spacing, **reveal** mode, **blur_in** animation,
  `end_page_on_emphasis`, ops `split_caption` / `merge_captions` / `emphasize_word(role=)` / `set_input_transform`.
  Gradients via libass `\clip` bands (render-tested: top red → bottom blue).
- Fonts: DM Serif Display (OFL) + Inter Display static instances (OFL, made by `scripts/make_inter_statics.py`).
- Preset `luxury_agent_reel` (caption-led; partial for spec §11.3 — no transitions/graphics/grade yet).
- Remotion preview mirrors roles/gradients/reveal/blur with libass-identical line metrics (font ascent/descent overrides);
  compared frame-by-frame with the engine render.
Edit: 11 timeline versions (`p1m timeline history img0088-test`); final `projects/img0088-test/exports/img0088-test_v0011_final.mp4`.
Not done (needs Phase 2): text **behind** the subject as in reference 1, the "6,000" pill counter and neon arc
(motion graphics), PiP B-roll cards (reference 3).

### Session 3b — reference video analysis
4 owner references (`Z:\Phase1Media-Editor\References`, 720x1280, 44-71 s) analysed → `styles/reference_style_v1.json`.
Bug found & fixed: **ingesting a folder registered nothing** (recursive `ingest()` + `project.meta` re-reading disk →
outer call saved a stale registry); test_ingest_folder_registers_every_file.
Key finding: references use a 3-tier caption system (hero keyword often BEHIND the presenter + connective lockup words
+ tiny running captions), page dissolves, and many motion-graphic devices — see the profile's gap list.

## Session 4 — Phase 2: creative compositor & motion graphics (PHASE2_SPEC.md)
Architecture (Phase 1 preserved): the engine renders a footage **plate** (decode, HDR/LUT, camera) + an **RGBA
subject layer** (SAM 2 matte warped with the same per-frame affine) + **tracked positions**; **Remotion
`P1MComposite`** composes plate → background → behind_subject → subject → foreground → captions → overlay; the
engine mixes audio (incl. graphics sound cues), muxes and runs the Phase 1 QA. Timelines without graphics still
render through the Phase 1 engine (libass), unchanged.

### Phase 2 acceptance (brief section → evidence)
| # | Brief item | Status | Evidence |
|---|---|---|---|
| 1 | Reference analysis → "Premium Editorial Reel" profile, observed vs inferred | ✅ | `styles/premium_editorial_reel.json`: typography, hierarchy, layering, masking, measured text colours (hue-filtered pixels), cut-on-beat (91 %/96 % vs 33 % chance on tours), grade Lab stats, timing (1-frame word sync), sound (music bed, cut transients) |
| 2 | Typography engine: mixed fonts/sizes/weights, serif/sans/italic, oversized, gradients, textures, tracking/line height, layered text, independent word positioning, char/word animation, multi-layer compositions | ✅ | `remotion/src/elements/Text.tsx` (+ style.ts); SC01, SC03, SC09; fit_width via measured fonts |
| 2 | Font library (10 requested families, OFL) + custom import + verified loading | ✅ | 13 families in `library/fonts/<family>/` with licences; `p1m fonts import`; Remotion cancels the render if any face fails `document.fonts.check`; libass static instances for variable fonts (width test vs libass for Montserrat 800, Bodoni 700, Inter 300) |
| 3 | Multilayer depth compositing, SAM 2, temporal consistency, edge refinement, feathering, manual correction, alignment through camera moves, RTX 3070 Ti, segment-only + cached | ✅ (manual correction 🔵) | see §6 table; test_subject_occludes_behind_subject_graphics; SC02/SC04/SC07 |
| 4 | Motion-graphics library as reusable components | ✅ / 🔵 / ❌ per item | §7 table: 32 effects + 11 primitives; split screen, CTA, logo animation, clip transitions, boundary outlines not built |
| 5 | Composition builder (position, scale, rotation, opacity, layer, anchor, perspective, colour, gradient, font, timing, easing, tracking target, fg/bg; nested; simultaneous) | ✅ | `Element` schema + `ElementView`; nested groups with own box; ops add_graphic/update_graphic; every effect is itself a composition of primitives |
| 6 | Context-aware graphics from the dialogue, never invented | ✅ | `p1m graphics suggest` (evidence + confidence + auto-safety, sequencing); tests: followers → counter + arc, price + beds/baths/sqft hand-off, % → percentage, no numbers → nothing, features → need a point track; IMG_0088 → "nothing to visualise" |
| 7 | Animation system: bezier, springs, accel/decel, anticipation, overshoot, stagger, follow-through, motion blur, coordinated in/out, deterministic | ✅ (motion blur 🔵) | `anim/easing.ts` (named beziers incl. anticipate/overshoot/silk, spring(d,s,m), bezier(...)), `anim/motion.ts` (21 presets, unit stagger, reverse-stagger exits); determinism test (two renders identical) |
| 8 | Event-based sound design (volume, pitch, timing, fades), licensed assets, restraint | ✅ | `element.sfx` cues; 13 CC0 sounds; SC10 placement +3 ms (waveform cross-correlation); registry lists compatible tags per effect |
| 9 | Effect registry with all fields, used by the editor, new effects available immediately | ✅ | generated `effects/registry.json` (70 entries); spec fields enforced by test; sync-with-code test; status `tested` only with `effects/verified.json` + preview |
| 10 | Showcase compositions in Remotion Studio (10) + inspected frames | ✅ | `p1m showcase` → Studio compositions SC01–SC10 + `projects/img0088-test/exports/showcase/*.mp4` (all QA PASSED) + stills; inspection notes in `effects/verified.json` |
| 10 | 30-second demonstration reel | 🟡 | `p1m showcase --reel`: 30 s technique reel (10 × 3 s, numbered labels, flash+whoosh cuts) → `exports/showcase/SC00-reel.mp4`, 30.000 s, QA PASSED (A/V diff 0 ms, −14.2 LUFS, −1.6 dBTP); frames inspected: labels sized from real font metrics (fit their glass pill, never leave the frame), placed in the safe area and moved to the bottom slot automatically when a segment's own text uses the top (SC02); flash peak 0.3 over 0.2 s. A *cohesive client-style* reel needs more owner footage (only one 4 s clip supplied) |
| 10 | Verify masking consistency, typography, timing, audio sync, safe zones, 4K | ✅ / 🟡 | masks 0 flagged after repair (SC02); typography stills; animation timing frame grids; audio sync +3 ms; safe zones: `safe_zone_issues` warns when a graphic enters the Reels/TikTok UI zones (tested) + face-overlap warning; 4K: SC02 (text behind subject) rendered at 2160×3840 from the HEVC original — QA PASSED (h264 yuv420p 30 fps, A/V diff 0 ms, −14.6 LUFS, −1.7 dBTP), 112 frames, prepare 104 s + Remotion 40 s on the 3070 Ti; crop inspected: hair strands occlude the gradient "LIFETIME" cleanly at 4K, no halo |

## Master spec checklist (audit of 2026-11-24 against MASTER_SPEC.md)
Legend: ✅ completed & verified (executed + automated test or inspected render) · 🔵 completed, **not yet verified**
(code exists, never run on real footage / that format) · 🟡 partially implemented · ❌ missing · 🔮 future requirement.
Section numbers = MASTER_SPEC sections. Update a row only after executing and testing the change.

**Summary:** Phase 1 scope is essentially complete and verified. Phases 2-3 are mostly missing. Biggest gaps vs the
spec: subject/face tracking (§2, §4, §5), masking & depth compositing (§6), the whole motion-graphics library (§7),
reference analysis (§3), colour grading (§9), and 5 of 7 presets (§11).

### §1 Technical architecture
| Requirement | Status | Evidence / gap |
|---|---|---|
| Remotion + React/TS for compositions | ✅ | `P1MComposite` is the creative compositor for every timeline with graphics (layers, typography, primitives, effects); showcase SC01–SC10 |
| Official Remotion agent skills | ✅ | 15 skills installed in `remotion/.agents/skills` (junctions in `remotion/.claude/skills`), v4.0.547 |
| Official Remotion Claude Code plugin | ❌ | Separate user-level install (Claude desktop: Customize → Plugins → "remotion", or `claude plugin install remotion@remotion`) — owner's choice |
| FFmpeg / FFprobe | ✅ | FFmpeg 9.1 full build; probe, proxies, decode, encode, libass, LUTs, loudness |
| Faster-Whisper word timestamps | ✅ | large-v3 fp16 CUDA, 30 s in 6.9 s |
| SAM 2 | ✅ | `p1m/masking` (segment-only, cached, refined, quality-flagged) — §6 |
| OpenCV / MediaPipe tracking | ✅ | Subject/face tracking with torchvision Keypoint R-CNN (GPU) instead of MediaPipe (one model gives person box + face keypoints); OpenCV LK point tracking |
| Scene detection (PySceneDetect or equivalent) | ✅ | FFmpeg `scdet` (documented decision); test_scene_cuts |
| JSON timeline + validated schema | ✅ | pydantic → `schema/timeline.schema.json`; test_schema_* |
| Inspect OS/GPU/VRAM/CPU/RAM/software/storage | ✅ | `p1m doctor` (verified on this PC incl. real NVENC/CUDA checks) |
| Local, open-source, no paid APIs | ✅ | Nothing paid or cloud-based in use |
| Licensing verified before install | 🟡 | README notes (Remotion, Whisper, FFmpeg, fonts, SFX). SAM 2 code + checkpoints Apache-2.0 (not yet in README). **Remotion is free only for companies ≤ 3 people — owner must confirm** |

### §2 Footage intelligence
| Requirement | Status | Evidence / gap |
|---|---|---|
| Resolution, fps, duration, codecs, colour space, audio streams | ✅ | test_probe_10bit |
| Word-level transcription | ✅ | GPU, verified on a real iPhone recording (IMG_0088: 12/12 words, conf ≥ 0.89) |
| Pauses, fillers, repeated takes, dialogue cut points | ✅ | test_dialogue_*; real Whisper fillers cut correctly; 🔵 retakes not yet on real speech |
| Detect subjects, faces, positions | ✅ | `p1m/analysis/tracking.py` (Keypoint R-CNN, GPU) in `p1m analyze`: person box + face (centre, radius) per sample; visualised on IMG_0088 (all correct) |
| Track subject movement | ✅ | interpolated + smoothed subject/face track; arbitrary feature points via `p1m track-point` (LK, forward-backward checked, < 1 % error vs known trajectory, occlusion flagged); per-frame nose path for the face-lock camera + captions that follow the head (`p1m facelock`, partial: one fixture) |
| Shot-change detection | ✅ | test_scene_cuts |
| Identify usable B-roll | ❌ | Shots are listed, but there's no usability scoring (sharpness, shake, exposure, content) |
| Audio levels, music beats, transients | ✅ | test_loudness, test_onsets_and_silence, beat grid ±25 ms |
| Timestamped contact sheets + extracted frames | ✅ | test_contact_sheet |
| Structured analysis reports | ✅ | `analysis/<src>.report.json` |
| Sony 4K | 🔵 | 4K HEVC 10-bit synthetic decoded/benchmarked; no real Sony file; no 4K final rendered |
| 10-bit | ✅ | 10-bit test media through the whole pipeline |
| S-Log3 | 🟡 | Sidecar-XML detection ✅; embedded-XML + luma heuristic 🔵 (never seen real Sony files) |
| Proxies linked to originals | ✅ | proxy duration == original; finals use originals |
| Never modify originals | ✅ | test_ingest_never_modifies_original… |

### §3 Reference video analysis
| Requirement | Status | Evidence / gap |
|---|---|---|
| Register local reference videos | 🟡 | `p1m ingest --reference` stores them under `references/`; **transcribe/analyze only run on `sources`** (workaround used 2026-11-24: ingest references as sources of an analysis project `ref-analysis`) |
| Analyse style, pacing, caption position/typography/animation, camera moves, transitions, front/behind text, SFX timing, music sync, grading, motion graphics, hook, hierarchy, B-roll, rhythm | 🟡 | First analysis of the owner's 4 references done by Claude with engine tools (transcripts, cut rate, wpm, timestamped frame grids, 1-frame entry/exit steps, occlusion crops). **No automated analyser**; audio/SFX/music sync not analysed yet |
| Saved, reusable style profile | ✅ / 🟡 | `styles/premium_editorial_reel.json` ("Premium Editorial Reel": typography, hierarchy, layering, masking, measured colours, cut-on-beat rates, grade stats, timing, sound) feeds the effect design tokens (`p1m/graphics/tokens.py`); not yet consumed automatically by the planner |
| Observed vs inferred separation | ✅ | Profile keeps `observed` vs `inferred` (e.g. typefaces are inferred matches, not identified) |
| Extract principles, don't copy | ❌ | Design rule to carry into the profile → preset mapping |

### §4 Camera movement and framing
| Requirement | Status | Evidence / gap |
|---|---|---|
| Push-ins, punch-ins, punch-outs, progressive zooms | ✅ | camera tests + showcase render |
| Keyframed camera movement | ✅ | `keyframes` move; showcase |
| Smooth easing + spring | ✅ | 7 easings, parity-tested with Remotion |
| Dynamic horizontal/vertical repositioning | 🟡 | Keyframe anchors + `reframe.focus` (manual); not driven by subject motion |
| Automatic vertical reframing | 🟡 | 16:9 → 9:16/4:5/1:1 works ✅, but focus is preset/manual, not automatic |
| Subject-centred zooms | 🟡 | Anchor is configurable but manual (preset default 0.5, 0.36) |
| Face-tracked framing | ❌ | Needs §2 tracking |
| Simulated handheld / controlled shake | ❌ | — |
| Motion blur | ❌ | — |
| Speed ramps | ❌ | Needs clip time-remapping in schema + audio handling |
| Freeze frames | ❌ | — |
| Zoom params: scale, duration, position, anchor, easing | ✅ | CameraMove fields |
| Zoom "intensity" | 🟡 | Preset `camera.intensity` only toggles moves on/off (plan.py); doesn't scale them |
| Prevent cropping faces / key elements | ❌ | Border-free clamping ✅, but no face awareness until tracking |
| Purposeful moves only | ✅ | `reason` required; purposeless zooms rejected; test_plan_is_purposeful |

### §5 Advanced captions
| Requirement | Status | Evidence / gap |
|---|---|---|
| Word-by-word, phrase, active-word highlight, karaoke | ✅ | test_ass_generation_modes; showcase |
| Oversized emphasis words | ✅ | emphasis scale + font + colour |
| Pop-in | ✅ | |
| Scale and bounce | 🟡 | Pop has a fixed overshoot; no configurable bounce/scale animation |
| Kinetic typography | ✅ | Compositor text: per word/char/line staggered motion presets, independent dx/dy/rotate per span, weight/tracking morph (SC09) |
| Sliding and rotating text | ✅ | motion presets slide_left/right, swing, flip, per-span rotate (compositor) |
| Blur-to-focus | ✅ | `animation=blur_in` (whole line, or per word in reveal mode); test_captions_typo; real-footage render |
| Text reveals | ✅ | `mode=reveal` (words appear as spoken, fixed layout); test_reveal_mode_steps_blur_and_bands |
| Variable font sizes within a sentence | ✅ | per-word `scale`, per-role `scale` |
| Multiple fonts, weights and colours in a phrase | ✅ | Typography roles (font, weight, italic, colour per role/word); real italic faces; test_roles_resolve… |
| Outlines, shadows, backgrounds | ✅ | Outline can now be switched off per role |
| Gradients | ✅ | Per-role vertical gradients (libass clip bands); test_gradient_renders_top_to_bottom_in_libass |
| Custom fonts | ✅ | `library/fonts`, libass-accurate metrics (test_fonts) |
| Manual positioning + timing overrides | ✅ | `position`, `shift_caption`, `set_caption_text` |
| Accurate sync with speech | ✅ | Word timestamps follow cuts; verified on real speech (IMG_0088, reveal mode) |
| Safe zones (Reels/TikTok/Shorts) | ✅ | Approximate UI regions; tested inside rect |
| Avoid covering faces (subject tracking) | 🟡 | Compositor warns when foreground text sits on the tracked face (screen space, through the camera); `text_behind_subject` puts connective words above the face. Automatic re-placement of libass running captions not done yet |
| Custom-designed feel | 🟡 | Editorial style built from owner's references and tested on real footage; awaiting owner review |

### §6 Subject masking and depth compositing
| Requirement | Status | Evidence / gap |
|---|---|---|
| Layer stack: footage → background → behind_subject → subject → foreground → captions → overlay | ✅ | Remotion `P1MComposite`; test_subject_occludes_behind_subject_graphics (pixel-level); showcase SC02/SC04/SC05/SC07 |
| Person segmentation | ✅ | SAM 2.1 large/base_plus (`p1m/masking`), auto-prompted from the subject tracker; IoU > 0.9 vs analytic geometry (test); real footage IMG_0088 inspected at full res (hair) |
| Object segmentation | 🟡 | Same module with manual point/box prompts (`masks[].prompts`); not yet exercised on a real object |
| Temporal tracking, edge refinement, feathering, temporal smoothing, occlusion | ✅ | SAM 2 video propagation; neighbour blend (`refine.temporal`), guided-filter edge snap (r = 8 px @1080, measured), choke, feather; isolated bad frames repaired from agreeing neighbours |
| Manual correction (keyframes, points, boxes) | 🔵 | `MaskSpec.prompts` (points with labels, boxes, at any source time) feed SAM 2; covered by the synthetic test with a manual box+point; no real correction session yet |
| Cached masks; mask sequences | ✅ | `projects/<p>/masks/<source>/<key>/%05d.png` + meta.json (quality per frame), keyed by fingerprint+range+prompts+model; cache hit 4 ms |
| Only masks the segments that need depth | ✅ | `depth_intervals` → `mask_plan` (e.g. 1.35 s of a 3.4 s edit); test_mask_plan_covers_only_depth_ranges |
| Masks stay aligned through zooms/crops | ✅ | Mask warped with the SAME per-frame affine as the footage (FrameRenderer `with_info`); SC02 (push-in), SC08 (pan+zoom) inspected |
| Flag bad masks → foreground fallback | ✅ | per-frame quality (area, temporal IoU, edge softness vs clip median, prompt frames exempt); ≥ 3 consecutive bad frames → element moved to foreground + report warning; test_fallback_only_for_sustained_mask_failure |
| Text behind subject ("LUXURY behind the agent") | ✅ | effect `text_behind_subject`; SC02 on real footage (hair crossing the letters) |
| Transparent foreground video | 🟡 | Subject is an RGBA PNG sequence per job (consumed by Remotion); no standalone ProRes 4444 export yet |
| RTX 3070 Ti optimisation | ✅ | bf16 autocast, frames offloaded to RAM, large model 1.4 GB peak VRAM, ~4.3 fps at 1280 px incl. I/O |

### §7 Motion graphics & VFX library (Phase 2, session 4)
Built as Remotion primitives (text, shape, line, arc, counter, bar, chart, media, icon, fx, group) + 36 parameterised
effects in `p1m/graphics/effects.py`; every effect example validates (test). Status per spec item:
| Requirement | Status | Evidence / gap |
|---|---|---|
| Animated headlines / editorial typography | ✅ | `editorial_stack` — SC01 inspected |
| Lower thirds | 🔵 | `lower_third` built + schema-tested; not rendered in the showcase |
| Animated callouts, arrows/pointers | ✅ | `feature_callout` (dot, drawn leader, label), line `arrow` option — SC08 |
| Animated underlines | ✅ | `underline` — SC10 |
| Graphic shapes (rect/rounded/circle/pill/ring, glass, glow) | ✅ | shape primitive — SC05 pill, SC10 |
| Animated counters | ✅ | `counter_pill`, counter primitive — SC05 (mid-count frame 5,417 → 6,000) |
| Price displays / property feature overlays | 🔵 | `price_display`, `property_stats` built + suggestion-tested; not rendered |
| Animated location labels | 🔵 | `location_label` built; not rendered |
| Image and B-roll overlays, floating elements, PiP | ✅ / 🔵 | `floating_card`, `card_stack` ✅ SC06; `pip` 🔵 not rendered |
| Split screens | ❌ | no layout effect yet (achievable with two media primitives; add an effect) |
| Light flashes | ✅ | `flash` — reel cuts |
| Directional blur / motion blur | 🟡 | Motion presets `blur` + `motion_blur` (CameraMotionBlur, 6 samples) built; motion_blur not exercised in a render yet |
| Mask reveals | ✅ | `mask_reveal` / `wipe_*` presets (keyword_reveal SC10) |
| Swipe / match-cut / whip-pan transitions | ❌ | Only flash + whoosh cut accents; no clip-to-clip transition engine yet (needs multi-clip overlap in the timeline) |
| Custom logo animations | ❌ | needs the owner's logo files |
| Calls to action | ❌ | no CTA effect yet (text + shape primitives can build one) |
| Glow/bloom, animated gradients, glass, soft shadows | ✅ | arc glow SC04/SC05, glow_orb SC04, gradient textures SC03, glass cards (stat_card/pill) |
| Depth-based blur | 🔵 | `depth_blur` (backdrop-filter graded band) — SC07 |
| Perspective transforms, parallax, simulated 3D | ✅ | element rotate_x/rotate_y/perspective, `parallax_cards` — SC07 |
| Motion-tracked labels | ✅ | point tracks (LK, < 1 % error test) + face/subject tracks mapped through the camera — SC04, SC08 |
| Property boundary outlines (verified geometry) | ❌ | needs verified geometry input (survey/GIS + camera solve); not started |
| UI listicle: neon pills (Premium Reel, V9 / board) | ✅ | `neon_pill_list` ring → dot → capsule → label per spoken item, group reverse exit — SC11 (2026-11-26) |
| UI: glass iOS notification (Premium Reel, V9) | ✅ | `glass_notification` frosted pill banner, avatar + name + body, pop / drift / collapse — SC12, behind the hair via the matte |
| Scan-line hologram ghost (Premium Reel, V6) | ✅ | `hologram_ghost` (media `props.mosaic` pixel-block build/disintegration + `style.scanlines` mask) — SC13 |
| Countdown timer on a tracked screen (Premium Reel, V9) | ✅ | `countdown_screen` = counter `format: "mm:ss"`, `rounding: "ceil"` + depleting arc in a group pinned with the new `Element.quad` (4 point tracks, perspective warp) — SC14; quad maths parity-tested against OpenCV |
| Effect registry (definitions, params, preview, use cases, inappropriate uses, default animation, SFX, masking, performance) | ✅ | generated from code (`p1m effects --write`), spec fields enforced by test_every_entry_documents_the_spec_fields; status `tested` only with a verified preview |

### §8 Sound design
| Requirement | Status | Evidence / gap |
|---|---|---|
| Whooshes, pops, impacts/bass hits | 🟡 | One self-made CC0 asset each — library is a starter set |
| Clicks, transition, text-animation, camera-move sounds | 🟡 | Covered only by tags on those 3 assets |
| Risers, shimmer, digital, ticks, clicks, swipes | ✅ | 10 synthesised CC0 sounds (`p1m sfx-generate`, `p1m/audio_sfx.py`); 13 in the library |
| Event-based SFX on graphics (volume, pitch, timing, fades) | ✅ | `element.sfx` cues expanded at render; placement verified by waveform cross-correlation in SC10 (+3 ms = AAC priming) and by test_graphics_cues_are_mixed_on_time_with_pitch_and_fades |
| Ambient audio | ❌ | No ambience track type (music list could carry it, but isn't designed for it) |
| Background music | ✅ | trim, fades, gain |
| Beat-synchronised editing | ❌ | Beats detected ✅, but never used to place cuts or effects |
| Ducking under dialogue | ✅ | test_duck_envelope_depth |
| Dialogue normalisation | ✅ | |
| Audio fades | ✅ | Music fades + cut micro-fades |
| Noise reduction | ❌ | — (FFmpeg `afftdn`/`arnndn` available) |
| Peak limiting / clipping prevention | ✅ | QA: TP ≤ −1 dBTP |
| Searchable SFX library metadata | ✅ | `library/sfx/index.json`, `p1m sfx <tags>` |
| Assign SFX to timeline events | ✅ | add_sfx / remove_sfx_near |
| Auto-suggest SFX from visual + emotional context | 🟡 | Every registry effect lists compatible SFX tags (validated against the library); cues are added by the editor — no automatic emotional-context selection yet |
| Sparse sound design | ✅ | min_spacing in presets |
| Usage rights only | 🟡 | Library licences ✅; music `license` field exists **but isn't enforced** |

### §9 Colour grading
| Requirement | Status | Evidence / gap |
|---|---|---|
| 7 looks (natural/clean, luxury, warm cinematic, cool cinematic, bright & airy, high-contrast social, neutral talking-head) | ❌ | — |
| Exposure, contrast, highlights, shadows, saturation, WB, temperature, tint | ❌ | — |
| LUT application | 🟡 | Input LUT ✅ tested; look LUT 🔵 (applied at 100 %, no strength, no dedicated test) |
| Colour-managed S-Log3 conversion | 🟡 | Detection ✅ + user-supplied Sony LUT ✅; no built-in managed transform (FFmpeg build has OpenColorIO — candidate) |
| Colour-managed HDR (HLG/PQ) → SDR | ✅ | `input_transform=hdr_to_sdr` (libplacebo BT.2390 / zscale fallback), tag-driven only; real iPhone HLG clip + test_hdr_to_sdr_input_transform |
| Never auto-convert normalised footage | ✅ | LUTs only attach on explicit op |
| Natural skin tones / realistic property colours | ❌ | Needs grading + vectorscope-style QA |

### §10 Intelligent editing timeline
| Requirement | Status | Evidence / gap |
|---|---|---|
| Sources + ranges, cuts, captions, camera keyframes, music, SFX, export settings | ✅ | schema + tests |
| Dialogue segments | 🟡 | In analysis reports; the timeline only keeps the resulting clips (no explicit dialogue-segment track) |
| Subject masks, motion graphics | ✅ | `timeline.masks` (MaskSpec + prompts + refine), `timeline.graphics` (Element trees); ops add_effect / add_graphic / update_graphic / shift_graphic / remove_graphic |
| Transitions | ❌ | Only cut accents (flash + whoosh); no clip-overlap transition model yet |
| Colour grading | 🟡 | LUT fields only |
| Layer ordering | ✅ | element.layer (background / behind_subject / foreground / overlay) + z, rendered by the compositor |
| Edit via timeline, never engine code | ✅ | 21 ops + `p1m timeline apply` |
| Separate project + persistent versions | ✅ | test_store_versions_diff_revert |
| "Make the captions more minimalistic" / "subtle zoom on price" / "remove SFX at 00:08" / "faster pacing" | ✅ | Ops exist + tested |
| "Make the first three seconds more engaging" | 🟡 | Possible by composing ops (documented in CLAUDE.md); no hook analysis |
| "Put the word LUXURY behind the agent" | ❌ | Needs §6 |
| Change only relevant parts | ✅ | Structural diff, targeted ops |

### §11 Editing style presets
| Requirement | Status | Evidence / gap |
|---|---|---|
| 1 High-retention talking-head reel | ✅ | `talking_head_high_retention` |
| 6 Clean professional interview | ✅ | `clean_professional_interview` |
| 3 Luxury real estate agent reel | 🟡 | `luxury_agent_reel`: editorial captions, calm camera, end hold, restrained audio — tested on real footage; no transitions / motion graphics / grade yet |
| 2 Cinematic real estate showcase · 4 Educational short-form · 5 Modern commercial ad · 7 High-energy promo | ❌ | Several need §7 graphics/transitions and §9 grading to be meaningful |
| Preset defines typography, caption behaviour, pacing, camera intensity | ✅ | |
| Preset defines colour palette | 🟡 | Caption colours only |
| Preset defines transitions, motion-graphics style | ❌ | No engine support yet |
| Preset defines sound-design intensity | 🟡 | SFX gain/spacing/triggers |
| Reference analysis → new preset | ❌ | Needs §3 |
| Engine independent of presets | ✅ | Presets are data-only JSON |

### §12 Preview and export
| Requirement | Status | Evidence / gap |
|---|---|---|
| Remotion Studio preview | 🔵 | Composition renders and matches engine frames; the Studio UI itself not opened yet |
| Low-res drafts / full-res finals | ✅ | |
| Individual effect previews | ✅ | Phase 2: `p1m showcase` → one Remotion Studio composition per acceptance effect (SC01–SC10) + renders; registry `preview` stills in `effects/previews/` |
| 9:16, 4:5, 16:9 | ✅ | Rendered in tests (16:9 at 640×360) |
| 1:1 | 🔵 | Same code path, never rendered |
| 1080p | ✅ | |
| 4K | 🔵 | Not rendered yet (decode benchmarked) |
| Configurable fps | ✅ | 25 + 30 tested |
| H.264 MP4 | ✅ | |
| High-quality intermediate (ProRes 422 HQ) | 🔵 | Code path, never executed |
| Separate caption exports (SRT/VTT/ASS) | ✅ | |
| Auto QA: A/V sync, missing assets, blank frames, caption timing, clipping, encode errors | ✅ | test_validation_catches_bad_output, test_preflight… |

### §13 Local project management
| Requirement | Status | Evidence / gap |
|---|---|---|
| Directories: footage, references, proxies, frames, transcripts, masks, fonts, music, SFX, LUTs, presets, timelines, previews, exports | ✅ | project layout + `library/` |
| CLI: init, analyse, plan, render previews, export | ✅ | test_cli_full_workflow |
| CLI: generate masks | 🟡 | Masks are generated automatically by `p1m render` for the ranges that need them (cached); no standalone `p1m mask` command yet |
| Caching: transcription, analysis | ✅ | Cache keys include fingerprint + params |
| Caching: masking | ✅ | content-keyed mask cache (fingerprint + range + prompts + model); card media cache |
| Projects reachable from any machine (owner request 2026-12-12, extends §13) | 🟡 | `p1m sync push/pull/status`, `p1m projects` + R2 vault Worker (`cloud/vault`); tested against a folder backend and the Worker under miniflare (`tests/test_sync.py`); the owner's real Cloudflare deploy is pending |

### §14 Development requirements
| Requirement | Status | Evidence / gap |
|---|---|---|
| Modular architecture | ✅ | media / analysis / timeline / captions / render / plan modules |
| Phased, verified stages | ✅ | Phase 1 verified; Phase 4 performance work started early (render 2.2×) |
| Automated tests + sample compositions per major feature | ✅ | 100+ tests (Phase 1 + compositor, masking, tracking, fonts, sound, suggestions, registry); showcase compositions SC01–SC10 |
| Effect showcase video | ✅ / 🟡 | Phase 1 `p1m demo` showcase + Phase 2 showcase renders + 30 s technique reel; a client-style reel awaits more footage |
| Development checklist | ✅ | This section |
| DEVELOPMENT.md / CLAUDE.md maintained | ✅ | |
| Git checkpoints per milestone | ✅ | Repo initialised 2026-11-24 (branch `main`, baseline `9662d13`). Commit after every verified milestone. No remote configured |
| Continuation point documented | ✅ | Bottom of this file |

### §15 Final deliverables
| Deliverable | Status |
|---|---|
| Functional local engine | 🟡 Phase 1 scope |
| Source + config | ✅ |
| Reusable effect components | ✅ 32 motion-graphics effects + 11 primitives (Remotion) + Phase 1 camera/caption/audio/colour |
| Effect registry | ✅ |
| Validated timeline schema | ✅ |
| Working presets | 🟡 2 of 7 |
| Sample demonstration video | ✅ `p1m demo` (showcase + final) |
| Setup scripts | 🟡 setup.ps1 steps executed individually on this PC; not run end-to-end; setup.sh never run |
| README with exact usage | ✅ |
| Automated tests | ✅ |
| Custom Claude Code editing skill | ✅ `.claude/skills/phase1media-editor` |

### 🔮 Future requirements / open items
- **Web application integration** — the owner's note says the spec includes "future web application integration
  requirements", but **no such section is in MASTER_SPEC.md as provided**. Ask the owner for that text before designing
  anything web-facing. (Architecture already helps: a timeline-JSON core + CLI is easy to wrap in a local API later.)
- NVENC drafts once the NVIDIA driver is ≥ 610 (Phase 4).
- Real-footage validation pass (agent clip, Sony S-Log3, 4K) to turn 🔵 rows into ✅.
- Remotion company-licence check (owner).

### Proposed build order (respects spec phases; each step = module + timeline fields + tests + registry + showcase)
1. ~~Git baseline commit~~ done (`9662d13`). 2. Real-footage verification pass. 3. **Phase 2:** face/subject tracking →
auto reframe focus, face-safe zooms and captions → SAM 2 masking module + cache + `p1m mask` → layer compositing +
text-behind-subject (with foreground fallback) → motion-graphics track (Remotion components rendered as alpha overlays)
starting with headlines, lower thirds, price display, location label, CTA, then transitions → advanced caption
animations (bounce, slide/rotate, blur-to-focus, reveals, gradients, multi-weight). 4. **Phase 3:** colour grading
(controls + 7 looks + LUT strength) → sound design (risers/ambience assets, noise reduction, beat sync, SFX suggestion)
→ reference analysis + style profiles → remaining 5 presets. 5. **Phase 4:** handheld/shake/motion blur/speed
ramps/freeze frames can slot into Phase 2-3 as camera work; QA, performance, docs.

## Editing machine (session 2) — Windows 10 Pro 19045
i9-10850K (10C/20T) · RTX 3070 Ti 8 GB (driver 581.80) · 64 GB RAM · project on Z: (4 TB NVMe).
Installed: FFmpeg 9.1 gyan full build (winget Gyan.FFmpeg: libass, NVENC/NVDEC, zscale, lut3d), Git 2.56, Python 3.10.2
venv `.venv`, PyTorch 2.11.0+cu128, faster-whisper 1.2.1 / CTranslate2 4.9.1, SAM 2 1.0 (git, no `_C` extension),
Remotion 4.0.547 (pinned) + @remotion/fonts + local tsx. Models in `models/` (gitignored; `P1M_MODELS_DIR` overrides):
`models/whisper` (HF cache, large-v3), `models/sam2` (sam2.1 base_plus + large).

### Measured on this machine
| Task | Result |
|---|---|
| Final render 1080x1920, 12 s demo (720p sources) | 5.7 s (~2.1x realtime) |
| Decode+warp, 4K HEVC 10-bit → 1080x1920 | 34.6 fps → **76.4 fps** after visible-window crop + threaded pipe |
| libx264 medium CRF 18 encode 1080x1920 | ~186 fps (not a bottleneck) |
| faster-whisper large-v3 fp16 CUDA, 30 s speech | 6.9 s incl. model load; fillers kept |
| SAM 2.1 video, 90 frames 1080p, bf16, offload to RAM | large 6.2 fps / 1.4 GB VRAM · base_plus 10 fps / 0.8 GB |
| Remotion preview render 12 s @ 540x960 | 11.6 s |

### Session 2 fixes (all with tests)
- **Windows filtergraph paths**: `C:` drive letters broke `ass=`, `lut3d=file=`, `metadata=file=` → shared
  `util.ffmpeg_filter_path` (two-level escaping + quoting).
- **FFmpeg ≥7 colour tags**: `-color_trc/-color_primaries` were silently overridden by frame properties → exports lost
  BT.709 transfer/primaries tags. Now set on frames with `setparams` (`util.BT709_FRAME_TAGS`).
- `p1m doctor` on Windows (npm `.cmd` shim, CPU name, python), real NVENC session check, CUDA check, SAM 2 rec from measurements.
- **GPU DLLs**: CTranslate2 on Windows needs cuBLAS/cuDNN → `p1m/env/gpu.ensure_cuda_dlls()` reuses torch's bundled DLLs
  (no CUDA Toolkit install needed).
- **Numeric tokens**: Whisper splits "$1.2" into `$1` + `.2` (seen on real large-v3 output) → merged in `normalize`.
- **Captions keep numbers with units** ("$1.2 MILLION" never split across pages; `UNIT_WORDS`).
- **libass sizing**: libass uses OS/2 *win* metrics (verified by rendering); `text_width` used hhea (20-27 % off → captions
  over-shrunk) → `fonts.line_em`. Emphasis words now measured in their own font.
- **Engine bug**: `\fn<emphasis>` leaked to every following word on the line (libass tags persist) → explicit font reset.
- **Render perf**: decode only the camera's visible window (`video.visible_window`, crop in FFmpeg, offset folded into the
  affine) + background pipe reader with `readinto`. Drafts (bilinear) bit-exact; finals (bicubic) ≤1 LSB on <1 % of pixels
  (OpenCV fixed-point rounding) — tested.
- **Remotion**: TSX compiled + rendered for the first time. Fixed: fonts never loaded (Anton fell back to serif) → fonts
  published by `remotion-sync` and loaded via `@remotion/fonts`; sizes now use libass line metrics; caption fit/position
  exported from the engine's `_Layout` (single source of truth); emphasis scale reflows like `\fscx`; camera.ts gained
  `contain` mode (parity-tested). remotion-sync falls back to hard links without Developer Mode.

### Known on this machine
- **NVENC unusable until NVIDIA driver ≥ 610** (FFmpeg 9.1 needs NVENC API 13.1; driver 581.80 has 13.0). Detected by
  `p1m doctor`; nothing uses NVENC yet. NVDEC works but doesn't help (bottleneck was the pipe, now fixed).
- Ampere NVDEC can't decode H.264/HEVC **4:2:2** (Sony XAVC S-I / some XAVC HS) — keep CPU decode as default.
- Windows Developer Mode is off → no symlinks (ingest records original paths; HF cache uses copies).
- FFmpeg `drawtext` has no fontconfig config on Windows (not used by the engine).

## Build environment (where Phase 1 was developed)
Ubuntu 24.04 cloud workspace, 2 CPUs, 7.8 GB RAM, no GPU, FFmpeg 6.1.1 (libass, libx264, lut3d, zscale),
Python 3.13, Node 22. **No package-registry access**, so Remotion and faster-whisper could not be installed
or executed there. Everything marked ✅ ran in that environment. Run `scripts/setup.sh` on the editing
machine, then `p1m doctor` and `pytest -q` to confirm on your hardware.

Measured: final 1080x1920 render of the 6.3 s demo = 6.8 s wall time (~1x realtime on 2 CPUs, CPU-only);
draft 540x960 ≈ 2-3x realtime.

## Phase 1 checklist (detailed test evidence; legend here: ✅ tested · 🟡 partial/unverified · ⏳ pending)
| Area | Item | Status | Evidence |
|---|---|---|---|
| Environment | `p1m doctor`: OS, CPU, RAM, disk, GPU/VRAM (nvidia-smi / Apple / ROCm), tools, FFmpeg features, model recommendations | ✅ | test_env_media::test_doctor_reports_core_fields (GPU paths only exercised on GPU machines) |
| Environment | setup.sh / setup.ps1 | 🟡 | setup.ps1 rewritten from the session-2 install (each step executed by hand on Windows; the script as a whole not re-run from scratch). setup.sh not executed |
| Environment | GPU: CUDA torch, faster-whisper CUDA, SAM 2 CUDA | ✅ | session 2 measurements above |
| Project | project layout, slugged dirs, project.json registry | ✅ | test_cli_full_workflow |
| Ingest | ffprobe summary (res, fps, VFR flag, codec, profile, bit depth, colour tags, audio streams, timecode, rotation) | ✅ | test_probe_10bit |
| Ingest | originals never modified (symlink/copy, fingerprint+mtime checked) | ✅ | test_ingest_never_modifies_original… |
| Ingest | S-Log3 detection: Sony sidecar XML / embedded XML / HLG & PQ tags / luma heuristic (flag only) | ✅ sidecar, ✅ rec709 · 🟡 embedded XML & heuristic untested on real Sony files | test_sony_slog3_sidecar |
| Ingest | proxies (H.264 8-bit, same timing, 1 s GOP), cached | ✅ | proxy duration == original |
| Analysis | contact sheets with timecodes + frame index | ✅ | test_contact_sheet |
| Analysis | shot-change detection (FFmpeg scdet) → shot list | ✅ | test_scene_cuts |
| Analysis | loudness (LUFS/LRA/true peak), 100 ms levels, adaptive silences, onsets | ✅ | test_loudness, test_onsets_and_silence |
| Analysis | tempo + beat grid | ✅ | 120 BPM ±1.5, beats within 25 ms |
| Analysis | analysis caching | ✅ | CLI test asserts "cached" on 2nd run |
| Transcription | faster-whisper adapter (word timestamps, VAD, verbatim prompt for fillers, cache key = fingerprint+model+opts) | ✅ | large-v3 CUDA on TTS speech (offline Windows SAPI): exact text, "um"/"uh" kept and cut by plan. 🟡 not yet tried on a real agent recording |
| Transcription | import whisper / faster-whisper / WhisperX JSON | ✅ | test_transcript_normalize_and_import |
| Dialogue | pauses, fillers (high/low confidence), stutters, retakes (repeat + false start; last take wins), untranscribed voiced gaps, keep-ranges with non-overlapping pads | ✅ | test_dialogue_* |
| Timeline | pydantic schema + exported JSON Schema; cross-field validation (sources, ranges, overlapping camera moves, purposeless zooms rejected) | ✅ | test_schema_* |
| Timeline | versioned store: immutable versions, history, structural diff, revert-as-new-version | ✅ | test_store_versions_diff_revert |
| Timeline | ops: find words, zoom_on_word, add/remove camera, add/remove SFX, caption style/text/shift/emphasis, tighten_pacing (keeps every word, remaps events), trim/remove/insert clip, input LUT, reframe, output size | ✅ (insert_clip, trim_clip, set_music_gain, set_output exercised indirectly or not at all → 🟡) | test_timeline.py |
| Captions | page building (max words/chars, sentence & cut boundaries), emphasis detection, follows cuts | ✅ | test_caption_pages…, test_words_follow_the_cut |
| Captions | libass rendering: highlight / karaoke (\kf) / word / phrase, pop & fade, emphasis font/colour/scale, outline, shadow, box background, per-item overrides, manual position | ✅ | test_ass_generation_modes, showcase render inspected |
| Captions | platform safe zones (Reels/TikTok/Shorts, approximate) + shrink-to-fit | ✅ | positions asserted inside safe rect |
| Captions | SRT / VTT / ASS sidecar export | ✅ | render + CLI tests |
| Camera | push-in, punch-in, punch-out, progressive, keyframes (pan+zoom), 7 easings incl. spring | ✅ | camera tests + showcase render inspected |
| Camera | anchor-fixed zoom maths, border-free clamping, sub-pixel warps | ✅ | test_affine_* |
| Camera | vertical reframing 16:9 → 9:16 / 4:5 / 1:1 (cover/contain, focus point) | ✅ | 9:16 and 4:5 renders |
| Camera | planner: hook push-in, emphasis punch-ins (numbers first), jump-cut alternate framing — each with a reason | ✅ | test_plan_is_purposeful |
| Audio | dialogue bus: frame-aligned cuts, micro-fades, high-pass, loudness normalisation | ✅ | e2e render |
| Audio | music beds: trim, fades, gain, dialogue-driven ducking (exact depth) | ✅ | test_duck_envelope_depth |
| Audio | SFX events at timeline times; CC0 starter library with tag search | ✅ | e2e render, `p1m sfx` |
| Audio | master: loudness to target (−14 LUFS), true-peak limiting | ✅ | QA: −14.0 LUFS, TP ≤ −1 dBTP |
| Colour | correct BT.709 decode/encode matrices (no 601/709 shift); full/limited range | ✅ | test_colour_matrix_is_bt709 |
| Colour | per-source input LUT (log → 709) at decode | ✅ | test_final_render_other_aspects_and_lut |
| Colour | look LUT (timeline.color.lut) | 🟡 | same code path, no dedicated test; no strength control yet |
| Render | draft (proxies, ≤960 px, fast) and final (originals, full res, CRF 18) H.264 | ✅ | |
| Render | ProRes 422 HQ intermediate (`export.codec=prores`) | 🟡 | code path written, not tested |
| Render | 1080p ✅ / 4K 🟡 (same code; not rendered here for RAM/time) / configurable fps ✅ (25, 30 tested) | | |
| QA | preflight (missing assets, fonts, caption timing) + output checks (streams, resolution, fps, duration, A/V duration sync, decode errors, blank frames, loudness, clipping, caption timing) | ✅ | test_validation_catches_bad_output, test_preflight… |
| Preview | Remotion project (Studio composition: clips with camera transform, captions, music/SFX) + `p1m remotion-sync` | ✅ | tsc clean; `remotion render` of demo v4 compared frame-by-frame with engine draft (camera identical, captions match). Interactive `npm run studio` UI not opened |
| Presets | engine/preset separation; `talking_head_high_retention`, `clean_professional_interview` | ✅ | plan tests |
| Registry | effects/registry.json (params, use cases, limitations, status) consistent with schema | ✅ | test_registry |
| CLI | init, ingest, transcribe(--import), analyze, plan, timeline *, render, captions, validate, schema, presets, fonts, sfx, remotion-sync, demo | ✅ (transcribe with a real model 🟡) | test_cli_full_workflow |
| Demo | `p1m demo`: synthetic footage → plan → 2 NL revisions → draft, effect showcase, final | ✅ | |
| Skill | `.claude/skills/phase1media-editor/SKILL.md`, `CLAUDE.md` | ✅ written | |

## Pending phases
Superseded by the **Master spec checklist** (top of this file), which maps every MASTER_SPEC item to a status and
gives the proposed build order.

## Technical decisions
- **Timeline JSON is the only source of truth**; renderers are pluggable. Final render = FFmpeg + OpenCV
  (exact frame counts, 10-bit/log/LUT support, deterministic) rather than Remotion's browser pipeline, which
  struggles with 10-bit/4K/log decoding. Remotion is used for Studio preview and (Phase 2) motion graphics.
- Camera transforms are computed analytically per frame and applied with `cv2.warpAffine` (no crop-rounding jitter).
  Sources are pre-scaled in FFmpeg only as far as the clip's max zoom needs (quality + speed).
- Captions burned with libass (karaoke/animation tags, real font shaping). `font_size` = libass line height.
- Audio mixed in NumPy at 48 kHz for sample-accurate placement and exact duck depth; cut points snapped to the video
  frame grid so A/V cuts coincide.
- Scene detection via FFmpeg `scdet` instead of PySceneDetect (no extra dependency; equivalent for hard cuts).
- Whisper "verbatim" initial prompt to keep fillers; plus detection of voiced gaps the ASR dropped.
- Timeline ids are monotonic; replaced events get new ids so diffs show remove+add.

## Known issues / limitations
- Caption/zoom anchors use preset defaults (no face tracking until Phase 2) — check contact sheets.
- Safe zones are approximations of platform UI.
- `transcribe` uses the original's audio; very long files are transcribed whole (no chunking yet).
- Render is one decode→warp→encode pipeline per clip (threaded reader since session 2): ~2x realtime at 1080x1920 on
  the i9; 4K sources decode+warp at ~76 fps. Clips are still processed sequentially.
- Windows: symlinks need Developer Mode; otherwise ingest records the original path (still read-only).
- Fonts: libass picks fonts from `library/fonts` by family name; variable fonts may render at default weight —
  prefer static TTFs.

## Reusable style skill (2026-11-24)
**P1M1** (`.claude/skills/p1m1/SKILL.md`, renamed from premium-editorial-reel) packages the reference style as a repeatable recipe (preset →
beat sheet → treatment table with tested params → `hide_captions` → draft → frame QA) on top of
`styles/premium_editorial_reel.json`. New engine support: `CaptionItem.burn_in` (hidden on video, kept in SRT/VTT;
libass + Remotion), op `hide_captions`, `p1m timeline apply … @args.json`. Dry-run on `img0088-test` v13-v17:
draft QA PASSED, frames inspected (hero LIFETIME occluded, no duplicate caption); lesson folded into the skill:
no caption page < ~0.6 s. Tests: `tests/test_style_skill.py` (op, burn-in vs sidecar, @file args, skill references
only real effects/styles/gradients/ops).

### P1M1 cloud edition
`python scripts/build_cloud_skill.py` → `dist/p1m1-skill.zip` (upload as a personal skill in Claude). Template
`skills_cloud/p1m1/SKILL.md`; style sections are pulled from the local skill (one source of truth) + generated
references (style profile, graphics registry, design tokens, example plan). The cloud skill **plans only** (beat sheet +
plan JSON with `$phrase` anchors); the PC applies it with `p1m timeline batch` (new: `p1m/timeline/batch.py`,
all-or-nothing, `--dry-run`, step-level `sfx`) and the new time-based op `set_caption_page`. Verified: the example
plan applied to the base cut (v20 → v21) reproduces the hand-built v17 exactly (captions + graphics), draft QA PASSED.
Tests: `tests/test_batch_plan.py`. Rebuild the zip after changing the local skill, registry or tokens.

## Premium Reel effects (2026-11-26)
Four registry effects for the Premium Reel skill (`.claude/skills/premium-reel`), all `tested` (SC11-SC14 rendered,
frames inspected; `tests/test_premium_ui_effects.py`): `neon_pill_list`, `glass_notification`, `hologram_ghost`,
`countdown_screen`. New engine capabilities they needed (usable by any graphic):
- `Element.quad {corners, targets, smoothing}`: pins a box (width x height) onto four corners with a perspective
  `matrix3d` (`remotion/src/anim/quad.ts`). `targets` (e.g. `point:<id>` x4) are resolved per frame by the
  compositor as job tracks `<id>#q<i>` (`composite.track_specs`); static `corners` are the fallback. Top-level
  elements only (corners are output-frame coordinates).
- counter props `format: "mm:ss"` and `rounding: "ceil" | "floor" | "round"`.
- media `props.mosaic {in, out, cols, seed}` (seeded block reveal via clip-path + SVG pixelate filter),
  `props.position` (object-position), `style.scanlines {period, duty, line_duty, fade_bottom}` (CSS mask layers).
- Fix: groups only get `transform-style: preserve-3d` when something inside is 3D. Chrome drops
  `backdrop-filter` inside a 3D context, so glass inside flat groups (stat_card, property_stats, tracked_label, reel
  labels) was rendering unblurred; parallax / tilted cards keep their 3D context.
Known limits: quad tracking quality depends on the four corners (LK point tracks are lost under occlusion; pick
textured, unoccluded corners and check `lost_frames`); the hologram needs an owner-supplied matted cut-out
(the showcase derives one from the SC02 subject matte).

## Continuation point
Session 4 built and verified the Phase 2 compositor (see "Phase 2 acceptance"). Git on `main`, commit per milestone.
Next, in order:
1. **Owner footage needed**: 30-60 s of real agent footage + property B-roll → a cohesive client-style 30 s reel
   (the current reel is a technique reel built from one 4 s take), real property feature tracking, card/wall effects
   with the owner's work. Also still missing: the "future web application integration" section of the master spec.
2. Not built from the Phase 2 list: split screen, CTA, logo animation (needs logo files), clip-to-clip transitions
   (swipe / whip-pan / match cut — needs an overlap model in the timeline), property boundary outlines (needs verified
   geometry). Render-verify lower_third, location_label, price_display, property_stats, pip, stat_bar, bar_chart,
   stat_card, percentage, motion_blur (built + schema-tested only).
3. Face-aware placement of libass running captions (the compositor only warns today); `p1m mask` standalone command.
4. Phase 3: colour grading (7 looks), remaining presets, automatic reference analysis, SFX suggestion by context.
5. After the NVIDIA driver is ≥ 610: NVENC draft encoder (Phase 4 item), gated by `env.gpu.nvenc_available()`.
Perf notes: glass/backdrop-filter effects are the slowest Remotion layers (SC07 ~2x the others); SAM 2 large ~4.3 fps
incl. I/O at 1280 px; a 3.7 s 1080x1920 composite ~35-60 s end to end.

## Integration plan P1: licensed real SFX (2026-11-26)
Plan: `docs/INTEGRATION_PLAN.md` (owner-approved; repo audit of 17 sources, cloud architecture, phases P0-P8).
- New `p1m/sfx_source.py` + CLI `p1m sfx-source search|fetch|credits`:
  - Searches Openverse with `license=cc0,by`.
  - **Re-verifies the licence on each item's own landing page.** NC, ND, SA, mismatches and missing licences are
    refused, and nothing is written.
  - Downloads, stores a sha256 manifest per asset (`library/sfx/real/manifest/`) and upserts the index
    (tags, licence, attribution).
  - `--slice N` cuts single hits (onset-detected, best peak-to-tail) into short WAVs that inherit the parent's
    licence.
  - `credits` writes `library/sfx/CREDITS.md`.
- Library: 13 CC0 Freesound recordings, all verified (the landing pages show the CC0 deed). 4 tap sources were
  sliced into 22 taps, plus 5 chimes, 2 risers and 2 swooshes.
  - Measured: the Caitlin_100 iPhone taps are the closest to an iPhone keyboard click (~20 ms, ~5.2 kHz).
  - The Nifargov slices 04/06 contain the haptic motor and are kept out of the tap set.
- Tests: `tests/test_sfx_source.py` (licence gate, refusal path, manifest/index, credits, hit detection) and
  `test_real_recordings_have_verified_licence_and_intact_files`. `test_library_is_complete_licensed_and_subtle`
  now skips full source recordings, which are never cued directly. 113 pass (`-m "not slow"`).
- Owner audition: `scripts/sfx_audition.py` → `exports_sfx/SFX_AUDITION_real_recordings.mp4` (gitignored).
  **Status: partial** until the owner picks the tap and chime by ear. Then wire the picks into the V2 reel.

## Integration plan P0 (cloud) and a P3 precursor (2026-11-26)
- **Routine:** the Phase1Media-Editor routine (trig_01G2DVaPvnFrre1DmMDxZVss) now clones this repo. Its prompt,
  tools, connectors and environment are unchanged.
- **`scripts/setup_cloud.sh`:** the env setup for the CPU-only cloud. pytest was moved out so the setup stays
  short enough to cache.
- **`p1m bundle export|import` (`p1m/bundle.py`):** portable project bundles.
  - Footage originals become `footage/<file>`, engine paths become `${P1M_ENGINE}/…`, and backslash-relative
    paths are normalised.
  - Footage can be copied or re-encoded for transport. On import the footage is sha256-checked and re-probed.
  - Masks, renders and caches are rebuilt on the target.
  - `fixtures/hormozi-dialed/` (37 MB, private, third-party footage; see fixtures/README.md) is the acceptance
    edit.
- **`scripts/cloud_acceptance.sh`:** setup if needed, then tests, import, plan (`P1M_CHIME`), revert v3, batch
  and the final render. It writes `cloud_runs/<stamp>/` (report, timings, preview, QA frames).
  **Status: tested. PASS on run 20261127-0146** (branch `claude/cloud-acceptance-20261127-0146`).
  - Host: 4 CPU, 15 GB RAM, Ubuntu 24.04.
  - Setup: the env setup script took about 75 s (apt, CPU torch 2.15, sam2, the small checkpoint, npm,
    Chrome) and is cached afterwards.
  - Tests: 118 passed, 1 skipped.
  - Import, plan, revert and batch: about 2 s in total.
  - Final render: 1769 s, against 209 s on the PC (RTX 3070 Ti).
    - SAM 2 small masks on CPU: 1455 s (82 %, about 3 s per frame).
    - Remotion: 169 s.
  - Validation passed. Frames match the PC render (PSNR 41.5-42.5 dB at 1.6/12/21.2/29.5 s).
  - The 21 face-overlap warnings are the same as on the PC: the owner-approved front words across the chest.
  - Runs 1-3 failed in setup, on my script bugs (`grep -q` under pipefail; `process.exit(bool)` on Node ≥ 20)
    and on one missing allowed host (`download-r2.pytorch.org`, where download.pytorch.org redirects).
  - **Next (P3):** CPU masking dominates. Options, cheapest first:
    - Reuse PC masks in the cloud: bundle `--footage copy --with-masks`, plus an engine change so that a cached
      mask from a better model (large) satisfies a small-model request. Today the cache key includes the
      model.
    - `P1M_SAM2_CPU_MODEL=tiny`, or a lower mask resolution, for drafts.
    - A GPU burst, but only if the owner adds a free tier.
- **`p1m remux-audio <p> --base N` (`p1m/render/remux.py`):** sound-only revisions with no re-render.
  - It checks that the picture is identical (timeline minus audio, sfx cues and export audio keys), remixes the
    audio and stream-copies the video.
  - About 5.5 s for the 30 s V2 reel, against about 209 s for a full render. Validation passes.
  - Picture changes are refused. **Tested.**
- **`p1m sfx-source soften`:** makes a softer derivative of a riser or whoosh (band-limit, cosine ease-out ending
  on the hit, synthetic reverb tail) that inherits the source's licence entry.
  - `real/riser_rizzard_soft.wav` replaces the riser in V2, at −20 dB.
  - `real/glass_ding_counter_01.wav` is a single ding cut from the 10 s take.
- **Chime:** the owner is auditioning A–E (`exports_sfx/chime_audition/`, gitignored). **Status: partial** until
  they pick.
- Tests: `tests/test_bundle_remux.py` (bundle round trip, corrupt footage, picture diff, remux refusal, soften).
  119 pass.

## Integration plan P2: skills system (2026-11-27)
- **Skills live in the repo** (`.claude/skills/`) so the cloud routine sees them.
  - `premium-reel` and `phase1media-style` moved here from the PC workspace. That folder's `.claude/skills` is
    now a junction to this one.
  - Premium Reel's 7 per-reel findings were copied into `premium-reel/references/videos/`.
  - Machine-specific paths were made portable; PC-only sources are labelled as such.
- **Skills:**
  - `phase1media-master` is the router: creative-authority order, routing table, Lovable `editing_style`
    mapping, always-on rules.
  - New: `p1m-cloud-job` (Lovable job contract, read from the Editor app's code), `p1m-sound`, `p1m-motion`,
    `p1m-reference-analysis`.
  - `phase1media-editor` (= plan "p1m-engine-ops", name kept) was extended with batch, remux, bundle and cloud.
  - `CLAUDE.md` now points to the router.
  - "My style" triggers now go to premium-reel only; p1m1 and phase1media-style are by name or for property
    footage.
- **Recipe C as an effect:** `colorized_difference` (+ tokens `sunset_deep`, `electric_deep`, `kinetic_black`).
  **Tested:** `tests/test_colorized_difference.py` shows the same element stack as all 7 approved hand-built
  V2 words, so it renders the same.
- **Router acceptance:** a blind agent read only the router and the skill front matter and routed 8 sample
  requests. All 8 matched the expected skills (Lovable job, revision, sound tweak, reference breakdown,
  counter, P1M1, listing promo, trim/pacing). The 8 ambiguities it flagged were fixed: load vs authority
  order, references in jobs, mixed revisions, "my style" conflicts, the motion apply step, preference scope,
  promo routing, delivery target. **Tested.**
- `tests/test_skills.py` (33 checks) covers front matter, router coverage, no machine paths, every cited
  `p1m` command and effect existing, and every cited SFX file existing.
- **Cloud check (session cse_011Fp5zhQPHNu3h3a7NNcpnB, 2026-11-27): tested.**
  - All 9 skills load in the routine. CLAUDE.md led it to load phase1media-master first.
  - The router routed a Fast-Paced Social job with a reference, and a whoosh-level tweak, correctly.
  - Network: the Lovable callback host is reachable (app-level 403 on `/`). `*.supabase.co` was blocked by the
    environment's network policy. The owner added it the same day, and a re-check got through the proxy (502
    from the placeholder host, no longer a 403 policy block).
- **Not yet verified:** the `p1m-cloud-job` end-to-end flow with a real Lovable job (P7).
  - Moved to P4: CloudAI-X three.js docs (with the `@remotion/three` layer).

## Integration plan P3: caching and incremental render (2026-11-27)
- **Mask reuse** (`sam2_masks.find_reusable`):
  - With automatic prompts, a cached sequence of the same footage (fingerprint, fps, max_side) that covers the
    requested range, made by an equal or better model, is reused.
  - Old caches without a stored fingerprint are verified by recomputing their key. New metas store the
    fingerprint.
  - Verified on hormozi-dialed: all 4 of v34's depth ranges would be served from the PC's SAM 2 large cache
    for a cloud "small" request, which removes ~24 min of CPU masking when the bundle carries masks with
    `--footage copy`.
- **Plate cache** (`render/segcache.plate_key`, `composite._plate_pass`):
  - Plate video, subject RGBA frames, tracks and face positions live in `remotion/public/jobs/plate_<key>`.
    The key covers the picture side of the timeline, depth intervals, masks, tracked elements, analysis
    tracks, source fingerprints and the Python render code.
  - `prune_jobs` keeps the 4 most recent plates separately.
- **Segment cache** (`render/segcache.py` + `remotion/scripts/render-segments.mjs`):
  - 4 s fixed grid. Each key = global inputs (plate key, output, camera, fonts, caption style, Remotion code
    hash) + the elements and caption pages visible in that segment ± 3 frames.
  - Missing segments render in one Node process (one bundle, one browser). All segments are ffmpeg
    concat-copied. LRU cap 4 GB.
  - `P1M_SEGMENT_CACHE=0` gives the old monolithic path.
- **Acceptance (hormozi-dialed v34, PC): tested.**
  - Cold segmented final: 257 s (old path 209 s), validation PASSED.
  - **One-word caption change (`set_caption_text cap072`) → 30.4 s**: plate reused, 1 of 8 segments rendered.
  - **All 632 frames outside segment 384–479 are byte-identical** (framemd5).
  - Fidelity: the segmented frames match standalone `remotion still` renders (47.6 dB at frames 100/297).
    The previous monolithic v0034 export differs on 62 word-entrance frames (≈27–30 dB): a render-history
    effect in long continuous Remotion renders, which segments avoid.
- Tests: `tests/test_incremental_render.py` covers segment-key locality (caption change → its segment only),
  boundary/pad cases, global invalidation, job-id independence, plate-key scope and the mask reuse rules.
- **Not done:**
  - Cache persistence across cloud sessions (each routine run starts empty), so the cloud only benefits
    within a session or via bundles. That's P7 (job-state storage).
  - Bundle per render: ~30 s of cold overhead remains (one webpack bundle plus 8 renderMedia starts).

## Integration plan P4: light (2026-11-27)
- **Volumetric light rays: tested, owner-approved intensity.**
  - What it is: ProRays look, built after the owner's Pixel Film Studios ProRays reference. The plugin is Final
    Cut Pro only and can't run in the engine; we rebuilt the technique.
  - How it renders: `style.rays` on any element → `RaysView` in `remotion/src/elements/ElementView.tsx`. It
    draws 64 light-coloured copies scaled outward from a moving light origin (zoom blur of the glyphs), adds
    them up with `plus-lighter` inside 3 distance tiers (one blur each: sharp near, soft far), and
    screen-blends them. The copies reuse the element's own motion.
  - Op: `set_light_rays {"id": …}` with defaults in `graphics/tokens.LIGHT_RAYS`, locked at owner sign-off
    ("i think that intensity is perfect", flare-ref-test v7).
  - Performance went from ~4.8 s/frame (a filter per copy) to ~1.1 s/frame (one container) to ~2 s/frame
    (3 tiers, 64 copies, 2 rayed words): use rays on 1–3 hero words.
- **`anamorphic_flare` (registry vfx + fx renderer):** band + starburst measured from the "With Thanksgiving"
  reference (Video-32959 @ 39.3 s), five matching iterations. Working, but not the owner's pick; kept as an
  alternative.
- **Disk-safety fix:** see `p1m.cli.use_engine_tmp` and `render-segments.mjs`. Segment bundles had filled C:.
- **Light rays on V2:** v41, all 7 front words, `knockout` keeps recipe C colours. Delivered as
  `HORMOZI_DIALED_V2_light_rays.mp4`.
- **Transitions: tested.**
  - `Clip.transition` kinds: dissolve, flash, dip_black, whip_left, whip_right, zoom, glitch, light_leak.
  - Centred on the cut using handles, so the timeline, captions and dialogue never move.
  - Op: `set_transition`.
  - Regression: V2's 728 frames are pixel-identical to the previous renderer.
  - Demo: `projects/p4-transitions-demo` v1.
- **Speed: tested.**
  - `Clip.speed` and `Clip.speed_ramp` with an exact `src_at` / `tau_at` mapping, used by captions, ops, masks
    and frames.
  - Retimed clips decode at the source rate, and slow motion blends neighbouring frames.
  - Constant-speed dialogue is tempo-corrected (atempo chain); ramps mute dialogue.
  - Op: `set_clip_speed`, which remaps events.
- **Beat sync: tested.**
  - `snap_to_beats` moves cuts onto music beats within a tolerance, only where no spoken word is
    gained or lost, and optionally quantises SFX peaks.
  - `music_beats` reads the beat grid from the music track.
- **Spring word morph: tested.** The `word_morph` effect and the MorphText renderer (letters matched by
  longest common subsequence, spring easing). Demo: `p4-transitions-demo` v2.
- Tests: `tests/test_transitions_speed.py` (18). Slow render suite passes.
- **Remaining P4:** the `@remotion/three` 3D layer, pending an owner decision (new npm deps, WebGL in
  headless Chrome; slow on cloud CPU).

## Integration plan P5: reference analysis (2026-11-27)
- **`p1m analyze-ref <video>`** (`p1m/analysis/reference.py`) writes `style.json`, `findings.md` and
  contact sheets.
  - **Measures:**
    - cuts;
    - OCR'd text events (RapidOCR, Apache-2.0, CPU; installed with `--no-deps` to keep
      opencv-python-headless);
    - colours (fill, gradient endpoints and middle stop; median over ≤5 frames; fill vs shadow split by
      lightness so gradients aren't cut in half);
    - placement vs the face (tracker radius converted from width units);
    - text **behind the subject**, detected by joining occluded fragments;
    - entrance/exit motion at the native frame rate (template matching for position, scale and sharpness;
      stops when the match goes weak or discontinuous);
    - caption lead/lag against the transcript;
    - SFX candidates.
  - **Cleans:** OCR misreads are snapped to the transcript (weak readings only), and one-frame animation
    fragments are dropped.
  - Runtime: ~1–3 min for a 30 s reel on the PC.
- **Acceptance** (`scripts/validate_analyze_ref.py`, against the hand-measured V5119 and V14457): **22/29
  reproduced.**
  - Colours: **18/22 within ΔE 10** (most ΔE 0–5).
  - Timings: 2/2.
  - Motion: **2/5** at first (blur-scale-down entrance and drift-up exit right; the smeared 1–2-frame slides
    and the explode exit were missed). See P5b below.
  - V5119 colours: 10/12. V14457 (heavily animated skit): 6/10, all misses from OCR recall on
    flickering / colour-cycling words.
  - **Status: partial.** Use it as the first pass and verify by eye (the skill lists the blind spots).
- Tests: `tests/test_analyze_ref.py` (10): event linking, snapping, occlusion join, pixel colour/gradient,
  placement, caption lead, motion classifier.
- **Not done:** yt-dlp URL ingest (rights-checked); font identification; blend-mode detection.

### P5b — motion reading (2026-11-27)
- **Why:** the owner cares about styling, animation and motion from references. The first version read only
  2/5 hand-measured moves.
- **Tracker** (`p1m/analysis/reference.py` `motion_profiles`), at the native frame rate:
  - **Colour projection:** each element is tracked on a projection of Lab colour onto its own box's main
    contrast direction. Orange text on a white shirt is weak in grey but strong along b*.
  - **Template:** the medoid of 5 frames (avoids a hand or another word over the text), masked to the glyphs.
  - **Matching:** the frame is padded so half-off-screen positions match. Motion-blurred copies of the
    template are tried (horizontal and vertical smears, 3–30 % of the frame) for smeared slides and whips.
  - **Tracking:** frame to frame from the last held state, penalising jumps away from the previous position
    or scale. Weak matches continue a trajectory but never start one. A reversal ends the move.
- **Held span (`visible`):** the element's real on-screen span, refined from the 4 fps OCR start/end.
  - Per-frame drift ≤ 1.2 %, total drift ≤ 3.5 %.
  - Long holds are walked in 3-frame strides that never cross a detected cut.
- **Colour-mass fallback:** for chromatic text, used when the tracker sees no geometry. It reads the edges
  of the word's own colour, and only if that colour vanishes inside the 0.5 s window (otherwise it is
  background neon or lights).
- **Post-passes:**
  - lockup exits are shared (`from_group`);
  - in-place running-caption swaps become `cut`: from neighbouring OCR events, or a pixel test for small,
    sharp "moves";
  - a move across a detected cut becomes `cut`, and moves ending on one are marked `at_cut`.
- **Speed:** the analysis width per element is chosen so templates are ~110 px. The motion pass takes 86 s
  (V5119) and 175 s (V14457) on the PC, versus 4–5 min before optimising.
- **CLI:** `p1m analyze-ref <video> --out <dir> --motion-only` re-measures motion on an existing analysis.
- **Acceptance:** `scripts/validate_analyze_ref.py` **34/38**.
  - Motion **14/14**: the 5 hand-measured moves plus 9 checked by eye during the work (regression, not
    blind).
  - Colours 18/22 and timings 2/2, unchanged.
  - Blind random spot-check (12 readings): **7 of the 10 checkable were right**.
  - **Misses:** in-place caption swaps whose outgoing word OCR never caught, and exits of slowly drifting
    elements (hold end detected too early).
  - **Status: partial (much improved).**
- **Tests:** `tests/test_analyze_ref.py` has 17 tests, adding:
  - smeared and half-off-screen matching;
  - the colour-mass slide;
  - weak-match continuation;
  - lockup exits;
  - word swaps vs pushes;
  - lockup neighbours not counted as swaps;
  - slide vs scale priority.

### P5c — reel style boards: `/reel-style-board` (2026-11-29)
- **What it is:** `p1m ref-board fetch <url>` + `p1m ref-board render <board.json>` (`p1m/analysis/refboard.py`) and the
  `reel-style-board` skill.
  - `fetch` downloads a public reel with yt-dlp (no login) to `References/_temp/<id>/` (outside git; `P1M_REFS`
    overrides), extracts **every** frame, and measures each: grade stats, a frame-to-frame similarity transform
    (ORB + RANSAC), hard cuts with a transition label, per-shot zoom moves (total scale, peak %/frame, roll).
    It writes every-frame contact sheets and then runs `analyze-ref`.
  - Claude writes `board.json` (sections 01–06 = the Figma board, 07–10 = zooms, cuts/transitions, grade, sound).
  - `render` runs the final check (all sections, 3 principle cards, real frames, evidence on every rule, sampled
    hex vs its pixel ΔE ≤ 14) and writes `board.html`, `board.artifact.html`, `style_guide.md` and
    `style_tokens.json`.
- **Tested:**
  - On instagram.com/p/DfSU1lKPC2w: 1193 frames, 4 cuts, 23 zoom moves, check passed. Published as an artifact.
  - The zooms were checked by eye against the sheets (e.g. #90–101 ×1.28; #883–902 ×1.55 with +3.9° roll).
  - The first move detector split one push into several 2-frame "punches"; it was replaced by a run-merge
    detector.
  - `tests/test_refboard.py` (4): URL ids, synthetic cut plus ×1.3 push-in, board check pass and fail.
- **Status: tested on one reel (partial).**
  - Known limit: ORB can lock onto big moving text, and frames with < 25 % inliers count as no motion.
  - SFX are not classified: transients fire on consonants.
  - Fonts are inferred.

### Bold style — from a liked reel (2026-12-10, cloud session)
- **What it is:** a new style named "Bold" from instagram.com/reel/DgKjt71xR3c (owner request). Skill
  `.claude/skills/bold-1/` (SKILL.md, `references/` = style_guide.md + style_tokens.json + board.json,
  `reference_build/make_plan.py` = plan template with helpers `stack`, `lower`, `shot_camera`/`K`, `bw`, `slash`,
  `house`). Router row + skill map entry in `phase1media-master`. Board: `References/style_boards/p1m-bold`
  (outside git; published as a private artifact).
- **Board:** 1067 frames measured, 2 cuts (spin blur #250, flash #380), 7 zoom events, 20 rules with evidence;
  `p1m ref-board render` check passed. Instagram rate-limits cloud IPs (HTTP 429), so the owner uploaded the
  MP4 and `fetch` measured it in place (it skips the download when `source.mp4` exists).
  - The cloud venv lacked `yt-dlp` and `rapidocr_onnxruntime` + `onnxruntime` (analyze-ref); installed with pip.
- **Engine test** (`make_plan.py` on the `hormozi-dialed` fixture, first 11.5 s, draft 540x960):
  - Tested and working: hook stack behind the head from frame 1 (SAM 2 small, 0 flagged frames), running one-word
    captions continuing under an upper-only stack and hidden under chest stacks, keyframed punches that hold and
    pull out, whole-frame B&W via a grey overlay shape with `style.blend: "saturation"`, CC0 boom cues, QA PASSED
    (-14.4 LUFS).
  - Fixed after the first draft: caption `font_size` 0.072 -> 0.115 (Montserrat 800 word mode), lower-stack line
    spacing, short payoffs ("six") raised above the head top, slash in ink on light backdrops.
  - **Engine fix (caption parity):** in word mode the Remotion compositor used the whole page's layout, so words
    on a long page were shrunk to fit it (and could sit on another line's y), while libass lays out each word
    alone. `composite.export_captions` now exports `word_layouts` (one single-word layout per word) and
    `Captions.tsx` draws the active word with it. Tests: `test_word_mode_exports_single_word_layouts_like_libass`,
    `test_non_word_modes_export_no_word_layouts`. Re-rendered: captions the same size throughout.
  - Not built: the reel's rotational spin blur (use `set_transition zoom`), the orange-over-white shimmer sweep.
  - `pytest -q`: 245 passed, 4 skipped; `test_render.py::test_colour_matrix_is_bt709` fails here with and without
    this change (one channel off by 5 vs a tolerance of 4; this container's ffmpeg), so it was deselected.
- **Status: partial** — the style renders end to end on one fixture; not yet used on owner footage. Fonts
  (Montserrat) are inferred; the house icon helper is written but was not in the test (no house in that dialogue).

#### Face lock + captions that ride the head (2026-12-11/12, cloud session)
- **Owner's note:** "the face tracking keeps the speaker's head in the center of the frame the whole time (looks
  like his nose is centered) and the captions follow that same tracking" (like a tracking stabilizer plugin).
- **Measured on the reel** (every 3rd frame; nose: keypoint R-CNN; caption: RapidOCR; background: measure.json ORB
  transforms):
  - Shots 1 and 3: nose at (0.50, 0.44), s.d. 0.44-0.51 % of the width, while the background moves up to 13 %.
  - Shot 2 (8.3-12.6 s): looser lock; captions copy the nose's motion within ~0.2 %.
  - Captions sit 0.125 below the nose. No roll lock evident.
- **Engine (new):**
  - `p1m/analysis/facelock.py`: per-frame nose path, detector anchors (keypoint R-CNN at 4 fps, internal size
    480) fused with LK optical flow (flow + median-filtered, 1 s-smoothed correction; flow breaks start new
    segments). Cached as `analysis/<src>.facelock.json`; computed on first render or with `p1m facelock <p>`
    (31 s of 1080x1920 = 2 min on this CPU; median frame-to-frame jitter < 2 px @1080).
  - `CameraMove.lock` (`CameraLock`: target nose, `at`, `smoothing` s, `strength`, `rotate`, `auto_zoom`).
    `affine_for(..., lock=, roll=)` places the nose exactly on `at`; `lock_zoom_needed` (exact, corner-based)
    gives the constant per-clip base zoom; the move's scales multiply it, so punches stay punches.
    `visible_window` handles rotated frames.
  - `captions.style.follow` (`CaptionFollow`): the compositor resolves the nose on screen per frame (through the
    same camera transform as the plate) and exports offsets as `job.tracks.__captions__`; `Captions.tsx`
    translates the caption. A timeline with `follow` renders through the compositor.
  - Track target `nose` for elements (falls back to the 6 fps face centre if there is no face-lock path).
  - Ops `lock_face` / `unlock_face`.
  - Tests: `tests/test_facelock.py`, 11 tests:
    - exact lock with and without roll, plus the no-border guarantee at the needed zoom;
    - 16:9 source into 9:16 output;
    - path interpolation and smoothing, and outlier rejection;
    - FrameRenderer holding a moving nose on the lock point;
    - caption follow offsets and renderer choice;
    - the `lock_face` op.
- **Bold template:**
  - `make_plan.py` locks every shot at (0.5, 0.44) with smoothing 0.4 s; that leaves the reel's residual head
    motion (s.d. ~0.45 %), and the captions and stacks ride it.
  - `CAPTION_DROP` sets the caption height below the nose: 0.125 in the reel's mid shot, 0.18 in a close-up.
  - Stack positions are nose-relative.
  - Board 01/07, rules and tokens updated and republished.
- **Fixture re-run** (hormozi-dialed v48):
  - Nose on the centre line in every checked frame; base zoom x1.18 / x1.23.
  - Caption offsets range +-2.6 %.
  - Draft QA passed.
- **Choppy follow fixed + stack sway (2026-12-12, owner: "the caption movement … looks a bit choppy").**
  - Cause: the follow copied the tracked nose 1:1 per frame (24p), including tracker jitter: 6.3 direction
    reversals/s.
  - Reel measured per frame: running captions steady (0-1 px/frame @720); held stacks creep ~1-2 px/frame,
    scale 2-3 %, tilt 0.5-1 deg, smoothly.
  - Engine:
    - zero-phase Gaussian `lowpass` for `captions.style.follow.smoothing` (default 0.3) and new `Track.lowpass`;
    - element `idle` gains `scale` and `phase` (ElementView).
  - Bold: follow/track low-pass 0.5 s, `sway()` on stacks.
  - Fixture v52: caption step median 0.34 px/frame @1080 (max 1.9, was 4.97 at 0.3 s and jittery at 0); stacks
    creep 0.5-1.2 px/frame without reversals. QA passed.
  - Tests: `test_lowpass_is_zero_phase_and_removes_jitter`, `test_caption_follow_smoothing_glides`.
  - The output stays at the source frame rate (23.976): motion is smooth per frame, not 60 fps.
- **Not built:** the Remotion Studio's plain-timeline preview (`TimelineComposition`, `camera.ts`) does not apply
  the lock (the plate is engine-rendered; parity for unlocked moves unchanged). A tighter lock on 1080p sources
  costs resolution (base zoom ~x1.2 before punches).
- **Status: partial:** tested on one fixture; not yet used on owner footage or a 16:9 source with a moving
  presenter.

### Project vault: R2 + `p1m sync` (2026-12-12, cloud session)
- **Owner request:** reach projects from anywhere. The owner approved paid Cloudflare R2 ($0.015/GB-month).
- **Design:**
  - `cloud/vault/worker.js` is a Worker in front of one R2 bucket and uses a bearer token.
  - Cloud sessions can only hold header-injected secrets, so S3 request signing is impossible there.
  - The Worker has no delete endpoint.
  - It does multipart uploads for large footage.
  - Setup guide: `cloud/vault/README.md`.
- **Engine:**
  - `p1m/storage/vault.py`:
    - `VaultBackend` (urllib, with retries and multipart above 80 MB in 64 MB parts);
    - `DirBackend`;
    - configured from `P1M_VAULT_URL`, `P1M_VAULT_TOKEN` (or the proxy-injected secret) or `P1M_VAULT_DIR`.
  - `p1m/storage/sync.py`:
    - each project has a manifest (sha256 + size, written last) and a bucket `index.json`/`INDEX.md`;
    - JSON is stored portable (`bundle.portable_fixer`/`localize_json`, now shared with bundles);
    - `cache/sync.json` holds a hash cache and the last-synced base, which drives three-way conflict detection;
    - footage is never overwritten, and symlinks are never written through;
    - media entries are never dropped by a machine that doesn't hold them;
    - masks, frames and cache are not synced.
  - CLI: `p1m sync push|pull|status [--all] [--force] [--dry-run] [--no-footage --no-proxies --no-exports --previews]`
    and `p1m projects`.
- **Tests:** `tests/test_sync.py` (7) covers:
  - two-machine round trip (portable paths, ${P1M_ENGINE});
  - edits both ways, kept local edits, conflicts on push and pull, `--force`;
  - footage safety and media retention, the hash cache and dry run;
  - the real Worker under miniflare: auth, a 12 MB multipart upload in 5 MB parts, full sync.
- **Live (2026-12-12):**
  - The Worker is deployed at `p1m-vault.phase1media.workers.dev`.
  - The PC pushed its projects, and the cloud pulled `img5842-gold` (896 MB, checksums OK).
  - Fixes from the first real use:
    - the client sends its own User-Agent (Cloudflare 403s Python's default);
    - every project folder now syncs except masks, frames, cache, renders and incoming. The first version left
      `audio/`, `luts/` and `graphics/` behind, so 22 files of the holiday promo's v0032 were missing.
- **`--masks`:**
  - `p1m sync push --masks` uploads the PC's SAM 2 caches; masks are keyed by footage fingerprint, so they stay
    valid on pulled bit-exact footage.
  - A plain push never drops them, and pull takes them unless `--no-masks`.
  - Test: `test_masks_travel_only_when_asked_and_are_kept`.
- **Lovable jobs use the vault** (P7 job state):
  - `p1m projects tag <p> --job <project_id> [--revision] [--client] [--tag]` records the job ids in project.json
    and the index.
  - `p1m projects find --job <id>` / `find <text>` look projects up.
  - `p1m-cloud-job` names projects `YYYY-MM_<name>_<id8>` and pushes after delivery.
  - Revisions pull the parent's project (footage included), continue it as a new version and push it back.
  - The git-branch bundle remains as a fallback.
  - Test: `test_lovable_jobs_are_findable_and_revisions_share_the_project`.
  - Not run with a real Lovable job yet.
  - The routine's cloud environment needs `P1M_VAULT_URL` plus the token secret.
- **Status: partial.** Pending the owner's Cloudflare deploy and a first real push from the PC (`p1m sync push --all`).
  - Once deployed: set `P1M_VAULT_URL` on the cloud environment and save the token as a network secret for the
    workers.dev host (request_credential, never in chat).

### PC work merged + Bold 1 / Bold 2 (2026-12-12, cloud session)
- **Merged in:** the studio PC's 26 commits that were never pushed (branch `pc-backup-2026-12-12`):
  - editor rework R1-R8 (job contract v2, `p1m job`, PC worker, recipes, catalog, manual edits);
  - KB Fast, Gold Dusk, Gold Page Simple;
  - the holiday-promo Bold build and Christmas SFX (CC0).
- **Conflicts resolved:**
  - `.gitignore` and `cli.py`: both sides kept.
  - Router: both sides' rows kept.
  - `p1m-cloud-job`: the PC's v2 contract kept, plus a vault push after `p1m job state push` and a vault restore
    for cloud revisions.
- **Bold split (owner, 2026-12-12: "Can we do Bold 1 and Bold 2?"):**
  - `bold-1` = the full reel look (face lock, captions riding the head, sway, punch-ins, B&W beat; `make_plan.py`).
  - `bold-2` = the PC's captions-only version (colour per video, no black text, no B&W; `reference_build/make.py`
    from the holiday promo).
  - Plain "Bold": ask; in a job, use Bold 2.
- **Tests after the merge (cloud container):**
  - 430 passed, 7 skipped.
  - Deselected: `test_colour_matrix_is_bt709` (known in this container).
  - Failing: `test_recipe_gold_dusk::test_reproduces_the_approved_0088_plan`. It also fails on the PC branch alone
    here: a lockup x is 0.2715 vs 0.2719, because text widths are measured with the installed fonts, which differ from
    the PC's. It passes on the PC.
  - Editor parity: `captions.style.follow` (engine-only, unset) is left out of the fixture summary, so the app's
    fixtures stay valid.

### Bold 1 on owner footage: the holiday promo, rendered in the cloud with the PC's masks (2026-12-12)
- **Owner's choice:** "Full Bold 1 look" (orange stacks + B&W beat + movement) and "Upload PC masks".
- **What happened:**
  - The PC ran `p1m sync push img5842-gold --masks`; the cloud pulled 13 SAM 2 large mask sequences.
  - `projects/img5842-gold/build/make_bold1.py` turns v0032 (Bold 2, kept) into v0033; frame QA fixes are in
    `plan_bold1_qa.json`, giving v0034. Stack timing is kept, so every depth range is an exact cache hit.
  - Draft render: "masks (SAM 2, cached)", face lock zoom x1.13-1.16 per take, QA PASSED, -14.8 LUFS.
  - Pushed to the vault (revision a5f65cf2602f).
- **Engine fixes this needed (tested):**
  - `sam2_masks.generate` checks the exact cache entry for the requested model before the CPU fallback.
    Previously, a CPU host asked for "large" looked up a "small" key, missed the PC's masks and recomputed them
    (`test_exact_pulled_mask_is_used_even_without_cuda`).
  - `render.pipeline.absolutize_assets`: music, SFX, LUT and graphic SFX paths that are relative resolve against
    the project folder, then the engine root. A vault pull stores the project's own files project-relative, so the
    preflight failed on `audio/jingle_bells_intro.wav` and `luts/wb_look.cube`
    (`test_render_resolves_project_relative_assets`).
- **Adaptations to tell the owner about:**
  - The script has no negative line, so the B&W beat is a contrast beat: "martial arts journey with us" drains to
    B&W, and a white flash brings colour back on "$50 off". No slash, because there is nothing to cross out.
  - Stickers and cards were removed: snowflakes, gift box, coins, gift card, calendar.
  - White setups were kept (the owner's "no black text" for this video).
  - The iPhone taps and bells stay; stack hits became the Bold boom.
- **Tests:** 435 passed, 7 skipped, 2 deselected (bt709, gold_dusk; both known in this container).
- **PC worker ready for AI edits (2026-12-12):**
  - The owner installed the standalone Claude Code CLI (`%USERPROFILE%\.local\bin\claude.exe`; not on PATH,
    which `find_claude` handles).
  - Signed in with `claude setup-token`, saved as the user env var `CLAUDE_CODE_OAUTH_TOKEN`.
  - worker.log: "signed in, oauth_token".
  - **The token expires about 2027-12-12.** The worker then reports "NOT ready: none" and AI edits silently go
    to the cloud. To renew: run setup-token again, update the env var, restart the "Phase1Media render worker"
    task.
  - The worker's window is the scheduled task's `cmd.exe`, and it reopens when the task restarts.
  - The owner asked for no window, so `install_worker_task.ps1` now runs the worker hidden by default
    (`conhost.exe --headless`; `-Visible` gives the old window).
  - **Status: untested on Windows** (written in the cloud). Check `LastTaskResult` and `jobs\worker.log` after
    reinstalling.
- **Owner review of the v34 draft:**
  - "The colour is WAY off (mainly the skin tone)."
  - "There should be no Black & White transitions."
- **What changed:**
  - v35 removes the B&W beat and its flash. Bold 1 now drops the B&W beat for this owner unless asked.
  - Cause of the colour: the cloud container had no Vulkan device, so the iPhone HLG footage went through the
    zscale/mobius fallback. That renders flatter and greyer than the PC's libplacebo (BT.2390) path, and the
    project's white-balance LUT, tuned on libplacebo output, made it worse.
  - The fix is `apt-get install -y mesa-vulkan-drivers`, which gives software Vulkan (lavapipe). libplacebo then
    runs on the CPU: the v35 draft took 106 s, and its frames match v32's colour.
  - The owner declined adding the install to the cloud environment's setup script. Install it per session before
    rendering HDR footage.
- **Engine changes:**
  - The render warns loudly on the zscale HDR fallback.
  - `segcache.hdr_engine` puts the HDR converter into the plate key (HDR edits only), so a zscale plate is never
    reused as a libplacebo plate (`test_plate_key_follows_the_hdr_converter`).
  - On lavapipe, libplacebo's contrast-recovery pass draws a grid of horizontal and vertical lines over the
    picture. It showed in the first v35 final; frame tests ruled out the output format, dithering and peak
    detection.
  - `gpu.vulkan_is_software()` (ffmpeg's selected device is "(software)" or llvmpipe) adds `contrast_recovery=0`
    on software Vulkan only. The PC's GPU chain is unchanged. The plate and card cache keys tell the two apart
    (`test_software_vulkan_turns_off_contrast_recovery`).

### Kinetic toolkit + 16:9 promos (2026-11-27)
- **What it is:** `p1m/graphics/kinetic.py`, a reusable kinetic-motion toolkit.
  - 3D camera-rig scenes: push / orbit / tilt / dutch, whip / flip / zoom / tilt_down transitions, shake.
  - Word moves: slam, pop, flip, spin, side_rise (sideways words), from_*.
  - Knock-aways that start at contact, kinetic-stack pushes, and SFX from motion cues.
  - Tests: `tests/test_kinetic.py` (7).
- **Renderer fixes found while building it:**
  - **Nested motion blur:** `ElementView.tsx` — no CameraMotionBlur inside an already-blurring ancestor. It
    multiplied the samples (6×6) and crashed Chrome.
  - **3D z-fighting:** preserve-3d only when a CHILD needs 3D. A rotating card's text was z-fighting with its face.
  - **Memory retry:** `segcache.render_segments` retries at half the concurrency on Chrome out-of-memory
    (`P1M_REMOTION_CONCURRENCY` overrides it).
  - **Plate cache:** the plate key now hashes LUT file contents.
  - **New op:** `set_look_lut` (a creative grade LUT as a timeline op).
- **MPAMA promos:** `projects/mpama-legacy-promo` (music, beat-synced, 20 s) and `projects/mpama-legacy-promo-vo`
  (her voice, word-synced, 21.2 s).
  - 1920×1080 at 60 fps. Draft renders take 4–5 min each on the PC.
  - Status: drafts sent to the owner; finals pending their pick. The CTA copy is a placeholder.

## Editor rework R1: option catalog + style recipes (2026-12-01)
Plan: `docs/EDITOR_REWORK_PLAN.md` (owner-approved rework of the Lovable Editor app into a 6-step visual wizard).
- **`p1m/recipes/`** turns the app's selections (style, caption style, effects, intensity) plus a beat sheet into
  one batch plan: the reusable form of the approved per-project `make_plan.py` scripts.
  - `context.py`: words in timeline time, the head position in output coords (from the analysis track, mapped
    through the clip and reframe), cuts. `kit.py`: helpers lifted from the approved scripts. `beats.py`: beat
    sheet + `auto_beats` (heuristic hero picks scaled by intensity; never shows an unsaid word).
  - `captions.py`: Bold Pop, Behind Subject, Gold Heroes, Clean Lower Third, No Captions. `effects.py`: Subtle
    Zoom, 7 transitions, Light Rays, Speed Ramp; Light / Balanced / Energetic = premium-reel modes D / B / A.
  - `styles/`: talking_head (premium-reel), page_cuts (gold-page-cutaway), swiss_split (+ `_swiss_prep.py`
    prepare/finalize), gold_dusk (new skill `gold-dusk`), editorial (p1m1), property_promo (phase1media-style).
  - `catalog.py` → `p1m catalog --write` → `catalog/options.json` (the app's cards, compatibility, preview paths).
  - CLI: `p1m recipe <p> --style … [--captions …] [--effects a,b] [--intensity …] [--beats f] [--apply]`.
- **New transitions:** `wipe_left` / `wipe_right` (Soft Wipe) and `flicker` (Flicker Cut).
- **Tests:** `tests/test_recipes.py` (every style × caption × intensity builds a valid plan; no unsaid words on
  screen; every effect card applies) + `test_recipe_page_cuts.py`, `test_recipe_swiss_split.py`,
  `test_recipe_gold_dusk.py`. Full suite: 360 passed.
- **Faithfulness (plan-level, with beat sheets rebuilt from the approved plans):**
  - Page Cuts vs EyeFly v12: 76/76 page elements identical (2 start times moved on purpose); 7/7 whooshes.
  - Swiss Split vs EyeFly v2: 221/221 graphics, 292/292 SFX, 4/4 camera moves.
  - Gold Dusk vs gold-dusk-0088 v11 (the owner-reviewed state): 18/18 graphics, 0 timeline differences.
- **Rendered on real footage (drafts, all QA PASSED, frames checked):** `projects/r1-options-test` (copy of the
  MPMA 4-clip base): Talking Head with each caption preset, every transition, Light Rays, Editorial, Property
  Promo, Page Cuts (auto pages), Gold Dusk (auto lockups). `projects/r1-swiss-test` (copy of eyefly-swiss): the
  Swiss Split recipe matches the approved v14 final frame for frame (one word 0.02 s apart from input timing).
- Fixed from the test frames: the property price card no longer claims "Listed at" unless a listing price is
  said; front heroes with no headroom drop to the torso instead of touching the face.
- **Status:**
  - tested: recipes, catalog, CLI, new transitions.
  - partial: auto beats are heuristic (fine for previews and first drafts; real jobs should pass a beat sheet);
    face-overlap warnings on paper pages / zoomed Dusk lockups are known false positives (checked by eye).
  - pending: Swiss Split `prepare()` (plates) has only run on synthetic clips, not on real footage; no approved
    reference for 9:16 sources in Swiss Split.
  - partial (2026-12-12): Page Cuts `make_plate()` ran on real footage in job 70abe1fa (EyeFly 16:9 talking head,
    grey studio backdrop): clean headroom extension, 55 s on the PC. In a job it is manual: ingest the plate into the
    job project, copy the transcript to the plate source id, `p1m analyze`, save the base cut with `clips[].source`
    swapped to the plate, then `p1m job recipe`. Not automated in `p1m job` yet. Pages can be switched off
    with beats `extra.pages: []` ("only the caption style").
  - fixed (2026-12-12): the app now sends `selection.style` as `{"preset": "<id>"}`; `parse_payload` reads the
    preset id (tests/test_jobs.py).

## Editor rework R2: option-card previews (2026-12-01)
- `scripts/build_previews.py` + `scripts/previews_manifest.json`: a poster JPG and a silent hover loop (MP4 H.264
  + WebM VP9, 540x960, 30 fps, 0.12 s fades) for every catalog card (6 styles, 9 caption styles, 10 effects),
  cut from real engine renders. `--check` verifies every card has its files within budget.
- Output `catalog/previews/<group>/<id>.*` + `index.json` (source render, footage owner, sizes). **Gitignored**:
  client / third-party footage, public repo. The app serves them from its own storage (R5).
- Result: 25 cards, 20.0 MB total; loops 0.24-0.64 MB, posters 21-79 KB (budget 1.5 MB / 250 KB). Every loop
  checked frame by frame (`catalog/previews/_qa_*.jpg`).
- Sources: `projects/r1-options-test` v2-v16 (MPMA, owner footage) incl. v13 = transitions showcase
  (`make_transitions_showcase.py`: MPMA cut with the EyeFly plate so each transition reads), `projects/r1-swiss-test`
  v16 (EyeFly, third-party speaker), `p4-transitions-demo` v2 (Hormozi, third-party) for Speed Ramp.
  **Swap the third-party clips before a public launch (plan R7).**
- Engine fixes found while checking the previews:
  - front hero words (Bold Pop) may sit over the hair but never below the forehead: the limit is the face top,
    not the head top (they were dropping to the chest on the full-body MPMA shots);
  - Light Rays read the background brightness behind the word (`Ctx.luma`, 70th-percentile luma of the proxy) and
    switch to normal blend above 0.62, so they show on bright walls (p1m-motion §4); dark scenes keep the
    owner-approved screen blend.

## Editor rework R3 + R4: job contract v2, `p1m job`, PC worker (2026-12-01)
Contract: `docs/JOB_CONTRACT_V2.md` (payload v2, app endpoints, per-attempt tokens, PC-first routing + failover).
- **`p1m/jobs/`** + `p1m job init|show|report|recipe|render|deliver|state`: parse v1/v2 payloads (v1 = the old
  Create page, mapped to catalog ids), keep secrets in the gitignored `jobs/<project_id>/` (never printed),
  download clips in their numbered order, init/ingest/transcribe/analyze/plan, percent reports mapped to the
  overall bar, render with live percent parsed from the render log, deliver (upload, then `completed`), job state
  zip to/from the app's private `jobstate` bucket (zip traversal refused). A 401 from the app = the attempt was
  superseded (PC -> cloud failover): exit code 3, stop without delivering.
- **`p1m worker`** (`p1m/jobs/worker.py`): heartbeat every 30 s, claim when idle, run `claude -p` (standalone
  Claude Code CLI, own sign-in) in the engine folder with the `p1m-cloud-job` skill, heartbeat while busy, keep
  the PC awake (`SetThreadExecutionState`), 3 h timeout. Token in the gitignored `.env.worker` (the app stores
  only its SHA-256). `scripts/install_worker_task.ps1` registers it at logon (not installed yet - owner's call).
- **Skill:** `p1m-cloud-job` rewritten for both runners and the `p1m job` commands.
- **Tests:** `tests/test_jobs.py` (13) against a local fake of the app: v1/v2 parsing, clip order, no secrets in
  public views or logs, percent mapping, superseded token -> no upload, deliver order, worker heartbeat/claim/dry
  run, wrong worker token never claims. `p1m job init` dry-run on two real MPMA clips via a local fake app:
  ordered downloads, 6 progress reports 0 -> 15 %, transcript + base cut. Full suite: 373 passed.
- **App side (Lovable, 2026-12-01):**
  - Built: `render_machines`, `edit_job_attempts`, `app_settings`; heartbeat, claim, jobstate and dispatch-tick
    routes; per-attempt token rotation; PC-first routing; the failover rules; the 2-revision cap. 35 + 5 vitest
    pass.
  - Verified live from the PC: a heartbeat with the real token (200; the PC shows as seen in the DB); wrong tokens
    get 401 on heartbeat, claim and jobstate; a claim on an empty queue returns `job: null`; `p1m worker --once`.
- **Failover schedule:**
  - The managed cron posts to the unpublished production host, so it returns 404 every minute.
  - Lovable can't target the dev host or create its own cron.
  - Safety net: the check also runs from the signed-in polling, at most every 30 s; it ran at 22:39 UTC.
  - **Publishing the app makes the cron work** (the owner's decision; needs invite-only sign-up first, R5).
- **Worker:** stays offline (no heartbeat) while the standalone Claude CLI is missing or not signed in, so jobs go
  straight to the cloud instead of waiting 5 minutes.
- **Status:**
  - Pending: a real PC claim / render / delivery and a real cloud fallback (R6). Not run: they would start Claude
    runs, and the PC's standalone CLI isn't signed in yet (owner).

## KB Fast style + kickboxing montage (2026-12-01)
- **Board:** `References/style_boards/DfsCvTYIsVV`, check OK, artifact https://claude.ai/artifact/CqkgFejWE4PzESkNTbHWUQ.
  - The reference has no speech and no text.
  - 28 cuts in 16.9 s, landing on the eighth notes of a 130 BPM track (19 of 28 within 60 ms).
  - Speed-ramp hangs, punch-ins ×1.1–1.6, whips.
  - Owner override: none of its colour grade.
- **Code:**
  - `p1m/recipes/montage.py`: per-clip motion scores (Farneback flow, subject motion vs camera motion). Labels come
    from the action-to-camera ratio, which was checked by eye on 45 clips.
  - `p1m/recipes/styles/kb_fast.py`: `assemble()` builds a beat-grid montage (hang ramps, licensed music on the drop,
    no ducking); `pick_shots` / `order_shots`; the recipe adds punch-ins, final push, whips and whooshes.
  - Skill `kb-fast`; catalog card + preview (27 cards). `tests/test_kb_fast.py` (4).
  - Fix: `hide_captions` is skipped when a timeline has no caption items. It failed on a montage.
- **Kickboxing edit:** `projects/kb-kickboxing`.
  - 13 of 45 clips used. Walk-throughs, side pans and blocked shots were dropped; 4 were cut after draft review.
  - **Music:** three licensed tracks for audition: 3M4 hard trap at 133 BPM (v9), TekDer trap at 140 (v11), JH drift
    phonk at 96 (v13). All finals PASS at −14 LUFS.
  - **Cut-to-beat alignment** in the exports: median 23 / 14 / 8 ms.
  - **Status:** owner picked Version A (3M4 trap, 133 BPM, v9) as the final (2026-12-01).

## Editor rework R8 E1: timeline editor, engine side (2026-12-05)
Plan: `docs/TIMELINE_EDITOR_PLAN.md`. Contract: `docs/JOB_CONTRACT_V2.md` §7.

**Owner decisions:**
- every member edits their own edits, and the owner edits all of them;
- manual renders don't use the 2 AI revisions.

**Schema:**
- `Clip.gain_db` / `Clip.muted`: the per-clip dialogue fader, applied in `dialogue_bus`.
- `muted` and `lane` on `MusicClip` / `SfxEvent`; `lane` on `Element` (the editor's track row only).
- `strip_editor_only()` drops these from the plate, segment and picture keys. A fader or lane change therefore
  reuses the plate and every segment, and `remux-audio` accepts it. Old caches stay valid.

**New ops:**
- `split_clip`: a blade cut. It also splits speed ramps, so every frame keeps its source moment.
- `move_clip`: captions, camera and SFX travel with the clip.
- `set_clip_volume`, `update_music`, `update_sfx`, `remove_sfx`, `set_caption_timing`, `set_caption_item_style`.
- `set_caption_text` now keeps each word's timing, emphasis and colour when the word count is unchanged (a
  spelling fix).

**Editor pack** (`p1m/jobs/editor_pack.py`; `p1m editor-pack <project>` and `p1m job editor-pack <id>`):
- contents: proxies, peaks, filmstrips, AAC audio, media, fonts, and a path-free timeline plus manifest;
- upload through the payload's `editor_pack` endpoint, which the app doesn't have yet (E2);
- tested on kb-kickboxing v13: 47 files, 20.5 MB, built in ~5 s, no local paths.

**Manual edit job** (`p1m/jobs/manual_edit.py`, `p1m job manual <id | payload.json>`):
- the allow-listed steps are applied as one version on `base_version`;
- a sound-only change goes through `remux-audio`; anything else renders;
- then deliver, editor pack and state push. The PC worker runs it directly, with no Claude.
- **Real run on a copy of kb-kickboxing:**
  - sound-only: a muted clip, the music −22 dB and an SFX −30 dB, remixed in **1.9 s**, QA PASS;
  - picture: a cut through a ramped clip, a new ramp, a moved clip and a removed SFX, final render in **54 s**,
    QA PASS, frames checked.

**Known limit:** the worker stays offline while the standalone Claude CLI isn't signed in, so until then manual
edits go to the cloud too.

**Tests:** `tests/test_manual_edit.py` (8) and a worker test in `tests/test_jobs.py`.
**Next:** E2, the app side (Lovable): the `editor-pack` endpoint plus a read-only timeline.

### R8 E2 (2026-12-05): read-only timeline in the app
- **Lovable commit c48d890** (108 vitest): the `editor-pack` endpoint (per-job token, or the worker token for
  completed edits), the `editor-packs` bucket (200 MB per file), `edit_editor_packs`, `getEditorPack`, the Edit
  button and `/edits/$id/timeline` (read-only).
- **Engine:** `p1m editor-pack <project> --attach-to <edit id>` backfills a pack with the worker token.
- **Live checks:**
  - the real pack uploaded complete (48 files);
  - the refusals return 401 / 400 as specified.
- **Page:** not yet browser-checked by me; it needs a sign-in and a re-publish.
- **Fix (Lovable 7aa9f20, 110 vitest):** the page hung on "Loading the timeline…".
  - **Cause:** the storage policy's `storage.foldername(name)` resolved to `edit_projects.name` (column
    shadowing), so no pack file was readable.
  - **Fix:** the policy now uses `objects.name`, and the page shows an error when no timeline link comes back.
  - **Re-checked in SQL as role authenticated:** the owner sees 48 objects and a stranger sees 0.

### Crisp masks + build-your-own captions (2026-12-12, PC session)
- **Crisp masks (tested).** The owner found hair edges "feathered and blurry". Cause: SAM 2 predicts on a 256x256
  grid, the cache stores probabilities that were used straight as alpha, a 50 % neighbour blend and a 1 px blur.
  - New `p1m/masking/head_pass.py`: a second SAM 2 run on a crop around the head (head-relative box, fixed per
    chunk of <= 45 frames, re-anchored from the main mask every 15 frames, frames with IoU < 0.8 fall back to the main
    mask), cached in `<mask dir>/head-v1/`. ~0.2 s/frame on the 3070 Ti. `P1M_MASK_HEAD=0` turns it off.
  - `refine.crisp_matte`: logit-space warp, x2.5 sharpen, the close-up blended inside its crop, guided filter r 5 /
    eps 1e-4, no blur. `MaskRefine.mode` = `crisp` (default) | `soft` (old matte); defaults temporal 0.25, feather 0.
    Swiss Split keeps `soft` (owner-approved card breakout).
  - Checked on EyeFly, GaryVee and IMG_5039 (A/B/C stills) and a 3 s EyeFly clip: shimmer where the picture is still
    0.016 vs 0.023 (soft). Real render `projects/capsys-test` v6 (981 frames, QA pass, no mask warnings).
- **Custom captions (tested).** `p1m/recipes/caption_system.py` + caption preset `custom` (all styles but Swiss
  Split): 7 looks (font pairings), the 25 Caption Style Library colours x Standard / Soft glow / Flat, white words
  1 / 3 / 5 + soft shadow / white glow, 9 placements (behind_chest, stacked, overlap, above_head, all_behind,
  centered, lower_third, hook_title, free_side). Exported as `caption_system` in catalog/options.json (published to
  HQ). Every look x placement x words count builds and applies on eyefly-reel; big words keep the owner's rule
  (only the bottom ~25 % behind the head). Tests: test_caption_system.py, test_crisp_masks.py.
- **HQ** (de1e498): the Captions step builds these choices live on a frame of the client's first clip (MediaPipe
  mask in the browser, saved under `<user>/<draft>/_preview/`). Not yet tried signed in by the owner.

### Caption system v2 for HQ's new Captions step (2026-12-13, cloud session, branch claude/caption-system-v2)
HQ's Captions step now runs placement -> fonts -> colours -> finish (HQ pushes 4-4c). Source: the HQ engine to-do v5.
Status: **partial**. Code and unit tests are done; no video has been rendered. Nothing new is advertised yet, because
`RENDER_CHECKED` is empty, so HQ keeps showing these options as "Soon".
- **Fonts (partial).** Added Bebas Neue, JetBrains Mono (variable 100–800) and Caveat (variable 400–700), all OFL,
  and Permanent Marker (**Apache 2.0**) from google/fonts. `resolve` and `kit.text_w` measure them. Remotion picks
  them up through `export_fonts`; not yet checked in a render.
- **Mix-your-own fonts (partial).** `PAY_FONTS` (18) and `SMALL_FONTS` (9) are new. `Options.pay_font`,
  `small_font` and `small_weight` are applied through `opts.pay_role()` / `opts.small_role()`, which every
  `LOOKS[opts.look][...]` read now uses. Big words keep the look's case and tracking.
- **Finishes and looks (partial).**
  - `standard` is now labelled "Soft shadow"; the white `glow` is now "Soft glow".
  - New white finish `flat`.
  - Five new looks: `swiss`, `pp_default`, `pp_data`, `pp_premium`, `pp_hype`, each with a `source`. Studio looks
    export no `source`, because HQ reads any `source` as "extra".
- **Colours (partial).**
  - `custom_color`: `{solid}` or `{gradient: 2–3 stops, angle}`. `paint(cid, finish, custom)` glows in the solid,
    or in the gradient's even mix.
  - `small_color`: `{solid}`, used for the running captions and the hook title's white words. White is stored as
    None. Very dark colours (luminance < 0.2) add a note.
- **Offsets (partial).** `offsets {pay|small: {dx, dy, s}}`.
  - Elements are tagged by role during layout. Big words, their setup words and the hook title count as `pay`.
  - `apply_offsets` scales each on-screen group (same role, same end) around its centre, then shifts it, keeps it
    inside the frame, and notes when it lands in the Reels safe-zone margins.
  - The tags are always removed.
- **Catalog.**
  - `version: 2`.
  - `safe_zone` comes from `SAFE_ZONES["reels"]`.
  - `fonts`, the new looks, white `flat`, `custom_colors`, `small_colors` and `offsets` are exported only once
    listed in `RENDER_CHECKED`.
  - Only the `caption_system` block of catalog/options.json was regenerated. The sound durations differ under this
    container's ffmpeg, so they were left alone.
- **Old jobs unchanged (tested).** A plan dump of all 126 v1 look x placement x white-finish combinations is
  byte-identical to main. `style` is accepted and ignored, because HQ's caption styles are on hold.
- **Tests:** test_caption_system.py, 84 tests: v2 options, rejects, paint, both colours, offsets shift / resize /
  clamp / notes, and the new looks x every placement. Full suite: 545 passed. The 3 failures fail on main too in
  this container: gold-dusk 0088 is off by 0.0004, and the render tests need torch and the PC's ffmpeg.
- **Next, on the PC:**
  - Render each new look and font (including Permanent Marker and Caveat in Remotion), a custom gradient, a coloured
    running caption with glow, and a dragged + resized group on eyefly-reel / capsys-test.
  - Check the frames, then add the names to `RENDER_CHECKED`, run `p1m catalog --write` and `--publish`.
  - Still to build: to-do step 5 (16 more placements) and step 9 (graphics). Step 4 (caption styles) is on hold.

### Caption system v2: studio-PC render check (2026-12-13, PC session) - **tested**
Rendered on `projects/capsys-test` (talking_head + custom captions, no effects, final 1080x1920, QA pass on every
render). Scripts and frames: `projects/capsys-test/check/v2/` (`run_checks.py`, `run_batch.py`, `sheet_*.jpg`,
`grab_*.jpg`). `RENDER_CHECKED` now lists all six features, so the catalog advertises them to HQ.
- **looks_v2:** swiss (v7, Inter + flat white, lower third), pp_default (v8, Montserrat honey glow behind the head),
  pp_data (v9 centred; v15 behind_chest in Bebas Neue / Electric glow), pp_premium (v10/v14, DM Serif Display),
  pp_hype (v11, Anton above the head + Permanent Marker captions). All fonts render in Remotion, none falls back.
- **fonts:** Caveat 700 big words + JetBrains Mono 600 running captions (v12).
- **white_flat:** v7. **custom_colors:** gradient #FF5F6D→#FFC371 on the key words (v9).
  **small_colors:** aqua #7FE3FF running captions with Soft glow (v8).
- **offsets:** big words dx +0.06 / dy −0.05 / s 1.3, running captions dx −0.04 / dy +0.06 / s 0.8.
  **Bug found and fixed:** at 130 % long words ran off both frame edges (clipped). `apply_offsets` now caps a group's
  scale at 94 % of the frame width and moves the group back inside as a whole (3 % side margin), with a note.
  Re-render v14 is clean. Test: `test_resized_groups_never_clip_a_word`.

### Owner sound rules: taps, page swish, woosh, snap (2026-12-12, PC session)
Owner request (2026-12-12): use their four sounds from `Z:\Phase1Media-Editor\SOUNDS\MAIN`, and have the engine and
the HQ Editor agree on which sound goes with which moment.
- **Cuts** (`scripts/cut_owner_sfx.py` → `library/sfx/owner/`, **gitignored**: owner-supplied files with unknown or
  Pixabay-style licences must not be redistributed by this public repo). It writes `owner/index.json` (licence
  "owner-supplied", source range, peak offset, sha256) and the HQ previews `catalog/previews/sounds/owner_*.m4a`.
  - `tap_deep_01..03`: the deep iPhone taps (00:08.276, plus 00:00.17 and 00:00.53, the same tap at 1260–1274 Hz).
    80 ms each, peak at 0.02 s.
  - `page_swish`: the third of Page 2's three swishes (2.36–3.58 s), with a 80 ms fade in and 300 ms fade out.
    Peak at 0.456 s.
  - `page_whoosh` (2026-12-27): Page 2's first whoosh (0.45–1.60 s), peak at 0.357 s, −6 dBFS so it sounds as loud as the swish.
  - `woosh`: woosh_9 whole, peak at 0.104 s.
  - `finger_snap`: the snap plus 1.4 s of its reverb, with a 600 ms fade. Peak at 0.059 s.
  - Taps and snap are peak-normalised to −3 dBFS, swish and woosh to −7 dBFS (like the CC0 whoosh).
- **Rules** (`p1m/sound_rules.py`, `RULES`):
  | Event | Sound | Level |
  |---|---|---|
  | `running_caption_word` | the 00:08 tap only (since 2026-12-27) | −19 dB at balanced (owner raised the first draft's −25 by 6 dB) |
  | `hero_word` | page swish, page whoosh, woosh, page whoosh, page swish, woosh (since 2026-12-27) | −16 dB, peak on the word |
  | `ui_enter` | woosh | −16 dB |
  | `music_start` | finger snap | −8 dB, only after ≥0.5 s with no music |

  Intensity shifts the tap and hero levels like before. Without the owner files (cloud), the taps and UI woosh fall
  back to the CC0 sounds, hero words keep the old soft impact, and there is no snap (a note says so).
- **Wiring**:
  - `kit.flush_taps` (taps).
  - `kit.hero_cue` (`kit.hero_behind`, `caption_system` hero, `property_promo` hero).
  - `kit.music_snaps` (run by `styles/base.build` after the taps).
  - `kit.ui_cue`.
  - `composite.expand_graphics_sfx` resolves cues tagged with an event name (`"tag": "ui_enter"`).
  - `manual_edit.library_sfx` includes the owner sounds; an `owner/...` id falls back to its CC0 stand-in where the
    file is missing.
  - The catalog gains `sounds[].owner/use` and a `sound_rules` section.
  - Gold Dusk's riser/whoosh/glyph impact, Page Cuts' page whooshes, KB Fast and Swiss Split keep their own
    signature sounds.
- **HQ** (branch `sfx/owner-sounds` in phase1mediahq):
  - The catalog schema has `sound_rules`, and its previews are signed.
  - Notes & output step: a "Sound effects" list with a play button per sound ("This style uses its own sounds" for
    Swiss Split).
  - The timeline sound panel lists rule sounds first, labelled with their rule, and adds them at the rule's level.
- **Tests**:
  - `tests/test_sound_rules.py` (6) and the full suite.
  - HQ: `sound-rules.test.ts`, `sound-rules-list.test.tsx` and `AdvancedTools.test.tsx`; vitest, tsc, eslint and
    build all pass.
  - Render: capsys-test copied to `Z:\Phase1Media-Editor\sfx-test-projects\sfx-owner-test`. It uses the
    talking_head recipe with a CC0 demo bed starting at 4.0 s. v11 (taps −25 dB) and v12 (taps −19 dB, owner: "6 dB up") have 125 deep taps, 5 hero sounds
    (4 swish, 1 woosh) and 1 snap at 3.941 s. Draft QA passed (−14.3 LUFS, −0.8 dBTP). An SFX-only mix confirms each
    peak lands on its event. **Status: tested on the PC; the owner hasn't listened to it yet.**

### Engine to-do v5 step 5 (placements) + step 9 (Graphics step) (2026-12-13, PC session) - **tested**
Source: HQ's Lovable pushes 4/4b (the to-do v5 document itself is not in either repo; the ids, word boxes and
`selection.graphics` shape come from HQ's `purple-pack.ts` / `graphics.ts`). Check renders on `projects/capsys-test`
(short base v13 for placements, full v4 for graphics); scripts `check/v2/run_batch.py`, `graphics_check.py`.
- **Placements** (`caption_system.PLACEMENTS_V2`, `_layout_v2`). Listed after render checks (RENDER_CHECKED
  `placement:<id>`): headroom, sandwich, walk_in, upper_third, under_speaker, kinetic, letterbox, split_card.
  Fixes found by rendering: walk_in centred on the face was unreadable (the head now covers only the word's bottom
  ~40 %); kinetic put words across the face (owner rule: big words above the head, lines across the chest);
  letterbox band raised to 0.70 so captions sit above the Reels buttons; the tracker's `face_r` is about the face
  WIDTH (see `captions.chest_y`), not a radius. Screen + face bubble needs a second video: accepted, centred with a
  note, not listed.
  **Dropped by the owner (2026-12-13), engine and HQ (`cf1c601`, `4caf716`):** Free side, Off-centre shoulder,
  Behind the shoulders, Follows the head, Framing the face, Split-screen seam, Green-screen split. Old picks map to
  the nearest layout still offered (`PLACEMENT_ALIASES`).
- **Graphics step** (`p1m/recipes/graphics_pack.py`, `selection.graphics`, Auto / Manual / Off per group, push-4
  shapes converted). Only what the script supports: spoken lists ("first… second…"), numbers stated with a unit or
  % / $ (years, list markers and "100 percent sure" skipped), "pro tip / the key…", notification moments; names,
  places and texts only from `overlay_text`. Max two overlays at once (progress bar / countdown don't count), the
  list owns the chest while it is up (running captions under it left out, still in SRT/VTT), the follow CTA waits
  for it. Owner woosh on listicles / charts / cards / hook banner (`kit.ui_cue`).
  GRAPHICS_CHECKED (listed in the catalog): numbered_stack, checklist, big_stat, goal_progress, pro_tip,
  notification, name_tag, follow_cta, progress_bar, hook_banner, location_tag, sound_on, countdown + the four looks
  and fonts. Fixes found by rendering: `map-pin` icon crashed Remotion (now `pin`, test checks every icon), list
  over the face (now under the lowest chin), notification in the top band, hook banner overflow, countdown on the
  banner, bars pink (BarEl paints `gradient`, not `fill`). Not built yet (HQ shows "Soon"): the other 34 pack items
  and save_prompt (built, never seen in a check render).
- **Graphics batch 2 (2026-12-13, tested):** step_progress ("step one / first step"), countdown_hero ("number three
  … number one"), before_after_stat ("from 40 to 120 homes"), ab_bars (two figures, same unit, within 8 s; bars
  labelled with the speaker's words before each figure), kpi_card (a figure next to up / grew / down …),
  event_card (a weekday or month the speaker names), search_bar (the hook question typed, first 8 s), speaker_id
  (the client's name + role; one name card, not two), and save_prompt now seen in a render. A graphic's hold ends
  where the next detected moment starts (>= 0.6 s after its last item) so close moments don't block each other.
  Check renders v42 (match) / v43 (pp_hype), demo items labelled, script `check/v2/graphics_check2.py`.
  Still "Soon": 26 pack items (tier list, do/don't, timeline, swipe stack, podium, tabs, strike list, icon grid,
  highlight bars, growth line, donut, gauge, sparkline, 100 % bar, leaderboard, pictogram, quote, social post,
  comment reply, chat thread, product, star review, callout, chapter card, logo bug, branded wipe).

### Face Tracking effect (2026-12-13, PC session) - **tested**
Owner: "For Effects > Camera, shouldn't we have Face Tracking … what we built on the Bold style on the Hormozi
video". New Editor effect `face_track` (camera): the Bold reel's stabilizer look, `lock_face {at:[0.5,0.44],
smoothing:0.4}` added after every other camera move (`recipes/effects.py`). `Ctx.enable_face_lock()` (run by
`styles.base.build` before the captions) computes / reads the cached nose path per source and each clip's base zoom
exactly as the render does (`lock_zoom_needed`), and `Ctx.head()` then answers where the head is AFTER the lock, so
big words and chin captions stay lined up with the centred face. Skipped with a note for Swiss Split / KB Fast and
for footage with no trackable face. Check: hormozi-dialed base v3 + Bold look custom captions, v42 (face tracking,
zoom 1.26) vs v43 (without): the face holds one centred spot in every frame. Preview card from v42
(`scripts/previews_manifest.json`). Tests: `tests/test_face_track.py`.
- **Graphics batch 3 (2026-12-13, tested):** strike_list ("not about X, it's about Y"), do_dont ("don't X …
  instead Y"), icon_grid (picked; up to 4 items), podium_top3 (picked; a 3-2-1 countdown), donut ("40 percent of
  buyers"), gauge ("9 out of 10"), pictogram ("1 in 5 people"), quote ("my client said …", credited), chapter_card
  ("part one / part two", top band), branded_wipe (picked; an accent band across up to two jump cuts). Fixes from the
  renders: icon grid / podium need >= 0.15 of the frame under the lowest chin, else they fall back to the numbered
  list / countdown card (close-ups); the podium sits on a dark card (it vanished on a white backdrop); every card in
  the chest band is placed under the LOWEST chin while it is up, and running-caption words under it step aside
  (still in the SRT/VTT) - on mid shots they peeked out behind the card; gauge / donut rings enlarged; a month alone
  is no date card; quote credits stay in their sentence. Check renders capsys-test v44/v45 + hormozi-dialed v44/v45,
  script `check/v2/graphics_check3.py` (demo items labelled). Still "Soon" (16): tier list, vertical timeline, swipe
  stack, tabbed categories, highlight bars, growth line, sparkline, 100 % bar, leaderboard, social post, comment reply,
  chat thread, product, star review, callout, logo bug.
- **Graphics last batch (2026-12-13, tested):** tier_list ("X is S tier"), vertical_timeline (years said in order),
  tabbed_categories ("if you're a buyer … if you're a seller"), swipe_stack (picked; list as swiped cards),
  highlight_bars / leaderboard (3+ figures, same unit, not rising; leaderboard when picked), growth_line /
  sparkline (3+ rising figures; sparkline when picked), stacked_100 (2-3 percentages adding to ~100), social_post
  ("someone posted …"), comment_reply ("a viewer commented …"), chat_thread ("a client texted me … and I said …"),
  logo_bug (picked; the client's Brand Assets logo top-left, HQ sends `brand.logo_url`, `p1m job recipe` downloads
  it). Fixes from the renders: nested card ids must be unique (swipe stack), leaderboard labels clipped the bars,
  the growth line now says what it measures, a chat message stops where "and I said" starts. Check renders
  hormozi-dialed v46-v49 (`check/v2/graphics_check4.py`, demo items labelled).
  **Not built (stay "Soon" in HQ), on purpose:** product (needs a product photo), star_review (needs real reviews;
  the pack says only use real ones) - HQ has no input for either yet; callout (needs a point picked in the frame).
  45 of 48 Purple Pack graphics are live.
- **Product card + Star review (2026-12-13, tested):** HQ's Graphics step now asks for them (owner: "Yes, add
  inputs"): a product photo uploaded to the client's own footage folder (`<uid>/<draft>/_graphics/product.*`), a name
  and a short line; up to three real reviews (text, name, 1-5 stars). HQ signs the photo into the payload
  (`graphics_media.product_image_url`), `p1m job recipe` downloads it. The product card shows when the speaker names
  the product (first word of its name), else once near 25 %; reviews show on "reviews / rated / testimonial", else
  at 40 / 60 / 80 %, 3.5 s each, never overlapping other cards. Check render hormozi-dialed v50 (demo photo = a frame
  of the owner's kickboxing reel, demo reviews). 47 of 48 pack graphics live; only Circle & Arrow Callout stays
  "Soon" (it needs a point picked on the frame).


## Virality checker reel measurement (2026-12-13, HQ research engine)
- `p1m/jobs/research.py` + `Worker.research_once()`: when the studio PC has no edits, it claims one `analyse_reel` job from
  HQ (`/api/public/research-claim`, same machine token), downloads the Meta-provided video (Meta CDN hosts only, ≤200 MB),
  measures facts only — duration, ffmpeg scene cuts, faster-whisper `large-v3` transcript (no VAD, no prompt, so the
  opening words are kept), spoken hook (first sentence, ≤6 s / 25 words), words per minute, OCR on-screen text — deletes
  the video, and posts the facts to `/api/public/research-result`. HQ keeps these facts apart from AI hypotheses.
- Tested: `tests/test_research.py` (11), plus a real public reel measured end to end on this PC (78 s reel, ~110 s,
  cache folder empty afterwards). Status: tested locally; live loop pending HQ deploy.

## Client edits on Modal (2026-12-15, with HQ `src/lib/editor/modal-dispatch.ts`)
- `cloud/modal/`: `app.py` (start / watch / edit), `edit_runner.py` (one edit: limits, clean environment, redacted logs),
  `deploy.ps1`, `README.md`. `scripts/setup_cloud.sh` has a `P1M_GPU=1` mode (CUDA torch, GPU models).
- `p1m/jobs/worker.py`: client edits on the PC use `P1M_CLIENT_API_KEY` when set. `jobs.report` writes
  `last_report.json`, which tells the runner how a job ended.
- Status: **partial**. Tested with a fake Claude, HQ and Modal (`tests/test_modal_runner.py`, `tests/test_jobs.py`; the
  watcher tests need `cloud/modal/.venv` and `--noconftest`). Never built or run on Modal: needs the owner's account
  and API key. Pending there: image build, CUDA Whisper, process isolation, HDR colour, real time and cost per edit.

## White Page + Slate Night (2026-12-16, owner-picked reel DgvrvehgLng)
- New skills `white-page` (captions, page cuts, animation; builder in `build/`) and `slate-night` (grade only, LUT fitted per
  project). New text move `reveal_up` (schema, `remotion/src/anim/motion.ts`, registry) and `library/textures/white_page.png`.
- Tested: 26 s rebuild of the reel compared frame by frame, plus the 32.7 s EyeFly clip with and without the grade;
  `tests/test_white_page.py`. Not tested: bright rooms or HDR with the grade, cloud render with the fallback fonts.
- Not built: the reel's split-screen section (measured in the skill), an HQ Editor option for either style.

## Caption quality gate (2026-12-19, after three test reels)
Found on the three YouTube test reels (TEST brand, sandwich captions): a misheard last word, small chest words, pale
colours on a white shirt, a word clipped by its own exit, a caption beside a chest word, two sentences in one line.
- **Speech:** 1.5 s of silence is added after the speech (a clip that stops on its last word was misheard), words invented
  in that silence are dropped, and on a GPU the model listens a second time. Words it was unsure of, or heard two ways,
  are stored as `review` in the transcript and settled with `p1m words <p> [--fix N "text"] [--keep N]`.
- **Sentence ends** now reach the layout (`ctx.words[i]["stop"]`): the caption track drops full stops, so lines could join
  two sentences in every style that groups its own lines.
- **Sandwich (`caption_system._sandwich`):** a chest word's capitals are at least 0.115 of the width tall (real font metrics,
  `kit.cap_metrics`) or the word is 0.62 wide, otherwise it goes
  behind the head with a note. `beats.extra.chest_top` sets where the free space starts. Running lines leave before it.
- **Custom captions:** when one chest word sits on something bright, all of them get a dark soft edge (`BRIGHT_SHADOW`); the
  chosen colour is never changed. Pale running words get the same treatment for the whole video (`_edge_small`). `kit.inside_moves` swaps moves that would push a wide word out of frame.
- **Gate:** `p1m/jobs/caption_check.py`, `p1m job captions <id> [--accept "reason"]`. `p1m job render` (final) and
  `p1m job deliver` refuse while a problem is open. Drafts and the owner's hand edits (`p1m job manual`) are not blocked.
- **Setup words over a word behind the head (2026-12-20, first cloud edit with the gate):** "I sold" was drawn across the
  top of a big "10". The big word was sized without room for them, and the check compared front words only with front
  words. Now a tall word shrinks from the top until they fit (`_with_setup`, at most 30 %, otherwise they run as a normal
  line before it) in Sandwich and Stacked, and the check compares front words with words behind the head too.
- Not covered by the check (by eye, in the p1m-cloud-job skill): a word over a moving hand, contrast after hand changes.

## Cutouts keep the cap (2026-12-20)
"CUSTOMERS" landed in front of a side-on cap: the tracker's person box sliced through the cap, and SAM 2 was only ~25 %
sure of it (on other clips it left the cap out altogether). `p1m/masking/hints.py`:
- **Pick:** on every prompted frame, five hints (the tracker's, a taller box, with or without face and chest points) are
  tried and scored on the head area. The tracker's hint stays unless another is clearly better; a taller box alone pulled
  in the Christmas tree on the holiday clips. 91 stored shots: 26 changed, all looked at, none worse.
- **Close-up pass:** frames where it loses part of the head fall back to the main mask.
- **Gate:** the render report lists `unsure_head` ranges. A word behind the head during one is a problem in
  `p1m job captions`, so it blocks delivery (it needs a render of that version first).
- Not caught by the gate: a hat left out with full confidence and by every hint. Corrected masks (`masks[].prompts`) are
  used exactly as given.

## Frame rate: the edit keeps the clip's own (2026-12-20)
Every plan used to start at 30 fps, so a 24 fps clip repeated every fifth frame and moved unevenly. `plan.delivery_fps`
now takes the rate most of the edit was filmed at (23.976, 24, 25, 29.97 or 30); 50, 60, 120 and 240 are halved until
they fit, odd webcam rates use the preset's 30. Saved timelines keep the rate they have.

## Retake detection: nothing goes unless it is said again (2026-12-19)
The old rule cut any sentence that looked 60 % like one of the next three, so it deleted lists, numbers, refrains and
chants. Replayed over 81 stored transcripts it marked 27 different pairs; 2 were real retakes. Now (`analysis/dialogue.py`):
- **Cut:** a broken-off start whose content words all come again, or a finished sentence of 6+ words repeated whole after
  a pause of 1 s or more with nothing new kept in between. On the same transcripts: exactly the 2 real ones.
- **Kept and listed** (`possible_retakes`, `p1m cuts <p>`): similar sentences where words would be lost or the pause is
  short. The editor decides.
- **Stutters:** only small words said twice ("the the") and content words without a comma; "go, go, go" and "20 20" stay.

## Text animation library (2026-12-22)
The owner's 64 text animations (rebuilt 1:1 from five reels, board in `Z:/Phase1Media-Editor/text-anim-library`) are a
text mode: `props.textfx = {in, hold, out, speed, accent, ink, tag, swap, seed}` on any `text` element.
- Renderer `remotion/src/elements/TextFx.tsx` (TextEl routes to it), catalogue + validation `p1m/graphics/textfx.py`
  (checked by the Element schema, so `add_graphic` / `update_graphic` / batch plans reject bad ids), registry
  `animation.text_fx`, `kit.word(..., textfx=...)`, docs in the p1m-motion skill §3b.
- Test card: `TextFxLab` composition (`textfx.lab(...)` writes `remotion/public/textfx-lab.json`); all 40 rendered and
  looked at frame by frame on a flat background. Tests: `tests/test_textfx.py` (TS/Python catalogue parity, validation).
- Status: ✅ on the test card and the EyeFly sample (PC). Modal: the first 40 deployed 2026-12-22 (f467fc3).
- **Set C (2026-12-22):** 24 more (C01-C24) from three more owner reels (DgF-5QUy84_, Df3BsGshhwq, DgsrNoEo9UT); the
  repeats of A/B were left out (Slot Machine, Shadow Pop, Spotlight, Rotating Word/Word Cube, Letter Bounce, Letterbox,
  Line Wipe, Scale Slam, Highlight Bars, Diagonal Slice, Zoom Through, Letter Cascade...). Circle Burst was skipped
  (the owner removed expanding rings) and the speed lines of Skew Slide were left out (no decorative lines). New in the
  renderer: block skew/scaleX, a `back` layer (behind the word, outside its transform), a flowing gradient paint and a
  canvas `reveal` mode. Test card + EyeFly sample v4 (`projects/eyefly-textfx/make_sample_c.py`): ✅ on the PC.
  Modal gets set C after the next push + `deploy.ps1`.
- Limits: `kinetic_stack` rows run out after about 15 s (hero use only); `circle_text` uses the first line only;
  `stroke_draw` draws with an SVG text stroke (the dash length is estimated, so some letters finish a little early);
  `weight_shift` needs a variable font; `count_up` counts the first number in the text; `pixel_break` and
  `dust_away` use the word's flat colour (a gradient becomes its middle colour); `slot_roll` lowercase letters with
  descenders are clipped by the cap-height window (as in the reference).

## Daily reel measuring on Modal for HQ auto-research (2026-12-24)
- `p1m/jobs/research_batch.py`: claims `auto_reel` jobs from HQ one by one with a batch token, measures them with
  `research.run` (one shared speech model, `reel_transcriber`) and posts results. Limits in the file.
- `cloud/modal/app.py`: `start_research` (label `p1m-measure-reels`, proxy auth) → `measure_reels` (L4 GPU, one at a time);
  `edit_runner.run_research` checks the payload and passes only a clean environment.
- Tested: `tests/test_research_batch.py`, `tests/test_modal_runner.py`; on the PC end to end against a local HQ (2 real
  reels, 55 s); a throwaway Modal app downloaded 6 of 6 public reels logged out (2-4 s each).
- First live run (2026-12-24): downloads and HQ worked, every transcript failed. The image's newer PyAV no longer accepts
  what faster-whisper's `decode_audio` passes; client edits on Modal use the same step. Fixed: `read_speech_wav` reads our
  own WAV (same samples), `::check` now transcribes a real file, and a reel without a transcript counts as failed.
- The cause: the image wasn't pinned. `scripts/constraints.txt` now holds the studio PC's exact versions; `setup_cloud.sh`
  installs them and `scripts/pin_versions.py --check` (also in `::check`) fails when the cloud differs.
- On-screen text is read from several frames at once (`ocr_frames(workers=)`): same result, less time.
- Live on Modal since 2026-12-24 (6cba81d), `::check` passed. Compared PC and Modal on two owner clips and one reel, run the
  way an edit runs: same words, word times within 0.02 s. The second listen flagged 3 more doubtful words in one clip, OCR
  differed in 2 of 25 texts; the cause was ffmpeg (6.1 there, 9.1 on the PC).
- `setup_cloud.sh` now installs ffmpeg 9.1 too (pinned build + checksum). On Modal, sound and frames are then identical to the
  PC's, and iPhone HDR footage has the same brightness (mean 137.23 vs 137.25; with 6.1 it was 146.5, the known "brighter").
  Live since 2026-12-24 (3eaf861), `::check` passed. Same draft render of an HDR clip on both: same length, framing, sound
  and brightness (142.6 vs 142.8). A full client edit on this image has not run yet.

## Every Word captions (2026-12-27, owner-picked reel DhVen0MRmFy)
- New text mode `props.everyword` on `text` elements: `remotion/src/elements/EveryWord.tsx` + `p1m/graphics/everyword.py` (tones from one
  brand colour, validation, `word(...)`). Letters recolour the picture through a backdrop filter; motion blur is drawn as sub-frame copies
  inside the letter mask. Keep opacity, filter and blend modes off its parents, or the recolouring stops working.
- Font family `P1M Everyword` (`library/fonts/everyword`, built from Montserrat by `scripts/make_everyword_font.py`, OFL). Outfit and Urbanist
  (OFL) were added too, as runners-up.
- Automatic layout `p1m/recipes/everyword.py`, caption placement `every_word` in `caption_system.py`, new option `brand_colors` (1-3).
- Sounds: 11 CC0 synths `library/sfx/ew_*.wav` (`audio_sfx.py`), mapping `sound_rules.EVERY_WORD`.
  Owner after a real edit (2026-12-27): the 00:08 click on every white caption (−11 dB; at −19 the voice hid it on that edit) and both Page 2
  whooshes in turn on every 2nd to 4th big word (`every_word_big`, −10 dB); the other big words keep the soft whoosh.
  Same day: payoff words get a Page 2 whoosh instead of the glass ding (the `ew_ding_*` files stay in the library, unused by the style), and
  `render/audio.py` `smooth_end` fades out every effect that would stop hard (all styles, tests in `tests/test_smooth_end.py`).
- `caption_check.py` knows the style: tucked words are fine, clipped or too-short ones are not. Tests: `tests/test_everyword.py`.
- Found while grading the test clip: HLG proxies have bluer, lighter shadows than the originals (b* -8 vs -2, L 15 vs 10 on a black
  shirt). Fit colour-correction LUTs on frames of the originals run through `hdr_to_sdr_chain`, not on proxies or drafts.
- Every Word tilt (2026-12-27, tested on the Legacy Membership clip): the hook word swings +7 to -7 degrees (it was only in the
  reel rebuild before), every other big word 3 degrees each way in turn (owner picked this over reel-exact), white words in front.
- Every Word rules (2026-12-29, after the first cloud edit hid small words behind a cap; owner: "just fix the rules for the style"):
  - `masking/outline.py` + `Ctx.outline`: SAM 2 cuts the person out of 4 stills a second before the captions are placed (about 30 s once for a
    29 s clip on the studio PC, then cached; graphics card only, a CPU host keeps the tracker's estimate). The tracker's box cuts through caps.
  - White words are never behind the head, hair or cap: beside it, else the group rises, else it gets up to 24 % smaller, else that word goes in
    front of the hat or hair, never of the face. Quick words are up at least 0.35-0.6 s. A small word near its entry side travels less.
  - `hidden_words` in the render report (measured on the real cutout); `p1m job captions` stops on those, on words the edge cuts while they come
    in, and on ducking music (`update_music {"steady": true}`; the recipe does it for a track that is already there).
  - Tested without rendering a video: on the real cutout of the cloud edit the old timeline shows 5 hidden words, the clipped "I'll" and the
    ducking; the new layout shows none. The holiday promo's words come out clean without the hand-made fixes of v49. Not yet run: a full
    render with the new rules, and Modal. The music level itself is still the editor's choice (nothing measured or approved for client edits).

## Engine releases (2026-12-29)
- Why: the Every Word rules were on GitHub but not on Modal, and the PC's worker said `db858be` while its jobs used the development folder.
- `p1m/release/`: `core.py` (manifest, private files by checksum, health, "may this job run here"), `pc.py` (engine-runtime, launcher),
  `smoke.py` (three real test videos). `release/manifest.json`, `release/assets.lock.json`. CLI: `p1m release ...`.
- `cloud/modal`: a release gets an app of its own (`P1M_RELEASE_SHA`), `health` and `smoke` run inside the rented computer, and `start` never
  starts the same try twice. `release.py` stages, checks and registers. GitHub Actions: `engine-ci`, `engine-release`.
- The worker reports the version it really runs, follows HQ's active release between jobs, and hands back jobs it can't make exactly.
- Status and what was really run: docs/RELEASES.md and the section's test list in `tests/test_release.py`, `tests/test_modal_runner.py`.
- **Really run on 2026-12-29:** three test videos on Modal (0a0204f) and on the PC copy (578fc5c); a throwaway style that only existed on
  branch `test/release-drift` rendered on Modal from its commit alone; a whole edit through a local HQ and the real launcher (claim, render,
  deliver, all with the same version), with another release made active halfway: the edit finished on its own version.
- **Found by doing so:** Remotion packages only load from a folder called `node_modules`; Modal's file list spells its field `filename`;
  Linux measured words with another spacing engine than Windows, so captions sat slightly elsewhere on Modal (now the same one).
- **Known, not fixed:** Every Word can put a front group over the mouth on close shots (render warning only, `p1m job captions` lets it
  through; the same warning also fires for harmless words on a beard, so it can't simply block). Python 3.10 on the PC is no longer
  supported from Modal's tool 1.7 on.

## Glass captions and hologram graphics (2026-12-31, owner-picked reel Dd76h-2RpSv)
- Same letters as Every Word (`props.everyword`) with new, optional keys: `quick` (comes in within a few frames), `texture` (drifting smoke
  inside the letters over flat backdrops) and the exits `whip_up`, `blink`, `shrink`, `fade`, `pass`. Every Word's own plan is unchanged
  (compared with release 771111c on the synthetic talk) and the new keys do nothing when they are absent.
- `P1M Everyword` got SemiBold, Medium and Light. `scripts/make_everyword_font.py` also rewrites Bold and ExtraBold: put those two back from
  git afterwards, so released styles keep byte-identical fonts.
- Moving light behind a word (`props.everyword.rays`, `remotion/src/elements/WordRays.tsx`): the glyphs blurred away from a travelling light,
  fitted on the reel's "real estate" (owner: not a lens flare, not too strong). Replaces the old `beam` graphic. Tested on the rebuild intro
  (position, width and strength compared frame by frame); the recipe puts it on the first big word of every edit (owner). Tested 2026-12-31 on the
  holiday clip and two talking clips; layout and timing checked on seven. Close shots: groups take turns instead of overlapping.
- New `props.hologram` on `fx` elements: `remotion/src/elements/Hologram.tsx`, `remotion/src/holo/` (61 glass models built in code, drawn on
  the CPU, no WebGL and no downloads), `p1m/graphics/hologram.py` (spoken words -> graphic, validation).
- Automatic layout `p1m/recipes/glass.py`, placement `glass`: colours by meaning, white words in two weights, lines that run one word at a
  time, holograms in the largest free space next to the person (`free_space`), "comment X" button, sounds `sound_rules.GLASS` (11 CC0 synths
  `library/sfx/gl_*.wav`). No tilt, no perspective and no corner exit (owner: no tilted captions).
- `caption_check.py` and `hidden_words` know quick single words. Smoke test case `glass`. Tests: `tests/test_glass.py`.
- Really rendered: the reel's own captions rebuilt on black next to the original, and the holiday promo in full quality on the PC.
- Not run: Modal, HQ, a client-style edit from start to finish, and most of the 61 models on real footage. `route`, `cash`, `growth` and the
  comment button were only seen in the rebuild on black. Which word gets a hologram is a word list, so words with two meanings can pick wrong.
