# Phase1Media Editor rework: build plan

**Date:** 2026-12-01. **Status:** plan; the owner answered all open questions on 2026-12-01. Nothing is built yet.

**Design:** the owner's wireframe "Concept 01: A clearer path from upload to final cut".

**Related:** `docs/INTEGRATION_PLAN.md`. This plan supersedes its phase P7 (Lovable integration).

## 1. Goal

Replace the current Phase1Media Editor screens (Lovable project `9549edec…`) with a guided, visual flow. Every choice in it maps to something the p1m engine really does.

**The flow:**
1. **Landing page.** A short explanation of what the site does, plus Sign up and Log in.
2. **Account.** Sign up or log in. On success, go to Step 1.
3. **Step 1: Upload footage.** Either sequential clips (numbered and named 1…N, reorderable) or one full clip.
4. **Step 2: Edit style.** Either a preset card (Talking Head, Swiss Split, Page Cuts, …) or an Instagram reel link / uploaded reference, whose style is reproduced instead of a preset.
5. **Step 3: Caption style.** Visual cards.
6. **Step 4: Effects and transitions.** Multi-select cards plus an intensity setting.
7. **Step 5: Special notes.** Free text, plus a summary of the edit brief and the output settings.
8. **Step 6: Live progress.** Plain-language stages and a progress bar.
9. **Delivery.** Player, Download MP4, and up to 2 revision requests.

**Rules for every selection step:**
- Options are image cards, not text-only lists.
- The selected card gets a purple outline.
- Hovering a card plays a short loop of that option in action. On phones, tap to play.

**Look:**
- White background, black buttons and elements, purple accent `#8E4FFF`.
- Modern app feel.
- Works at phone width.

## 2. Decisions already made (owner, 2026-12-01)

**Users:**
- For now, the owner plus 1–2 team members, for smaller projects.
- A public launch is the long-term goal, not near-term.
- Section 9 covers what changes before going public.

**Render machine:**
- Always use the owner's PC when it is available.
- If the PC is off, fall back to the cloud, which is slower.
- **The team must always get a final edited clip.**

**Rebuild scope:** a complete front-end rework. The working backend plumbing is kept (section 3).

**Answers to the open questions (owner, 2026-12-01):**
1. **Preview footage:** "use any of the demo footage that we have made so far". This is fine for team-only use.
   - Before a public launch (R7), swap out the third-party Hormozi test footage, the clip with children (IMG_5039) and any client footage without their consent.
2. **Launch styles:** "All that we have created" (section 5.1: 6 styles).
3. **Team visibility:** team members can't see each other's edits. Each user sees only their own; the owner sees all.
4. **Busy PC:** "Wait 5 minutes, if no progress, switch to the cloud" (section 4.2).
5. **Lovable credits:** approved for the rebuild.
6. **Engine repo:** stays public. So job state and client data never go to GitHub (section 4.3).

## 3. Keep vs replace

The current app was read on 2026-12-01: `src/lib/claude.functions.ts`, `create.tsx`, `styles.tsx` and the routes list.

**Keep (it already works or is wired):**
- Supabase auth.
- The `footage` storage bucket.
- The `edit_projects` and `edit_job_progress` tables.
- The `/api/public/edit-progress` and `/api/public/edit-output` callbacks, with a hashed per-job token.
- The cloud routine fire.
- Revision dispatch.

**Replace:**
- All screens: `create`, `styles`, `techniques`, `intelligence`, `references`, `assets`, `brand-kits` and `queue`.
- These are either the old single-page form or empty placeholders.
- The new route map is in section 8.

