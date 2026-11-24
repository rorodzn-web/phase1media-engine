# Phase1Media — local AI video editing engine

Turns raw camera footage into edited, captioned, mixed social videos, driven by a versioned JSON timeline
that Claude Code (or you) edits. Everything runs locally with open-source tools; no paid APIs.

**Status: Phase 1 (foundation) implemented and tested.** See [DEVELOPMENT.md](DEVELOPMENT.md) for the
exact feature checklist, including what is not built yet.

## Install

Requirements: FFmpeg 6+ built with libass and libx264, Python 3.10+, Node.js 20+ (only for Remotion Studio), git.

```bash
# macOS / Linux
./scripts/setup.sh
source .venv/bin/activate
# Windows (PowerShell)
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```
The setup script creates `.venv`, installs the engine (`pip install -e ".[asr,dev]"`, which includes
faster-whisper), installs the Remotion project, adds Remotion's agent skills, exports the timeline JSON
schema and runs `p1m doctor`. The first transcription downloads the Whisper model you choose (MIT licence)
from Hugging Face; after that everything is offline.

On Windows with an NVIDIA GPU, `setup.ps1` also installs CUDA PyTorch (cu128), SAM 2 and its checkpoints; models
are kept in `./models` (set `P1M_MODELS_DIR` to move them). No CUDA Toolkit install is needed — faster-whisper uses
the cuBLAS/cuDNN DLLs bundled with PyTorch. `p1m doctor` warns if the NVIDIA driver is too old for FFmpeg's NVENC.

Check everything works without any footage:
```bash
p1m demo            # synthetic footage → plan → 2 revisions → draft + effect showcase (add --final for 1080x1920)
pytest -q           # automated test suite
```

## Edit a video

```bash
p1m init "123 Ocean Dr reel"
p1m ingest 123-ocean-dr-reel /Volumes/SONY/PRIVATE/M4ROOT/CLIP/      # files or folders; originals untouched
p1m transcribe 123-ocean-dr-reel                                    # word timestamps (cached)
p1m analyze 123-ocean-dr-reel                                       # shots, audio, fillers, retakes, contact sheets
p1m plan 123-ocean-dr-reel --preset talking_head_high_retention \
        --music library/music/track.wav --music-license "Artlist licence #1234"
p1m timeline show 123-ocean-dr-reel
p1m render 123-ocean-dr-reel                                        # draft: proxies, 540x960, auto QA
p1m render 123-ocean-dr-reel --final                                # 1080x1920 from the originals
```
Outputs: drafts in `projects/<p>/renders/previews/`, finals in `projects/<p>/exports/`, each with
`.srt/.vtt/.ass` caption sidecars and a `.render.json` QA report.

### Revisions
Ask Claude in plain English, or run the operation yourself:
```bash
p1m timeline find 123-ocean-dr-reel "price"
p1m timeline apply 123-ocean-dr-reel zoom_on_word '{"query":"price","kind":"push_in","scale":1.08}' -m "subtle zoom on price"
p1m timeline apply 123-ocean-dr-reel remove_sfx_near '{"t":8.0}'
p1m timeline apply 123-ocean-dr-reel tighten_pacing '{"max_gap":0.2}'
p1m timeline apply 123-ocean-dr-reel set_caption_style '{"mode":"phrase","uppercase":false}'
p1m timeline history 123-ocean-dr-reel
p1m timeline diff 123-ocean-dr-reel 1 3
p1m timeline revert 123-ocean-dr-reel 1          # creates a new version; nothing is ever overwritten
```

### Editorial captions (preset `luxury_agent_reel`)
Mixed typography from `captions.style.roles`: italic sans for conversational words (revealed as spoken with a
blur-to-focus), payoff keywords stacked in a large gradient serif, numerals in bold sans.
```bash
p1m plan <p> --preset luxury_agent_reel
p1m timeline apply <p> emphasize_word '{"query":"lifetime","role":"accent"}'      # second accent colour
p1m timeline apply <p> split_caption '{"item_id":"cap000","before_word":4}'        # setup -> payoff pages
p1m timeline apply <p> merge_captions '{"item_ids":["cap004","cap005"]}'
```

