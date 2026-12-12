# Timeline editor in the Editor app: plan (phase R8, 2026-12-05)

**The owner's ask:** once a video has been edited and delivered, an **Edit** button opens a full timeline for that video
inside the app.
- **Tracks:** video, audio, captions and graphics, with the option to add more tracks of each type.
- **Colour per type:** video blue, audio green, graphics purple, captions orange.
- **Editing:** scrub, move elements, cut, speed ramps.
- **Captions:** fix the text and change the colour and style.
- **Audio:** adjustable levels.
- **Goal:** one platform for both the automatic AI edit and fine manual edits.
- **Flow:** the existing flow stays as it is (wizard, then progress, then delivery); the timeline editor is the step
  after delivery.

The owner's reference screenshot shows:
- a top bar with File / Edit / Rules / Export and a version picker;
- a big preview;
- an info strip with the style, the reference and the transcript line;
- a **Pin note at this moment** bar that applies a note to *this edit*, *this reference clip* or *a profile rule*;
- a three-lane timeline (Graphics V3, Camera V1, Microphone A1 with its waveform);
- a "Saved Notes" side panel with **Send finished notes**.

We copy the ideas, not that product's look: the app keeps its own white / black / #8E4FFF theme. The editor itself is
a dark workspace, which is normal for editing tools; the owner can veto that.

## 1. Principles
1. **The engine timeline stays the edit (golden rule 2).**
   - The app never renders video itself. It edits a copy of the engine timeline for preview.
   - It saves the changes as a **list of timeline ops**, the same ops `p1m timeline apply` already uses.
   - The PC (or the cloud) applies them, validates them, renders and delivers a new version.
   - Ops, not raw JSON, because:
     - every change can be diffed and undone;
     - the app can never point the engine at a file path on the studio PC;
     - "change only what was asked" stays true.
2. **Fast preview in the browser, exact render on the engine.**
   - The preview plays the source proxies with cuts, speed, camera moves, captions and graphics, live.
   - Things only the engine can draw exactly are approximated in the preview and labelled "exact on render":
     behind-the-subject depth, light rays, the colour grade, libass caption metrics.
3. **PC first, cloud fallback**, the same as edit jobs. A caption-only change re-renders in about 30 s on the PC,
   because the plate and unchanged segments are reused.

## 2. What it looks like
- **Top bar:**
  - back to the edit;
  - the version picker (v1 AI, v2 manual…);
  - Undo / Redo;
  - **Render new version**.
