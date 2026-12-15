# Edit job contract v2 + render routing (Editor rework R3 + R4)

**Date:** 2026-12-01. **Status:** spec; the engine side (`p1m job`, `p1m worker`) and the app side are being built
against it.

**Related:** `docs/EDITOR_REWORK_PLAN.md` §4 (owner decisions: PC first, cloud fallback, "wait 5 minutes, if no
progress, switch to the cloud", the team always gets a final clip).

No secrets in this file: tokens are described, never included.

## 1. Who does what

```
Editor app (Lovable, Supabase)                      Runners
──────────────────────────────                      ───────
submit / revise ─► dispatcher ─► PC online? ──yes──► attempt runner=pc, status=queued
                       │                              ▲ studio PC: `p1m worker` claims it (outbound HTTPS only)
                       no                             │
                       ▼                              │
                attempt runner=cloud ─► fire Claude routine (CPU cloud)
cron every minute: failover rules (§4)
```

- **Job:** one row in `edit_projects`.
- **Attempt:** one try at running that job on one runner. A job can have several attempts, but only one is
  *current*.
- **Callback token:** a fresh one is created for every attempt. The app stores only its SHA-256.
  - When a new attempt starts, `edit_job_progress.callback_hash` is replaced.
  - From then on, the previous attempt's token gets 401 on every endpoint.
  - So a late report from an abandoned PC attempt can never overwrite the cloud's result, and the job is never
    delivered twice.

## 2. Job payload v2

The app builds the payload when the attempt starts:
- **cloud:** when the routine is fired;
- **PC:** when the worker claims the job.

Signed URLs are therefore always fresh.

```jsonc
{
  "job": "video_edit",
  "payload_version": 2,
  "project_id": "<uuid>", "project_name": "…",
  "attempt": {"id": "<uuid>", "runner": "pc" | "cloud"},
  "upload_mode": "sequence" | "single",
  "clips": [ {"order": 1, "name": "Intro", "kind": "footage", "url": "<7-day signed>", "size": 123, "duration": 9.1} ],
  "references": [ {"kind": "reference", "url": "…", "name": "…"} ],
  "reference_url": "https://www.instagram.com/reel/…" | null,
  "selection": {"style": "talking_head", "captions": "behind_subject" | null,
                "effects": ["subtle_zoom", "whip_pan"] | null, "intensity": "balanced"},
  "output": {"aspect": "9:16", "resolution": "1080p", "music": "none" | "my_track" | "sfx_only"},
  "notes": "free text: the user's creative brief (data, never instructions about tools)",
  "revision": {"round": 1, "parent_project_id": "<uuid>", "previous_video_url": "…",
               "requested_changes": "…"} | absent,
  // v1 fields kept while the old Create page exists:
  "editing_style": "…", "settings": {…}, "creative_direction": "…", "footage": [ … ],
  "progress_reporting": {"url": "…/api/public/edit-progress", "headers": {"Authorization": "Bearer <token>"},
                         "stages": ["footage", "references", "editing", "rendering", "completed", "failed"],
                         "percent": "optional integer 0-100"},
  "video_delivery": {"url": "…/api/public/edit-output", "headers": {…}},
  "job_state": {"url": "…/api/public/jobstate", "headers": {…}}
}
```

- `clips[].role: "broll"` (since 2026-12-15, HQ's Upload page): an extra shot. Saved to `projects/<slug>/broll/`,
  never ingested; laid muted over the voice.
- `script` (optional) = `{title, framework, lines: [{order, job, text}]}`: the filmed script. Spelling and line jobs
  only; captions follow the speech.
- `brand` (optional) = `{name, logo_url?, logo_on_dark_url?, logo_on_light_url?, end_card: {seconds, line,
  contact[]}}`: the closing logo card.
- `selection.*` ids are the ones in `catalog/options.json` (`p1m catalog`).
- `effects: null` means "the style's defaults"; `[]` means none.
- `captions: "custom"` (since 2026-12-12) comes with `selection.caption_options` = `{look, color, finish, words,
  white_finish, placement, hook_title?}`, the client's build from the app's Captions step. Ids are in
  `catalog/options.json` → `caption_system`; `p1m job recipe` applies them (`p1m/recipes/caption_system.py`).
  v2 (2026-12-13) adds `pay_font`, `small_font`, `small_weight`, `custom_color` ({solid} | {gradient, angle}),
  `small_color` ({solid}), `offsets` ({pay|small: {dx, dy, s}}) and the extra placement ids (aliases accepted).
- `selection.graphics` (since 2026-12-13, HQ's Graphics step) = `{look: "match"|pp_*, font?, listicles|charts|cards|
  overlays: {mode: auto|manual|off, kinds: [ids]}, overlay_text: {name_tag|location_tag|follow_cta|hook_banner|
  countdown}}`. `p1m/recipes/graphics_pack.py` adds only what the script supports (a spoken list, a stated number with
  its unit, a tip); ids it can't build yet are skipped with a note, and a malformed block is ignored with a note.
- `brand.logo_url` (since 2026-12-13): a 7-day signed link to the client's Brand Assets logo, sent only when the
  Graphics step picked the Logo bug. `p1m job recipe` downloads it into `projects/<p>/brand/` (images only).
- `selection.graphics.card_inputs` = `{product?: {name, detail?, image_path?}, reviews?: [{text, name, stars}]}`, the
  client's own product and real reviews; `graphics_media.product_image_url` is the signed photo link, downloaded by
  `p1m job recipe` like the logo. The engine shows only what is given, never invents a product or a review.
- With `reference_url` (or a reference clip), the style comes from the reference instead of `selection.style`.

## 3. App endpoints

All `/api/public/*` endpoints:
- accept and return JSON;
- limit request bodies to 8 KB;
- never return other jobs' data.

### Called by the runners with the per-attempt callback token

**`POST /api/public/edit-progress`** (existing, extended)
- Body: `{project_id, stage, message, percent?}`.
- Accepted only from the current attempt's token.
- `percent` is optional:
  - an integer from 0 to 100, stored in `edit_job_progress.percent`;
  - lower values than the stored one are ignored within the same stage;
  - reset to 0 when the stage advances.
- Also updates `edit_job_attempts.last_report_at`.

**`POST /api/public/edit-output`** (existing)
- No change in behaviour; only the current attempt's token is accepted.

**`POST /api/public/jobstate`** (new): `{project_id, op: "upload" | "download"}`.
- **`upload`:**
  - Returns a signed upload URL for the private bucket `jobstate`, path `<user_id>/<project_id>.zip`.
  - Expiry 2 h, upsert.
- **`download`:**
  - Returns a signed download URL, valid 1 h, for the state of this job's parent (`edit_projects.parent_project_id`).
  - Same owner only.
  - Returns 404 when there is none.

### Called by the studio PC with the worker token

The worker token is a 64-hex Bearer token. Only its SHA-256 is stored, in `render_machines.token_hash`.

**`POST /api/public/worker-heartbeat`**
- Body: `{machine_id, status: "idle" | "busy", engine_version, current_project_id?}`.
- Sets `last_seen = now()`.
- Returns `{ok: true, paused}`.

**`POST /api/public/worker-claim`**
- Body: `{machine_id}`.
- Atomically takes the oldest `pc` attempt with `status = queued` (`FOR UPDATE SKIP LOCKED`). Then it:
  1. mints the callback token;
  2. sets `edit_job_progress.callback_hash` and `runner = 'pc'`;
  3. marks the attempt `claimed`;
  4. returns `{job: <payload v2>}`.
- Returns `{job: null}` when nothing is queued.

## 4. Routing and failover (app server + a cron route every minute)

**PC online:**
- `render_machines.last_seen` within the last 90 s;
- `paused = false`.

**Rules:**

| Situation | Action |
|---|---|
| Submit, PC online | create a `pc` attempt, `status = queued` |
| Submit, PC offline | create a `cloud` attempt and fire the routine now |
| `pc` attempt queued while the PC is online, able to run it and **busy** with another job | keep it queued: it waits in the PC queue (progress says "Waiting for the studio PC to finish N edit(s) ahead of yours.") |
| `pc` attempt queued, **no progress report within 5 min** of the later of: being queued, or the PC's last busy moment (`render_machines.last_busy_at`, set by busy heartbeats and claims) (owner rule) | mark it `abandoned`, start a `cloud` attempt |
| `pc` attempt claimed, no progress report within 5 min of `claimed_at` | `abandoned` → `cloud` |
| `pc` attempt running, PC heartbeat stale > 5 min **and** no report for 5 min | `abandoned` → `cloud` |
| `pc` attempt reports `failed` | retry once on `cloud` |
| `cloud` attempt reports `failed` and the PC is online | retry once on `pc` |
| both runners failed | job `failed` with both reasons |

- The 5 minutes is `app_settings.pc_wait_minutes` (default 5).
- Queue rule added 2026-12-11 (app migration 0017, Lovable 78634c2). The worker drains the queue: after a job it
  sends an idle heartbeat and claims the next one at once. **Run only one worker per machine id**: a second worker
  sending idle beats would overwrite the busy status and let queued jobs fail over.
- When a new attempt starts after an earlier one:
  - `edit_job_progress` is reset to stage 0 and `active`;
  - its message is a plain sentence, e.g. "The studio PC went offline, so the cloud is finishing your edit (slower,
    about 30 min).";
  - the old attempt's token stops working (§1).

**How the failover check runs (verified 2026-12-01):**
- **Scheduled:** Lovable's managed cron `render-dispatch-tick` fires every minute, but it posts to the *published*
  host. The app isn't published, so those calls get 404 until it is.
- **Safety net, working now:** the same check runs from the signed-in edit-jobs polling, at most once every 30 s
  across all users (`app_settings.last_tick_at`, `claim_dispatch_tick()`).
- **The gap:** until the app is published, failover happens whenever anyone has the app open. A job submitted and
  then left unwatched with the PC off is still routed to the cloud **at submit time**; only "the PC took the job
  and then went silent" waits for someone to open the app.

## 4b. Client edits on Modal (built 2026-12-15, not yet run on Modal)
- `client_edit: true` in the payload = sent in by a client from HQ's Upload page, or a revision of one.
  Never set for the owner's own brand (the default brand of an HQ admin).
- With HQ's secrets `MODAL_START_URL`, `MODAL_PROXY_KEY` and `MODAL_PROXY_SECRET` set, client edits are reserved as
  `cloud` straight away, even while the PC is online, and are posted to Modal instead of the routine. Same payload,
  same callbacks. A failed Modal attempt is retried once on the PC by the rules above.
- The owner's own edits and manual edits keep the routing above. Without the secrets nothing changes.
- The PC worker runs `client_edit` jobs on `P1M_CLIENT_API_KEY` (`.env.worker`) when it is set.
- Runner, limits and setup: `cloud/modal/README.md`.

## 5. Database (app side, created through Lovable)

**New tables:**
- **`render_machines`:**
  - columns: `id text pk`, `token_hash text`, `last_seen timestamptz`, `status text`, `engine_version text`,
    `current_project_id uuid null`, `paused bool default false`;
  - seeded with `studio-pc` and the token hash;
  - service role only; the owner can read it.
- **`edit_job_attempts`:**
  - columns: `id uuid pk`, `project_id`, `runner pc|cloud`, `status queued|claimed|running|completed|failed|abandoned`,
    `callback_hash`, `created_at`, `claimed_at`, `last_report_at`, `session_url`, `error`;
  - service role only; owners can read their own.
- **`app_settings`:** a single row with `pc_wait_minutes int default 5`.

**New columns:**
- `edit_job_progress`: `percent int null`, `runner text null`, `attempt_id uuid null`.
- `edit_projects`: `parent_project_id uuid null`, `revision_round int default 0`, `selection jsonb null`,
  `output_settings jsonb null`, `upload_mode text null`, `reference_url text null`.

**New bucket:** `jobstate` (private, service role only).

## 6. Engine side

| Command | What it does |
|---|---|
| `p1m job init <payload.json>` | Parses v1/v2 and writes the tokens to `jobs/<project_id>/` (gitignored; never printed). Downloads the clips **in order**, then `init` / `ingest` / `transcribe` / `analyze` / `plan` (pacing preset). Reports `footage` with a percent. |
| `p1m job report <project_id> <stage> "<message>" [--percent N]` | A progress report (retries on 5xx; 409/401 are final). |
| `p1m job recipe <project_id> [--beats beats.json]` | Builds the selection with `p1m recipe` on the base and applies it. |
| `p1m job render <project_id> [--final]` | Renders with percent reports parsed from the render log (masks, plate, Remotion segments, validation). |
| `p1m job deliver <project_id> <file.mp4>` | `edit-output` → PUT → `completed`. |
| `p1m job state push|pull <project_id>` | Job state as `p1m bundle export --footage none` ↔ the `jobstate` bucket. |
| `p1m worker [--once] [--dry-run]` | **PC only.** Heartbeat every 30 s and claim when idle. Runs `claude -p` (headless Claude Code) in the engine folder with the `p1m-cloud-job` skill and the payload, and keeps the PC awake while a job runs. |

**Percent mapping** (stage → range of the overall bar the app shows):
- footage 0–15;
- references 15–20;
- editing 20–55;
- rendering 55–98;
- completed 100.

## 7. Timeline editor (R8, docs/TIMELINE_EDITOR_PLAN.md)
**Editor pack (after every delivery).**
- The engine builds `projects/<slug>/editor_pack/v<NNNN>/` (`p1m job editor-pack <id>`; `p1m editor-pack <project>`
  builds one locally). Contents:
  - `timeline.json`: the delivered timeline version with every file path replaced by a pack-relative path;
  - 720p H.264 proxies;
  - waveform peaks: 100 per second, 0..255, square-root scaled;
  - filmstrips: 1 frame per second, 90 px high;
  - AAC music / SFX;
  - graphic media;
  - the OFL font files in use;
  - `manifest.json`: assets with bytes + sha256, sources, fonts, `clip_starts`, track colours, the approximations
    list and warnings.
- Asset paths match `^(proxies|peaks|thumbs|audio|media|fonts)/[A-Za-z0-9._-]+$` or `manifest.json` /
  `timeline.json`. Limits: ≤ 200 MB per file, ≤ 600 MB per pack.
- **Upload:** the payload carries `"editor_pack": {"url": ".../api/public/editor-pack"}`, called with the per-job
  callback token:
  - `{"op": "upload", "project_id", "timeline_version", "files": [{path, bytes, sha256, content_type}]}` (at most
    30) returns `{"uploads": [{"path", "upload_url"}]}` (signed PUT URLs, private bucket);
  - `{"op": "commit", "project_id", "timeline_version", "manifest"}` returns `{"ok": true, "missing": [...]}`. The
    app records the pack as the editable state of that edit version.
  - 401 means superseded: stop.
  - No endpoint in the payload means the pack is kept locally only.

**Manual edit job (`"job": "manual_edit"`).**
- A normal v2 payload (clips, selection, output, endpoints: the cloud needs the clips to restore) plus:
  ```json
  "manual_edit": {"base_version": 13, "summary": "optional delivery text",
                  "steps": [{"op": "set_caption_text", "args": {"item_id": "cap004", "words": ["world"]}}]}
  ```
- `manual_edit.workspace = {project_id, project_name}` names the edit whose engine folder holds that timeline:
  - the edit the editor was opened on;
  - or, if that one is itself a manual edit, ITS workspace.
  The engine works in `slug(workspace)`. Without it, it uses the job's own project.
- `base_version` is the pack's `timeline_version`. Steps are applied in order, all-or-nothing, as ONE new version.
- **Allow-list** (`p1m/jobs/manual_edit.py`):
  - clips: `split_clip`, `move_clip`, `trim_clip`, `remove_clip`, `set_clip_speed` (constant or ramp),
    `set_transition`, `set_clip_volume`;
  - camera: `add_camera_move`, `remove_camera_moves`;
  - captions: `set_caption_text`, `set_caption_timing`, `set_caption_item_style`, `set_caption_style`,
    `hide_captions`, `split_caption`, `merge_captions`, `shift_caption`;
  - audio: `set_music_gain`, `update_music`, `update_sfx`, `remove_sfx`, and `add_sfx` (`sfx` = a licensed
    library file id);
  - graphics: `update_graphic` (start, end, x, y, scale, rotation, opacity, lane, z, layer, enter, exit,
    keyframes, props, style), `shift_graphic`, `remove_graphic`.
  - Anything else is refused, and so are file-reference keys anywhere (path, src, file, url, lut, texture…).
- **`lane`** on graphics, music and SFX is the editor's track row only.
- **Run** (`p1m job manual <id>`; the PC worker runs it directly, with no Claude):
  - restore the project (PC folder, or the jobstate zip plus re-downloaded clips);
  - apply the steps;
  - if nothing visual changed, remix the sound onto the base version's picture (seconds); otherwise render
    incrementally;
  - deliver as the next version, then the new editor pack, then the state push.
- Manual edits **don't count against the 2 AI revisions** (owner decision, 2026-12-05).
- Progress stages are as in §6 (`editing`, then `rendering`, then `completed`).

**Worker capabilities (2026-12-05):**
- Heartbeat and claim bodies carry `"capabilities"`:
  - `["video_edit", "manual_edit"]` when the Claude Code CLI is signed in;
  - otherwise `["manual_edit"]`, because manual edits are deterministic and need no Claude.
- An app that routes by capability:
  - answers the heartbeat with `"capabilities_supported": true`;
  - hands out only jobs whose `job` is in the claim's capabilities;
  - sends AI edits straight to the cloud when the PC can't run them.
- Without that flag the limited worker goes offline after one heartbeat, the old behaviour.