### Motion graphics, depth and the compositor (Phase 2)
A timeline with `graphics` renders through the **Remotion compositor**: the engine prepares the footage plate,
SAM 2 subject mattes (only where something sits behind the presenter) and tracked positions; Remotion composes
plate -> background -> behind-subject -> presenter -> foreground -> captions -> overlay; the engine mixes audio and runs QA.
```bash
p1m analyze <p>                                   # now also tracks the presenter + face (GPU)
p1m graphics suggest <p>                          # graphics proposed from what is SAID (numbers, prices, facts)
p1m graphics suggest <p> --apply                  # add the auto-safe ones as a new version
p1m timeline apply <p> add_effect '{"effect":"text_behind_subject","params":{"start":0.3,"end":3,"text":"LUXURY","style":"hero_sans","gradient":"lavender"}}'
p1m track-point <p> <source> kitchen --t 2.0 --x 0.62 --y 0.55   # then target "point:kitchen" in a callout
p1m graphics list <p>
p1m render <p>                                    # draft; --final for 1080x1920 from the originals
p1m effects                                       # the effect registry (effects/registry.json)
p1m fonts | p1m fonts import MyBrand-Bold.otf     # font library (13 OFL families) / add brand fonts
p1m showcase && p1m showcase --reel               # Creative Effects Showcase (Remotion Studio SC01-SC10) + reel
```
Preview any prepared composition in Remotion Studio (`cd remotion && npm run studio`): `P1MComposite` shows the
last render job, `SC01`-`SC10` the showcase.

### Phone HDR (HLG / PQ) footage
iPhone/Android HDR is detected from stream tags and converted to SDR Rec.709 at decode (`input_transform:
hdr_to_sdr`, libplacebo BT.2390 on the GPU via Vulkan, zscale fallback). Rotation metadata is honoured.

### Sony S-Log3 footage
Ingest reads Sony's metadata (`CaptureGammaEquation`, sidecar `…M01.XML` or embedded) and reports
`s-log3`/`s-log3-cine`. The engine never applies a conversion automatically. Download Sony's official
S-Log3 → Rec.709 LUT into `library/luts/` and attach it:
```bash
p1m timeline apply <p> set_input_lut '{"source":"c0001","lut":"/abs/path/library/luts/SLog3SGamut3.CineToLC-709.cube"}'
```

### Preview in Remotion Studio
```bash
p1m remotion-sync <project>      # writes remotion/public/timeline.json and links proxies/audio
cd remotion && npm run studio
```
The Studio composition uses the same camera maths as the renderer (parity-tested). Final renders come
from the FFmpeg/OpenCV pipeline, which handles 10-bit/4K/log sources and LUTs more reliably than a browser.

## Commands
| Command | Purpose |
|---|---|
| `p1m doctor` | OS/CPU/GPU/VRAM/RAM/disk/tools report + model recommendations |
| `p1m init/ingest/transcribe/analyze` | project setup and footage intelligence (all cached) |
| `p1m plan --preset` | first cut from transcript analysis + preset |
| `p1m timeline show/history/diff/revert/apply/find/validate` | versioned timeline editing |
| `p1m render [--final]` | render + automatic QA |
| `p1m captions` | SRT / VTT / ASS exports |
| `p1m validate <file> --project` | QA any rendered file against its timeline |
| `p1m presets / fonts / sfx <tags>` | list presets, fonts, search the SFX library |
| `p1m schema` | regenerate `schema/timeline.schema.json` |
| `p1m remotion-sync` | prepare Remotion Studio preview |

## Layout
```
p1m/            engine (media, analysis, timeline, captions, render, plan, cli)
presets/        editing style presets (data only)
effects/        effect registry (params, use cases, limitations, status)
schema/         exported timeline JSON Schema
library/        fonts (OFL), sfx (CC0 starter set + index.json), music, luts  — shared by all projects
projects/<p>/   footage(links) references proxies frames transcripts analysis masks timelines renders exports cache
remotion/       Remotion Studio project
.claude/skills/  Claude Code skill phase1media-editor (auto-loads when Claude Code runs in this repo)
tests/          pytest suite
```

## Licensing notes (verified Nov 2026)
- **Remotion**: free for individuals and companies of up to 3 people; larger companies need a paid company
  licence (remotion.dev/license). The final renderer here does not depend on Remotion.
- SAM 2 (code + sam2.1 checkpoints): Apache-2.0. PyTorch: BSD-3. Remotion agent skills: installed from
  `remotion-dev/skills` into `remotion/.agents/skills`.
- faster-whisper / Whisper models: MIT. OpenCV, NumPy, SciPy, pydantic: BSD/MIT. FFmpeg: LGPL/GPL (libx264 is
  GPL — fine for producing videos). Bundled fonts: SIL OFL. Starter SFX: generated by this engine (CC0).
