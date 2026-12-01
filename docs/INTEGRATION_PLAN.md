# Phase1Media integration plan: open-source upgrade + cloud move

Status: **proposed for owner approval** (2026-11-26). Nothing from the audited repos has been installed or run. All
repos were read through GitHub files and the API only.

**Creative authority (unchanged):** the owner's Figma "Editing style training board" (transcribed in
`.claude/skills/premium-reel/references/figma_board.md`), the `premium-reel` skill and the owner's confirmed preferences (memory: recipe-C blend, real tap/chime
SFX, varied word moves, minimal listicles). Imported skills improve **execution only**. They never override the
style rules.

**Owner decisions (2026-11-26):**
- **Runtime:** Claude Code cloud routine, plus a GPU burst only if it's free (see the budget note).
- **Code:** a private GitHub repo.
- **Budget:** no paid services.
- **Apps:** must stay compatible with both Lovable apps, Phase1Media Editor and Phase1Media HQ.

---

## 1. Current state (audit)

### 1.1 Engine `p1m` (Z:\Phase1Media-Editor\phase1media, git `main`, no remote)
- **Stack:** Python 3.10 (numpy, opencv, pydantic, click; optional faster-whisper, torch, SAM 2), Remotion 4.0.547
  with React 19, and FFmpeg with libass.
- **Tested capabilities** (DEVELOPMENT.md):
  - ingest, probe and proxies; transcription (faster-whisper large-v3, word timestamps);
  - silence, filler and retake detection and pacing;
  - a versioned JSON timeline with ops, batch plans and phrase anchors;
  - camera keyframes, punch-ins and reframe;
  - libass and Remotion captions;
  - graphics primitives and 40+ registry effects, CSS blend modes and motion presets;
  - SAM 2 text-behind-subject;
  - face, point and quad tracking;
  - CC0 SFX cues, music ducking, loudness and render QA.
- **Gaps against the owner's list:**
  - clip-to-clip transitions and speed ramps (no overlap model yet);
  - beat-synced cutting (beats are detected but not used for cuts);
  - automatic B-roll placement;
  - 3D (three.js) graphics;
  - a proper light-leak/flare component;
  - automatic reference style extraction (done by hand so far);
  - licensed real-SFX sourcing;
  - segment-level render cache;
  - cloud execution.
- **Runtime today:** the owner's PC (RTX 3070 Ti). Models live in `models/`, outside git.

### 1.2 Lovable apps
- **Phase1Media Editor** (TanStack Start, Supabase auth, storage bucket `footage`, Drizzle):
  - "Create Video" uploads clips and fires a **Claude Code routine** (`CLAUDE_ROUTINE_FIRE_URL`) with a JSON
    `video_edit` job: signed URLs, style, settings, direction, and optional `revision` with the previous video.
  - The cloud session reports stages (footage → references → editing → rendering → completed/failed) to
    `edit-progress` and uploads the MP4 through a one-time `edit-output` URL.
  - **The cloud runtime contract already exists; the engine just isn't in it yet.**
- **Phase1Media HQ**: an ads manager with a brand assets library. It needs read access to finished
  edits, not editing.

---

## 2. Repository verdicts