- **Preview:**
  - 9:16 (or the edit's aspect), with play / pause and a timecode;
  - J / K / L and space;
  - frame-step with ← / →;
  - a safe-area overlay toggle.
- **Inspector (right panel):** shows whatever is selected.
  - **Clip:** trim in / out, speed (constant or a ramp curve with 2–4 points), transition into the next clip,
    volume.
  - **Caption:** the words, editable to fix mistranscriptions; timing; style (font, colour, highlight colour, size,
    position, animation, upper/lower case), for this caption or for all captions.
  - **Graphic:** text, colour, position, start / end, entrance / exit preset, delete.
  - **Audio (music / SFX / voice):** gain in dB with a fader, fades, mute.
- **Timeline:**
  - **Lanes and colours:** captions (orange), graphics (purple), video (blue), audio (green). Each lane has a header
    with name, mute / hide and lock.
  - **Add track:** a "+" adds a lane of any type.
  - **Clip contents:** video clips show thumbnails and audio clips show waveforms.
  - **Navigation:** zoom slider plus "Fit", snapping (to the playhead, cuts, word boundaries and beats), and a
    draggable playhead.
  - **Editing:** select, drag to move, drag the edges to trim, **S / blade tool** to cut at the playhead,
    Delete / ripple delete.
- **Notes:** "Pin a note at this moment". This turns into an **AI revision request** with timestamps (it uses the
  existing 2-revision budget), for changes that are easier to describe than to do by hand. Also "make this a rule
  for my style" (later).

## 3. How the engine lanes map to tracks
| UI track | Engine today | Engine change needed |
|---|---|---|
| V1 main video | `clips[]` (ordered, with speed, ramp and transition) | ops `split_clip` and `move_clip` (reorder) |
| V2+ overlay video / b-roll | `media` elements (`type: media`) | a full-frame overlay preset and a `lane` field |
| A1 voice | the dialogue in `clips[]`, plus `audio.dialogue.gain_db` | `set_clip_volume` (per-clip gain) |
| A2+ music | `audio.music[]` | `update_music` (start, trim, gain, fades) and a `lane` |
| A2+ SFX | `audio.sfx[]` | `update_sfx` (move, gain); add only from the licensed library by id |
| C1 captions | `captions.items[]` + `captions.style` | `set_caption_timing`; the rest exists (`set_caption_text`, `set_caption_style`, split / merge, item `style` overrides) |
| C2+ extra text | `text` elements | a `lane` field |
| G1+ graphics | `elements[]` (layer + z) | `lane` = UI row only; `layer` / `z` still decide the drawing order |

**`lane: int`** (UI only; the engine ignores it except for ordering ties) goes on `Element`, `MusicClip` and
`SfxEvent`. It keeps old timelines valid.

## 4. Build steps
**Owner decisions (2026-12-05):**
- everyone edits their own edits, and the owner edits all of them;
- manual renders don't use the 2 AI revisions;
- go ahead.

**Status:**
- **E1 done (engine).** See DEVELOPMENT.md "R8 E1" and JOB_CONTRACT_V2 §7. Real runs: a sound-only edit took 1.9 s
  and a picture edit took 54 s, both QA PASS.
- **E2 built in Lovable (2026-12-05, commit c48d890, 108 vitest).** What it added:
  - the `editor_pack` endpoint; the payload field;
  - the private `editor-packs` bucket (200 MB per file);
  - `edit_editor_packs` (keeps the 3 newest per edit);
  - `getEditorPack`;
  - the Edit button and the read-only `/edits/$id/timeline` page.
- **Verified from the PC:**
  - `p1m editor-pack kb-kickboxing --attach-to a8a39d14…` uploaded 48 files (20.5 MB), committed complete, and
    the manifest fields were kept;
  - a wrong token or an unfinished edit gets 401;
  - `..`, an unknown folder, 31 files and text/html all get 400.
  - The pack on the old test edit a8a39d14 is TEST DATA: kickboxing timeline v13, not that edit's video.
- **The owner checked the page on the published site after the fix (2026-12-05): it works.**
- **E3 part 1 built (Lovable 7804b6e, 160 vitest, ~16 credits).** What it added:
  - the TS port of the manual-edit ops; all 26 engine parity cases pass (tests/fixtures/editor_parity.json, no
    judgement calls);
  - `edit_timeline_drafts` (RLS: the creator and the owner), with autosave;
  - the live DOM preview: proxies, camera.ts, captions, text graphics, approximate mix;
  - blade / trim / move / delete clips, caption text, timing and style, graphic move and delete, undo / redo.
  - Lovable browser-checked it on the test edit. I haven't seen it: there is no sign-in in my browser.
- **Note for E4:** RLS lets a signed-in client write `steps` directly. The engine's allow-list re-checks every step
  anyway, so the server submit must validate again too.
- **E3 part 2 built (Lovable c65e6c0, 184 vitest incl. all 36 parity cases, ~13 credits).** What it added:
  - speed / ramp / transition editors;
  - voice, music and SFX faders, mute and fades;
  - the "Add sound" panel (the catalog's 62 licensed sounds);
  - the graphics inspector with dragging on the stage;
  - Graphics / Music / SFX lanes (hide / lock / preview-mute; `ui` on the draft);
  - zoom add / delete;
  - the phone editor (Captions / Clips / Audio tabs).
  - Approximate in the preview: the mix, transitions and graphic animations.
- **Sound library:** `p1m catalog --publish` sent 62 sound previews; the app catalog lists 62 sounds.
- **Not verified by me:** the pages (no sign-in in my browser). Lovable checked desktop and 375 px; graphics and
  captions only through tests, because the test pack has neither.
- **E4 built (Lovable 01688bc, 203 vitest, ~12.6 credits):**
  - `edit_kind` (original / revision / manual) and the manual columns;
  - the SECURITY DEFINER `create_manual_edit` (permission, preconditions, allow-list re-check, "<root> - manual edit
    N", deletes the draft, leaves the revision cap alone);
  - the `manual_edit` payload with `workspace`;
  - jobstate download from the source;
  - the versions list and version menu.
  - Engine: `Job.slug` uses `manual_edit.workspace`.
- **Capability routing (Lovable 1450ff4, 214 vitest, ~3.8 credits):**
  - render_machines.capabilities; claims filtered by kind;
  - AI edits go straight to the cloud when the PC is manual-only;
  - the Settings label.
  - Live: `p1m worker --once` without the Claude CLI reported "online for manual edits only", and the app stored
    `["manual_edit"]`.
- **Pinned notes → AI revision: deferred** (a revision of a hand-edited version needs its own restore rules).
- **Real round trip: pending the owner.** Test workspace `projects/untitled-project-a8a39d14` is a copy of
  kb-kickboxing at v13. The owner renders a change from the 24 Nov test edit while `p1m worker` runs.

**E1: engine, editor pack and manual-edit job (engine repo; no Lovable credits).**
- `p1m job editor-pack <id>`, run after every delivery. It uploads to the app's private bucket:
  - the timeline, with every file path replaced by an asset id;
  - 720p H.264 proxies of each source. Phone HEVC won't play in Chrome, so proxies are required;
  - waveform peaks (JSON);
  - filmstrip thumbnails;
  - the fonts used (OFL);
  - the SFX the edit uses.
- The new ops listed in §3, plus `lane`, with tests.
- A **`manual_edit` job type:**
  - the payload carries the parent version and the op list;
  - the worker checks every op against an allow-list and the schema, and refuses unknown ops, paths and ids;
  - it applies them as one new timeline version, runs a draft QA, renders the final (incremental), and delivers as
    the next version.
- Tests against the fake app, like the job tests.

**E2: app, read-only timeline (Lovable).**
- An **Edit** button on a delivered edit opens `/edits/$id/timeline`.
- It shows the colour-coded tracks from the pack, with thumbnails and waveforms.
- The playhead is synced to the delivered MP4: scrub, zoom, play. No editing yet.
- This proves the data path and the look cheaply.

**E3: app, browser preview and editing (Lovable).**
- **The preview player is Remotion's `@remotion/player`.** It plays the proxies through the engine's own
  `camera.ts` (camera moves) and its graphic element components. These are copied from the public engine repo into
  the app, so the preview matches the render.
- Captions are drawn with the engine's own style values (approximate metrics; libass draws the exact ones on
  render).
- Editing:
  - selection, move, trim, blade cut;
  - ripple delete;
  - the speed / ramp editor;
  - the caption and graphic inspectors;
  - audio faders;
  - add / hide / mute / lock tracks;
  - undo / redo.
- Every change is recorded as ops in a local list, which saves to the draft so a refresh loses nothing.

**E4: app + engine, render the manual version.**
- **Render new version** sends the op list as a `manual_edit` job (PC first, then the cloud).
- Live progress shows as it does today, and the result arrives as the next version in the version picker.
- Pinned notes go out as an AI revision.

**E5: check.**
- Engine tests.
- Lovable vitest.
- My browser walk-through, desktop plus an honest look at phone width. Phones get a simplified editor: captions,
  levels and trims only.
- A real round trip: edit a delivered video by hand, render, and compare the frames.

## 5. Costs, risks and limits
- **Remotion licence:** the free licence covers companies of up to 3 people. Owner plus 2–3 team members may need
  the paid company licence (a paid service, so the owner decides). The engine already uses Remotion, so this
  question exists today.
- **Lovable credits:** E2–E4 are large builds, probably 6–10 messages.
- **Storage:** proxies are about 30–60 MB per edit, in the app's storage.
- **Preview accuracy:** depth masks, rays, the grade and exact caption metrics are only exact after render. The
  preview says so.
- **Phones:** a full multi-track editor isn't usable at 375 px. Phones get the simplified view.