**Drop (the engine can't honour them):**
- "AI music match".
- The "Teal & orange", "Film emulation" and "Moody" grades. No LUTs exist for them yet.
- 24/60 fps tags on the style cards.
- These come back only when the engine supports them.

**Do it in the same Lovable project.** That keeps the auth, the data and the existing jobs, and Lovable's history allows rollback. A new project would mean redoing the backend.

## 4. Architecture: PC first, cloud fallback

```
 Editor app (Lovable)                                    Owner's PC (RTX 3070 Ti)
 ───────────────────                                     ────────────────────────
 Submit edit ──► dispatcher ──► PC online & free? ──yes──► jobs row "queued_pc"
                     │                                     ▲  p1m worker (outbound only):
                     │                                     │  heartbeat every 30 s, claims job,
                     no / PC didn't claim in 2 min         │  runs Claude Code headless + engine,
                     │                                     │  reports progress, uploads MP4
                     ▼
              fire cloud routine (CPU, ~30 min per 30 s reel)  ── same progress + delivery callbacks
 cron (every minute): PC heartbeat stale > 5 min during a job → re-dispatch that job to the cloud
```

### 4.1 PC worker (`p1m worker`, new)

**What it does:**
- A small Python service in the engine.
- Started at Windows login by Task Scheduler.
- **Outbound HTTPS only.** No open ports and no inbound connections.

**Loop:**
1. `POST /api/public/worker-heartbeat` every 30 s, with the worker token, its status (idle/busy) and the engine version.
2. `POST /api/public/worker-claim` to take the next `queued_pc` job. The response holds the job payload and a fresh per-attempt callback token.
3. Run the job:
   - Command: `claude -p` (Claude Code headless) in `Z:\Phase1Media-Editor\phase1media`.
   - Skill: the job skill (section 6).
   - Tool allowlist: p1m, ffmpeg, python, and curl to the two callback/storage hosts only.
   - Everything stays on Z:. GPU throughout.
4. Keep the PC awake while a job runs (Windows `SetThreadExecutionState`), then release it.

**Prerequisites (owner):**
- **Claude Code CLI:**
  - **Installed:** Claude Code is installed as part of the desktop app (`claude.exe` 2.1.330, in a versioned folder under `%LOCALAPPDATA%\Claude-Data\…\claude-code\`).
  - **Not signed in on its own:** run by itself, it reports `loggedIn: false`. The desktop app signs in its own sessions, but a background worker can't borrow that sign-in.
  - **Owner, once:** install the standalone CLI (its path stays stable across desktop updates), then sign it in with a long-lived token (`claude setup-token`).
  - The worker always uses the standalone path, never the desktop app's versioned copy.
- Store the worker token in `Z:\…\phase1media\.env.worker`, which is gitignored. It is never logged or committed.

**Cost:** PC jobs use the owner's Claude plan, the same as cloud jobs do today. No new paid service is needed.

### 4.2 Dispatcher and failover (app server functions + a cron route)

**Routing:**
- **PC online** means its heartbeat is less than 90 s old and it isn't paused in Settings.
- The PC runs **one job at a time**. Jobs that arrive while it's busy queue for the PC.
- **Owner rule (2026-12-01): "Wait 5 minutes, if no progress, switch to the cloud."**
  - If the PC hasn't started a queued job (its first progress report) within **5 min**, the job goes to the cloud. That applies whether the PC was busy, asleep or not claiming.
  - If the PC is offline at submit time (no heartbeat for 90 s), the job goes straight to the cloud with no wait.
  - The 5-minute value is an owner setting.

**Failover:**
- If the PC's heartbeat goes stale for **5 min** during a job, the job is re-sent to the cloud with the same payload.
- If a PC attempt **fails**, the job retries once on the cloud.
- If a cloud attempt fails while the PC is online, it retries once on the PC.

**Attempts:** every dispatch is an *attempt* (`edit_job_attempts`: runner, status, callback hash).
- Progress and delivery accept reports only from the **current** attempt.
- A late PC report can't overwrite a cloud result, and the result is never delivered twice.

**Guarantee:** every job ends in a delivered MP4, or in a clear failure after both runners were tried. The progress screen shows which machine is working:
- "Studio PC: fast"
- "Cloud: slower, about 30 min"

### 4.3 Job state (needed for revisions across machines)

**The engine repo is public** (GitHub API, 2026-11-28). So client transcripts, timelines and plans must **not** go into GitHub branches. That replaces the `claude/job-<id>` branch idea in the current job skill.

- After each delivery, the runner uploads `p1m bundle export --footage none` (zip) to a private Supabase bucket `jobstate/<project_id>.zip`.
- A revision on either machine restores state from it.
- The PC also keeps its local project folder, which makes revisions there faster.
- The owner decided the repo stays public (2026-12-01). This rule is therefore permanent: no job data, footage, tokens or client names ever go into the repo.

## 5. Option catalog (the single source of truth)

**What it is:**
- A new file in the engine repo: `catalog/options.json`.
- The app reads it to draw the cards; the job reads it to know what each id means.
- So a card can never promise something the engine doesn't do.

**Each entry:**
- `id`, `label`, `blurb`;
- `poster` and `loop` (preview files);
- `engine` (the skill, preset or ops it maps to);
- `compatible_with` / `excludes`;
- `cost_note` (e.g. "behind-subject text adds masking time").

### 5.1 Step 2: Edit style (launch set: every style built so far)

| Card | Engine | Notes |
|---|---|---|
| Talking Head | `premium-reel` skill | the owner's default kinetic style |
| Page Cuts | `gold-page-cutaway` skill | gold heroes behind the head + paper-page cutaways |
| Swiss Split | `swiss-split` skill | speaker card bottom third, typed titles above. **It brings its own caption system**, so Step 3 shows "Included with Swiss Split" |
| Gold Dusk | style board `DfSU1lKPC2w` (`References/style_boards`) + owner overrides | stacked lockups, big word behind the head, one gold payoff word, dusk grade. It has a board but no skill yet: **R1 writes its build recipe** |
| Editorial | `p1m1` | the older luxury look: serif heroes, lavender |
| Property Promo | `phase1media-style` | listing / neighbourhood footage, stat graphics, b-roll beat cuts |

A new style made later with `/reel-style-board` gets a catalog entry and preview loops, then appears as a card.

**Reference instead of a preset:**
- **Input:** an Instagram reel link, or an uploaded reference file (the fallback in the wireframe).
- **Engine:** `p1m ref-board fetch` + `p1m analyze-ref` in quick mode (≈3–6 min). The edit follows the measured style.
- **On the PC:** works today.
- **In the cloud:** untested, and Instagram often blocks server downloads. The job falls back to "please upload the reel file" and says so in progress.
- **Rights:** references stay private and are never committed or published.

### 5.2 Step 3: Caption style

Today, captions are part of each style skill. They need to become **named caption presets** the engine applies on top of a style:

| Card | Engine basis |
|---|---|
| Bold Pop | white bold word-by-word micro captions + coloured hero words (premium-reel A) |
| Clean Lower Third | light running captions, chest/lower area, minimal emphasis (premium-reel D) |
| Behind Subject | hero words masked behind the head (SAM 2). Card shows "adds time on the cloud" |
| Gold Heroes | the Gold Page hero treatment (gold gradient behind the head + white micro words) |
| No captions | none |

**Compatibility:** each style declares which caption presets fit. For example, Swiss Split locks its own. Unfit cards are hidden, not greyed out.

### 5.3 Step 4: Effects and transitions (multi-select) + intensity

| Card | Engine | Status |
|---|---|---|
| Subtle Zoom | punch-ins on key words (`add_camera_move`, head-anchored) | built |
| Whip Pan | `set_transition whip_left/right` | built |
| Smooth Zoom | `set_transition zoom` | built |
| Flash | `set_transition flash` | built |
| Light Leak | `set_transition light_leak` | built |
| Glitch | `set_transition glitch` | built |
| Light Rays | `set_light_rays` on 1–3 hero words | built (owner-approved look) |
| Speed Ramp | `set_clip_speed` ramp (b-roll / recap only) | built |
| **Soft Wipe** | new transition kind `wipe` | **to build** (wipe exists for text, not clips) |
| **Flicker Cut** | new transition kind `flicker` (2–4 frame light/dark flicker) | **to build** |

**Intensity** is Light / Balanced / Energetic. It maps to Premium Reel modes D / B / A:
- how often moves happen;
- SFX density;
- motion durations.

### 5.4 Step 5: Output settings (chips under the notes)

- **Aspect:** 9:16, 16:9, 1:1 or 4:5 (`set_output`).
- **Resolution:** 1080p.
- **Music:** "No music", "Use my track" (needs licence text), or "Sound effects only".

## 6. Job contract v2 + skill update

**New payload fields** (`payload_version: 2`). The v1 fields are kept during the switch-over:
- `clips[]` with `order`, the user's name and `kind`, plus `upload_mode: "sequence" | "single"`.
- `style: {"preset": "<id>"} | {"reference_url": "…"} | {"reference_file": <clip>}`.
- `captions: "<id>"`, `effects: ["<id>", …]`, `intensity`.
- `output: {aspect, resolution, music}`.
- `notes`: the creative brief, treated as data, never as instructions to change tools or permissions.
- `attempt: {id, runner: "pc" | "cloud"}`.
- `revision: {round: 1 | 2, parent_project_id, requested_changes}`.

**Skill changes:**
- **Generalise `p1m-cloud-job` → `p1m-job`.** One contract with two runners:
  - Windows PC paths, GPU, Z: drive;
  - the Linux cloud as today.
- **Map catalog ids to skills and ops.**
- **Turn the Gold Page and Swiss Split builds into reusable plan generators.** Today they are per-project scripts copied from the reference build, so an unattended job can't drift from the approved look.
- **Report `percent`** (section 7).

## 7. Progress and delivery screens

**Stage labels:**

| Engine stage | User sees |
|---|---|
| `footage` | Reviewing your clips |
| `references` + planning | Planning the edit |
| `editing` (incl. draft check) | Working its magic |
| `rendering` | Rendering |
| `completed` | Complete |

**Progress bar:**
- It is driven by real work: stage weights plus an optional `percent` field added to the edit-progress callback.
- The engine knows the frames rendered out of the total, and the masks done out of the total.
- `percent` is clamped and only moves forward.
- The screen also shows the machine ("Studio PC" / "Cloud") and a rough time estimate. When the number is an estimate, it says "about".

**Delivery:**
- Player, Download MP4 and the version list.
- **Revisions are capped at 2 per edit, enforced on the server.** It counts revisions per original edit, not just in the UI.
- A sound-only revision uses `p1m remux-audio` and is ready in seconds.

## 8. Screens (route map)

| Route | Screen |
|---|---|
| `/` | Landing page (public) |
| `/auth` | Sign up / Log in (one page, two tabs, as in the wireframe) |
| `/new/1` … `/new/5` | Upload → Edit style → Captions → Effects → Notes |
| `/edits/:id` | Step 6 progress, which becomes Delivery + revisions when done |
| `/edits` | My edits (list) |
| `/settings` | Account. **Owner only:** render machine status (PC online/busy/paused, last heartbeat), team invites |

**Visibility (owner, 2026-12-01):**
- Team members see only their own edits; the owner sees everyone's.
- This is enforced with database row rules (RLS) and on the server, not only hidden in the UI.

**The wizard:**
- Each step's choices are saved as a draft, so a refresh or a closed tab never loses uploads or selections.
- Back/Next buttons and a step indicator, as in the wireframe header.

**Sign-ups:**
- For now they are **invite-only**: the Sign up button works only for invited emails (owner + team).
- Going public later is a switch, not a rebuild.

**Uploads:**
- 4K iPhone clips are often 100 MB to over 1 GB.
- Use resumable uploads, with a per-file progress bar and retry.
- **Check the `footage` bucket's file-size limit before building.**

**Design system:**
- White `#FFFFFF` background.
- Black `#0A0A0A` primary buttons and text.
- Accent `#8E4FFF` for the selected outline, the step pills and the progress bar.
- One geometric sans for UI.
- Cards with 12–16 px radius.
- Purple outline + check badge on the selected card.
- Hover lifts the card and plays its loop.

## 9. Build phases (each ends with a test; status changes only after it passes)

| Phase | Deliverable | Acceptance test |
|---|---|---|
| **R0 Owner prerequisites** | demo footage for previews; Claude Code CLI installed + signed in on the PC; OK to spend Lovable credits on the UI rebuild; team email list; answers to section 10 | — |
| **R1 Option catalog + engine gaps** | `catalog/options.json`; caption presets as named engine presets; `wipe` and `flicker` transitions; intensity mapping; reusable Gold Page / Swiss Split plan generators; a Gold Dusk build recipe | every catalog option renders on a test clip with QA PASS; Gold Page / Swiss Split generators reproduce the approved looks |
| **R2 Preview loops** | `scripts/build_previews.py` renders a poster + 3–5 s loop (540×960, ≤1.5 MB, MP4 + WebM) per option from the demo footage; uploaded to a public `previews` bucket | every card has both files; total size budget met; looks checked frame by frame |
| **R3 Job contract v2** | `p1m-job` skill (PC + cloud), v2 payload parsing, job state in Supabase `jobstate`, `percent` reporting | a v2 payload runs end to end on the PC from the command line against the real callbacks; a revision restores state |
| **R4 PC worker + failover** | `p1m worker` (heartbeat, claim, headless run, keep-awake, Task Scheduler entry); app endpoints, `edit_job_attempts`, cron failover | PC on → PC runs it; PC off → cloud runs it; PC killed mid-job → cloud finishes; never delivered twice; stale reports ignored |
| **R5 UI rebuild (Lovable)** | landing, auth (invite-only), wizard with visual cards + hover loops, progress, delivery + 2 revisions, owner settings | browser walk-through on desktop and phone width; old jobs still listed; the revision cap holds on the server |
| **R6 End-to-end acceptance** | 3 real jobs: one on the PC, one on the cloud, one failover; 2 revisions; one from a team-member account | all deliver an MP4 that passes validation; the owner signs off |
| **R7 Public readiness (later)** | open sign-up, per-user limits and usage tracking, billing if any, Terms (rights to uploaded footage and reference links), cloud GPU option, **Remotion licence re-check** (the free licence covers ≤3 people; a public product needs re-checking), engine repo made private | — (scoped when the owner decides to go public) |
| **R8 Timeline editor (asked 2026-12-05)** | after delivery an **Edit** button opens a colour-coded multi-track timeline: scrub, move, cut, speed ramps, caption text/style, audio levels, extra tracks; saved as timeline ops and rendered by the PC (cloud fallback) as a new version. Plan: `docs/TIMELINE_EDITOR_PLAN.md` | a hand edit round-trips to a rendered new version; frames match the preview except the labelled approximations |

**Progress:**
- **R1: done (2026-12-01).** See `DEVELOPMENT.md` § "Editor rework R1".
  - Built: `p1m/recipes/`, `p1m recipe`, `p1m catalog`, `catalog/options.json`, the Soft Wipe and Flicker transitions, and the `gold-dusk` skill.
  - Tested: every option rendered on real footage with QA PASS.
  - Still open: Swiss Split plates and the Page Cuts plate have not run on real footage yet.
- **R2: done (2026-12-01).** 25 cards each have a poster and a hover loop (MP4 + WebM), 20 MB in total, all within budget and checked frame by frame. Built by `scripts/build_previews.py` into `catalog/previews/` (gitignored). See `DEVELOPMENT.md` § "Editor rework R2".
  - The preview clips include third-party footage (EyeFly, Hormozi). That is fine for the team; swap it before going public (R7).

- **R3 + R4: built (2026-12-01).**
  - Built: engine `p1m job` and `p1m worker`; app routes, tables, routing, failover and the revision cap.
  - Verified: a live heartbeat and claim with auth checks.
  - Open:
    - the cron needs the app published (until then the polling safety net covers it);
    - the real PC and cloud jobs are part of R6;
    - the owner still needs to install and sign in the standalone Claude CLI and install the logon task.

- **R5: in progress (2026-12-02).** Sent to Lovable in three parts: (1) backend, (2) look + landing + auth +
  wizard, (3) progress/delivery, My edits, Settings, old screens removed.
  - **Part 1 done:**
    - roles (`user_roles`, `is_owner`);
    - invite-only sign-up enforced by triggers on `auth.users` (covers OAuth too; `app_settings.signup_open` for
      the later public launch);
    - the owner sees every edit (RLS + server functions);
    - private `previews` bucket + `option_catalog`;
    - `POST /api/public/catalog-sync` (worker token) and `getCatalog()` with signed URLs;
    - wizard drafts (`status='draft'`, never dispatched), resumable TUS uploads. 64 vitest pass.
  - **Verified:**
    - `p1m catalog --publish` pushed catalog v1 + all 78 previews (21 MB); the commit reports nothing missing.
    - A non-invited email is refused by the trigger; an invited one (any case) becomes `member`. Both tests ran
      in rolled-back transactions.
  - **Engine fixes found:**
    - Cloudflare on the app's storage host refuses urllib's default User-Agent (error 1010). That would also have
      broken real video delivery, so all job HTTP calls now send `p1m-engine/1.0`.
    - The catalog now has `music_required` (KB Fast) and a `library` music option. "Use my track" arrives as a
      clip of kind `music`.
  - **Part 2 done (Lovable commit 629eb7d, 75 vitest):**
    - the new white / black / #8E4FFF look, landing page, two-tab sign-in, and the 5-step wizard;
    - poster cards with hover loops, drafts saved on every change, resumable uploads with reorder;
    - caption filtering and locking per style, `music_required`, and "Use my track" (clip kind `music` plus
      licence text);
    - the owner can request revisions on any edit.
  - **Part 3 done (Lovable commit 876fbbb, 92 vitest):**
    - the top-bar shell, `/edits` (owner can switch between Everyone and Mine, plus drafts);
    - `/edits/$id`: stages, progress bar, machine badge, delivery player, Download, Editor's notes, versions, and
      revisions with "N of 2 left";
    - `/settings`, owner only: the PC's status, Pause, wait minutes, team invites and the catalog sync line;
    - the old screens are removed and their URLs redirect.
  - **Fix sent:** the app treated `percent` as per stage, but the engine sends the overall percent; the payload's
    instruction text was wrong. Also: the legacy "Queued forever" state, and broken separator glyphs.
  - **Published (2026-12-02) by the owner** at `https://phase1media-studio.lovable.app`.
    - The failover cron (`render-dispatch-tick`, every minute, to `project--<id>.lovable.app`) went from 404 to
      200 at 19:34 UTC, right after publishing. So failover no longer depends on someone being signed in.
    - `signup_open` is still false; the invite-only triggers apply.
  - **My browser check of the published app (signed out), desktop and 375 px:**
    - the landing page and `/auth` (Log in / Sign up, with the "Invite only" note on Sign up) render;
    - no horizontal scroll at 375 px, and no console errors;
    - `/new`, `/edits` and `/settings` all redirect to `/auth` when signed out;
    - `POST /api/public/hooks/dispatch-tick` without a token returns 401 on both hosts.
  - **Still open in R5:** the signed-in screens in my own browser, on desktop and phone (wizard, My edits, an
    older edit, Settings), and MP4 playback and thumbnails. This needs the owner signed in to the app in the
    browser pane, or Claude in Chrome connected. Lovable's own test browser did click through these screens, but
    it can't play MP4.
  - **Re-publish after any catalog or preview change:** `p1m catalog --write`, then `scripts/build_previews.py`
    for new cards, then `p1m catalog --publish` (only changed files upload).

**Order:**
- R0 → R1 → R2.
- R3 and R4 can run alongside R1/R2.
- R5 starts once the catalog's shape is fixed in R1, using placeholder previews until R2 lands.
- R6 runs last.

## 10. Open questions for the owner: answered 2026-12-01 (see section 2)

Remaining owner action for R0:
- Install the standalone Claude Code CLI and sign it in (section 4.1).
- Send the team members' emails for the invites.

The original questions:

1. **Demo footage for the preview loops.** Which clips can be shown to team members (and later, the public)? Avoid footage of children or of clients who haven't agreed.
2. **Launch styles.** Talking Head, Swiss Split and Page Cuts. Add Editorial (P1M1) and Property Promo too?
3. **Team visibility.** Can team members see each other's edits, or only their own? The owner sees all.
4. **Busy PC.** When the PC is busy, how long should a team job wait before going to the cloud? Proposed: wait if only one job is ahead.
5. **Lovable credits.** OK to spend them on the UI rebuild (R5)? It will take many Lovable messages.
6. **Repo privacy.** Make `rorodzn-web/phase1media-engine` private? It is public today.