| Repo | What it is | License | Verdict | Why |
|---|---|---|---|---|
| yt-dlp/yt-dlp | downloader CLI | Unlicense | **ADOPT (CLI)** | reference/B-roll ingest by URL; only for content we have rights to or private study; repo bans AI contributions (we only *use* it) |
| openai/whisper | ASR model + lib | MIT | SKIP | p1m's faster-whisper uses the same weights, faster and lighter |
| kajisho5/ffmpeg-skill | skill + MCP, 42 ffmpeg tools | MIT | **ADAPT** | borrow platform delivery `check`, `verify`-after-write and `--timemap`; don't run a 2nd edit stack |
| ychoi-kr/claude-ffmpeg-skill | ffmpeg recipe text | MIT | SKIP | generic, stale, nothing new |
| kurbaitaev/ghost-editor | talking-head → reel skill | MIT (assets restricted) | **ADAPT (ideas)** | take-selection + blink-safe cut rules; stack is macOS-bound + paid APIs |
| AgriciDaniel/claude-shorts | longform → shorts | MIT | **ADAPT** | segment-scoring rubric + sentence-aware boundary snapping → `p1m clips` op |
| CloudAI-X/threejs-skills | 13 three.js r186 skills | MIT | **ADOPT (skill)** | current, popular, docs-only; pair with `@remotion/three` |
| Impertio-Studio/Three.js-Claude-Skill-Package | three.js skills | MIT | SKIP | older dup; its CLAUDE.md carries agent "standing orders" (prompt-injection hazard) |
| iart-ai/motion-skills | hub → 19 packs | MIT (hub) | **ADAPT** | shader/particle + stagger recipes only; hub is a funnel to a paid service |
| Barty-Bart/motion-graphics | 6 skills, spring morph engine | MIT (+OFL/ISC/CC0 assets) | **ADAPT** | port spring `track/vis` morphs, transition grammar, beat-grid rules into Remotion components |
| mattypark/Motion-graphics-skill | motion playbook | **none (all rights reserved)** | SKIP | no licence; install URL 404s (supply-chain risk). Re-implement ideas only |
| LPengYang/MotionClone | diffusion research model | **none** (+SD1.5 RAIL) | SKIP | no licence, ~45 GB VRAM, 512 px, pickle loads |
| heygen-com/hyperframes | HTML/GSAP video framework, CLI, Studio, cloud adapters | Apache-2.0 | **ADAPT → evaluate** | strongest Remotion alternative (no company-licence question, Lambda/Cloud Run adapters, player web component); prototype before any switch |
| zhuyansen/awesome-claude-video-skills | awesome-list | CC0 | **source list** | the picks below still need their own audit |
| Leonxlnx/earshot | SFX resynthesis lib + `real-sound` skill | MIT | **ADAPT** | port the licence policy, manifest and audit schema; don't use `make` for hero sounds (it's synthesis, which the owner rejected) |
| Clipwing/skills real-sfx | real-SFX placement scripts | **none** | SKIP code | no licence, no sounds; re-implement typing/peak-alignment ideas |
| Openverse API | CC media search | API (free, anon 100/min, 1000/day) | **ADOPT** | real-recording search with `license=cc0,by`; re-verify on the landing page |

Second-round candidates from the awesome-list (still to be audited before use):
- `nexu-io/openmotion` (Apache-2.0, reference → editable motion);
- `ZiadAbdelkarim/beat-synced-edit` (MIT, beat → cuts);
- `erduo1998-cell/erduo-broll-loop-engineering` (MIT, SRT-driven B-roll);
- `0xpratzyy/subtle` (MIT, animated captions);
- `Vibha-Ramprakash/claude-video-effects` (MIT);
- `kmilo93sd/agent-video-editor` (MIT, 128 CC0 sounds).

**Excluded on licence:** `pireel` and `OpenChatCut` (AGPL-3.0: copyleft risk for a hosted service), and
`mrpaidsocial-video-editor-agent` (no licence).

---

## 3. Capability map (owner's list → how it's delivered)

| Capability | Today in p1m | Upgrade (source) | Phase |
|---|---|---|---|
| Reference analysis & style extraction | manual analysis (11 reels done), contact sheets, spectra | `p1m analyze-ref`: scene cuts, 4 fps sheets, OCR'd text events, colour/type sampling, transient/SFX map (side channel) → style JSON + findings.md; yt-dlp ingest; openmotion/`/reverse-any-video` evaluated | P5 |
| Kinetic typography | hero/support/micro tiers, spans, motion presets, varied moves | spring morph + stagger recipes (Barty-Bart, iart), registry of reusable "move" components | P4 |
| Word-level animated captions | reveal/word/karaoke, libass + Remotion | keep; add per-word SFX sync (already), `subtle` evaluated | – |
| Custom fonts, blend modes, styling | fonts library, CSS blends, recipe C | package recipe C as a registry effect `colorized_difference` | P2 |
| Text-behind-subject | SAM 2 masks, cached | CPU-friendly SAM 2.1 small/tiny path for cloud; mask cache in storage | P0/P3 |
| Subject segmentation & masking | SAM 2 large (GPU) | SAM 2.1 small on CPU (cloud default), large via optional free GPU | P0 |
| Motion tracking | face/point/quad tracking | keep | – |
| Transitions & speed ramps | 1-frame flash/whip via graphics only | timeline **overlap model** + transition registry (whip, zoom, flash, shader wipes à la HyperFrames catalog) + speed-ramp clip property | P4 |
| 2D & 3D motion graphics | 2D primitives | `@remotion/three` layer + threejs-skills; flare/light-leak component (anamorphic streak + starburst + bloom) matching the owner's "Thanksgiving" reference | P4 |
| Automatic B-roll placement | none | transcript-noun → owner media library match (+ optional licensed stock) with rights manifest; claude-shorts snapping | P6 |
| Automatic sound design & sync | event-based SFX cues, CC0 synth | **real recorded, licence-verified SFX** (Openverse + BigSoundBank CC0) with manifest/credits; tap-per-word, chimes on peaks, risers into hits | **P1** |
| Music beat sync | beat detection exists | beat grid → cut snapping + SFX quantize (beat-synced-edit ideas) | P4 |
| Live previews | Remotion Studio (local) | **in-browser preview in the Editor app** via an embeddable player reading timeline JSON + proxy (Remotion Player or HyperFrames player; licence decision) | P7 |
| Editable compositions | versioned timeline JSON + ops | expose timeline + revision ops to the Editor (revision = new version, not a rebuild) | P7 |
| Efficient final rendering | full composite per render | **segment render cache**: hash each shot range (plate + graphics + audio) → re-encode only changed segments, concat; cached proxies/masks/transcripts | P3 |

