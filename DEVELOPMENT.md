# DEVELOPMENT.md — status, decisions, known issues, continuation point

Requirements: [MASTER_SPEC.md](MASTER_SPEC.md) (owner's original spec, verbatim). The **Master spec checklist** below
is the authoritative status; the older "Phase 1 checklist" further down keeps the detailed test evidence.

Last update: 2026-11-24 (session 2, local Windows editing machine) — Phase 1 verified on real hardware,
GPU stack installed, Windows port fixed, render optimised, MASTER_SPEC restored and audited; session 3: first
real-footage test, HDR→SDR, editorial caption typography. **75/75 tests passing** (`pytest -q`, ~45 s).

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
| Remotion + React/TS for compositions | 🟡 | Preview composition (clips, camera, captions, audio) compiles + renders and matches engine frames; **no motion-graphics compositions yet** (§7) |
| Official Remotion agent skills | ✅ | 15 skills installed in `remotion/.agents/skills` (junctions in `remotion/.claude/skills`), v4.0.547 |
| Official Remotion Claude Code plugin | ❌ | Separate user-level install (Claude desktop: Customize → Plugins → "remotion", or `claude plugin install remotion@remotion`) — owner's choice |
| FFmpeg / FFprobe | ✅ | FFmpeg 9.1 full build; probe, proxies, decode, encode, libass, LUTs, loudness |
| Faster-Whisper word timestamps | ✅ | large-v3 fp16 CUDA, 30 s in 6.9 s |
| SAM 2 | 🟡 | Installed, both checkpoints GPU-benchmarked, tracked a subject through 90 frames; **not integrated into the engine** (§6) |
| OpenCV / MediaPipe tracking | 🟡 | OpenCV used for camera warps/contact sheets; **no face/subject tracking** (MediaPipe not installed) |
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
| Detect subjects, faces, positions | ❌ | Phase 2 (`p1m/analysis/tracking.py` planned) |
| Track subject movement | ❌ | Phase 2 |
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
| Saved, reusable style profile | 🟡 | `styles/reference_style_v1.json` (hand-built from the analysis; not yet consumed by the planner) |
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
| Kinetic typography | 🟡 | Word-by-word reveal + blur-to-focus + stacked mixed-size lines ✅; no per-word motion paths yet |
| Sliding and rotating text | ❌ | — |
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
| Avoid covering faces (subject tracking) | ❌ | Needs §2 tracking |
| Custom-designed feel | 🟡 | Editorial style built from owner's references and tested on real footage; awaiting owner review |

### §6 Subject masking and depth compositing
| Requirement | Status | Evidence / gap |
|---|---|---|
| Layer stack: footage → graphics → subject → captions/graphics | 🟡 | `timeline.layers` field exists in the schema **but the renderer ignores it** (schema-only) |
| Person / object segmentation | 🟡 | SAM 2 verified standalone on GPU; no engine module |
| Temporal tracking, edge refinement, feathering, temporal smoothing, occlusion | ❌ | — |
| Manual correction (keyframes, points, boxes) | ❌ | SAM 2 supports point/box prompts; not exposed |
| Cached masks; transparent foreground or mask sequences | ❌ | `masks/` directory exists, nothing writes it |
| Masks stay aligned through zooms/crops | ❌ | Design: apply the same per-frame affine as the footage (visible-window crop already tracks the offset) |
| Flag bad masks → foreground-text fallback | ❌ | — |
| Text behind subject ("LUXURY behind the agent") | ❌ | — |

### §7 Motion graphics & VFX library — all ❌
Headlines, lower thirds, callouts, arrows/pointers, underlines, shapes, counters, price displays, property feature
overlays, location labels, image/B-roll overlays, split screens, floating elements, PiP, light flashes, directional
blur, mask reveals, swipe / match-cut / whip-pan transitions, logo animations, CTAs: **none built**. The timeline has no
`graphics` or `transitions` tracks yet.
| Requirement | Status | Evidence / gap |
|---|---|---|
| Effect registry (definitions, params, use cases, limitations, preview examples) | ✅ | `effects/registry.json` (20 entries: camera, captions, audio, colour) with showcase preview times; test_registry. Needs entries for every new effect |

### §8 Sound design
| Requirement | Status | Evidence / gap |
|---|---|---|
| Whooshes, pops, impacts/bass hits | 🟡 | One self-made CC0 asset each — library is a starter set |
| Clicks, transition, text-animation, camera-move sounds | 🟡 | Covered only by tags on those 3 assets |
| Risers | ❌ | No asset, no riser placement logic |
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
| Auto-suggest SFX from visual + emotional context | ❌ | Only rule today: impact on emphasis punch-ins (preset) |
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
| Subject masks, motion graphics, transitions | ❌ | No schema tracks yet |
| Colour grading | 🟡 | LUT fields only |
| Layer ordering | 🟡 | Schema field, not used by the renderer |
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
| Individual effect previews | 🟡 | One showcase video covers camera + caption effects; no per-effect preview command |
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
| CLI: generate masks | ❌ | Needs §6 |
| Caching: transcription, analysis | ✅ | Cache keys include fingerprint + params |
| Caching: masking | ❌ | Needs §6 |

### §14 Development requirements
| Requirement | Status | Evidence / gap |
|---|---|---|
| Modular architecture | ✅ | media / analysis / timeline / captions / render / plan modules |
| Phased, verified stages | ✅ | Phase 1 verified; Phase 4 performance work started early (render 2.2×) |
| Automated tests + sample compositions per major feature | 🟡 | 62 tests for Phase 1 features; sample compositions only via demo/showcase |
| Effect showcase video | 🟡 | Covers Phase 1 effects; must grow with each phase |
| Development checklist | ✅ | This section |
| DEVELOPMENT.md / CLAUDE.md maintained | ✅ | |
| Git checkpoints per milestone | ✅ | Repo initialised 2026-11-24 (branch `main`, baseline `9662d13`). Commit after every verified milestone. No remote configured |
| Continuation point documented | ✅ | Bottom of this file |

### §15 Final deliverables
| Deliverable | Status |
|---|---|
| Functional local engine | 🟡 Phase 1 scope |
| Source + config | ✅ |
| Reusable effect components | 🟡 camera/caption/audio only |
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

## Continuation point
Session 2 finished environment + verification, restored MASTER_SPEC.md and audited it (Master spec checklist above).
Git repo on `main` (baseline `9662d13`, repo-local author "Phase1Media"); commit after each verified milestone. Next:
0. Ask the owner for the missing "future web application integration" section (referenced but not in MASTER_SPEC.md).
   Get owner feedback on the `img0088-test` v11 edit (editorial captions) before tuning `luxury_agent_reel` further.
1. Run one **real agent clip** through ingest → transcribe → analyze → plan → render (needs user footage), and a real
   Sony S-Log3 clip through ingest (embedded-XML / heuristic detection still 🔵).
2. Phase 2 step 1 — face/subject tracking: `p1m/analysis/tracking.py` (MediaPipe Tasks face detector, Apache-2.0
   model download, or OpenCV YuNet), `tracks` in analysis reports, drive `reframe.focus`, zoom anchors, caption position.
3. Phase 2 step 2 — SAM 2 masking module `p1m/masking/` (prompt from face track, cached mask sequences in
   `projects/<p>/masks/`, feather/temporal smoothing, quality flags) → text-behind-subject. SAM 2 is installed and
   benchmarked; use `ensure_cuda_dlls()` before import, bf16 autocast, `offload_video_to_cpu=True`.
4. After the NVIDIA driver is ≥ 610: NVENC draft encoder (Phase 4 item), gated by `env.gpu.nvenc_available()`.
The 7 colour looks, the 7 presets and the full motion-graphics list are now in MASTER_SPEC.md §7, §9 and §11.
