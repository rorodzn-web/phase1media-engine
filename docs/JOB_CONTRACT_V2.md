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

- `selection.*` ids are the ones in `catalog/options.json` (`p1m catalog`).
- `effects: null` means "the style's defaults"; `[]` means none.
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
| `pc` attempt queued or claimed, **no progress report within 5 min** of being queued (owner rule) | mark it `abandoned`, start a `cloud` attempt |
| `pc` attempt running, PC heartbeat stale > 5 min **and** no report for 5 min | `abandoned` → `cloud` |
| `pc` attempt reports `failed` | retry once on `cloud` |
| `cloud` attempt reports `failed` and the PC is online | retry once on `pc` |
| both runners failed | job `failed` with both reasons |

- The 5 minutes is `app_settings.pc_wait_minutes` (default 5).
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