---

## 4. Cloud architecture (no paid services)

```
Lovable Editor ──(upload)──▶ Supabase storage `footage`
      │ fire routine (existing contract)                     ▲ edit-output upload
      ▼                                                       │
Claude Code cloud routine (Linux container, CPU)              │
  1. clone private repo `phase1media` (engine + .claude/skills)
  2. setup.sh: apt ffmpeg, python3.11 venv (CPU torch), node 22, chrome-headless-shell, fonts
  3. model fetch (cached per container): faster-whisper medium int8, SAM 2.1 small (HF, Apache-2.0)
  4. p1m pipeline: ingest → transcribe → analyze → plan (premium-reel skill) → timeline ops → render → QA
  5. cache intermediates → Supabase storage `p1m-cache/<content-hash>/…` (transcripts, masks, proxies, segments)
  6. progress callbacks + final upload (existing contract)
Lovable HQ ── reads finished edits from Editor storage/DB (shared Supabase or signed links)
```

**Budget note.** You chose "GPU burst" but also "no paid services", so the default is **CPU-only**. Estimates for a
30 s reel on a CPU container:
- Transcription: about 1 min (medium int8).
- SAM 2.1-small masks: about 5–12 min for the masked ranges only. Masks are cached, so revisions reuse them.
- Render: about 3–6 min with SwiftShader Chrome.

These are estimates, to be measured in P0. A free-tier GPU is possible later only if you sign up for one yourself
(I can't create accounts or handle credentials). It would be wired so that it's never required.

---

## 5. Conflicts & resolutions

| Conflict | Resolution |
|---|---|
| Python 3.10 (p1m) vs yt-dlp ≥3.11 | move cloud runtime to **Python 3.11** (p1m deps all support it; local stays compatible) |
| torch CUDA wheels (local) vs CPU container | separate extras: `[gpu]` / `[cpu]`; SAM 2 + faster-whisper pick device at runtime (`p1m doctor`) |
| HyperFrames needs Node 22 + chrome-headless-shell; Remotion 4 fine on Node 22 | standardize **Node 22** in cloud; one Chrome (headless-shell) for both if HyperFrames is adopted |
| Two compositors (Remotion vs HyperFrames) | don't run both in production: P8 prototype → owner decision; until then Remotion stays |
| **Remotion licence** | Remotion is free only for individuals/companies with ≤3 employees; larger companies need a paid company licence. **Owner to confirm headcount**. If >3, HyperFrames (Apache-2.0) becomes the no-cost path |
| earshot pins numba/scipy versions | not installed as a dependency; only its licence/manifest *schema* is ported |
| AGPL / no-licence repos | excluded (pireel, OpenChatCut, mattypark, MotionClone, Clipwing code) |
| Impertio CLAUDE.md injection risk | not vendored; only CloudAI-X skills (MIT) copied, minus any agent "orders" |
| Openverse ToS (no scraping) | a few targeted queries per build, cached forever with manifest |

---

## 6. Commercial-rights policy (all third-party assets)
- **Allowed:** CC0, PDM, CC BY 2.0–4.0 (attribution recorded), and assets you own or supplied.
- **Rejected:** NC, ND, SA, Sampling+, "personal use", unknown or disputed.
- **Needs your sign-off first:** Mixkit, Pixabay and Pexels licences (they're neither CC0 nor CC BY).
- **Verification:** the licence is verified on the item's own landing page, never on an aggregator.
- **Manifest:** each asset is stored with a manifest (id, page URL, download URL, licence, licence URL, attribution,
  sha256, date checked). `CREDITS.md` and a caption credit line are generated automatically for CC BY.
- **Brand assets** (logos, Instagram/Zillow UI, comments) are used only when you supply them.

---

## 7. Phases (each ends with tests + a rendered check; status only changes after it's tested)

| Phase | Deliverable | Acceptance test |
|---|---|---|
| **P0 Cloud bootstrap** | private repo; `cloud/setup.sh`; CPU device paths; `p1m doctor --cloud`; routine runbook | a cloud session clones, sets up, and renders the existing `hormozi-dialed` timeline from cached inputs; QA PASS; timings recorded |
| **P1 Real sound design** | `p1m sfx-source` (Openverse + BigSoundBank CC0, landing-page licence check, manifest, credits); real phone-keyboard tap + real chime + riser sets; per-word tap with ±1 semitone variation | owner listens and approves the tap and chime; manifest validates; credits generated |
| **P2 Skills system** | `.claude/skills/phase1media-master` (router) + specialised skills: premium-reel (style authority), p1m-engine-ops (= the existing `phase1media-editor`, extended; name kept so existing references keep working), p1m-sound, p1m-motion, p1m-reference-analysis, **p1m-cloud-job** (Lovable job contract, added); recipe C as an effect. CloudAI-X three.js skills move to **P4** with the `@remotion/three` layer (docs for a layer that doesn't exist yet would mislead the editor) | router picks the right skills on 8 sample requests; recipe-C effect renders identical to the hand-built stack |
| **P3 Caching & incremental render** | content-hash cache for proxies, transcripts, masks; segment render cache + concat | a one-word caption change re-renders only the affected segment(s); output identical in the unchanged ranges |
| **P4 Motion upgrade** | flare/light-leak component (matches "Thanksgiving" ref), spring morph moves, transitions + speed ramps (overlap model), beat-snapped cuts, `@remotion/three` layer | showcase reel frames vs references; owner sign-off on the light leak |
| **P5 Reference analysis** | `p1m analyze-ref` producing a style JSON + findings like the 11 done by hand; yt-dlp ingest (rights-checked) | reproduces the measured values for 2 known references |
| **P6 Auto B-roll** | noun/phrase → owner library match + placement rules; `p1m clips` (claude-shorts rubric) | places B-roll on a test talking head; no unlicensed media possible |
| **P7 Lovable integration** | job payload v2 (style id, revision as timeline ops, cache keys), in-app live preview (player), HQ access to outputs | end-to-end job from the Editor app; revision touches only changed segments; HQ lists the output |
| **P8 Renderer evaluation** | timeline → HyperFrames HTML exporter prototype vs Remotion | same 10 s clip renders within tolerance; time/cost/licence comparison → owner decides |

**Order:** P0 → P1 → P2 → P3 → P4 → P5/P6 → P7 → P8. P1 can start locally right away, because it doesn't need the
cloud.

---

## 8. Decisions (answered 2026-11-26)
- **Repo:** private `github.com/rorodzn-web/phase1media-engine`, branch `main`.
- **Remotion licence:** the owner is a solo operator ("only me"), so the free Remotion licence applies (≤3 people).
  Remotion stays the compositor, and P8 (HyperFrames) is an optional comparison, not a licence requirement.
  Re-check this if the team grows past 3.
- **Plan approved,** P1 started; the real tap is approved and the chime/riser still need another pass
  (see memory: premium-reel-owner-preferences).

### Original decision list
1. **GitHub:** `gh` isn't installed here, so either create an empty private repo and send me its URL, or install
   GitHub CLI and sign in yourself. Sign-in is yours to do.
2. **Remotion licence:** does Phase1Media have more than 3 employees? If so, Remotion needs a paid company licence
   and HyperFrames (P8) becomes the free path.
3. **Downloads:** may I download the shortlisted CC0 sound files (BigSoundBank / Freesound CC0 pages, a few hundred
   KB each) for P1? I'll name each one before downloading.
4. **Optional:** allow the Mixkit/Pixabay licences for stock SFX/B-roll? (No by default.)
5. **Optional:** register an Openverse API token yourself for higher limits (free).
