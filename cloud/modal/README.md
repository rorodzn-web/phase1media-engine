# Client edits on Modal

Each client edit gets its own rented GPU computer, which shuts off when the video is delivered. The studio PC is the
backup. **Status (2026-12-15): built and tested with stand-ins; never run on Modal.** The first real build and edit
still have to prove the image, the GPU and the costs.

```
HQ (client edit) ──► start ──► watch ──► edit (GPU: engine + Claude Code on the owner's API key)
                                 └─ tells HQ if the edit dies, fails or runs too long ──► HQ gives it to the PC
```

| What | Where |
|---|---|
| Limits: 10 at once, $6 Claude spend and 90 minutes per try | constants at the top of `app.py` |
| Claude API key | Modal secret `p1m-claude` (`ANTHROPIC_API_KEY`) |
| Owner's own sounds (not on GitHub) | Modal volume `p1m-assets`, copied by `deploy.ps1` |
| Owner's paid fonts (not on GitHub) | same volume, `/fonts/custom/<family>/`. Added by hand, one font at a time, only when its licence allows it: `modal volume put --force p1m-assets library/fonts/custom/<family> /fonts/custom/<family>` |
| Engine, skills, fonts, models | the image, built from GitHub at the commit you deploy |
| On/off switch | HQ's three secrets below: remove `MODAL_START_URL` and client edits go back to the PC |

Only edits sent in for clients' brands (and their revisions) go to Modal. The owner's own Editor work, uploads for the
owner's own brand (Phase1Media) and manual timeline edits stay on the PC.

## Setup (owner)
1. Create a Modal account at modal.com (Starter plan) and add a payment method.
2. In **Settings → Usage & Billing**, set a low spend limit.
3. Connect this PC: run `cloud\modal\.venv\Scripts\modal.exe setup` and approve in the browser page it opens.
4. In the Claude Console, create an API key only for client edits and set a monthly limit. In Modal, open **Secrets**,
   create a custom secret named `p1m-claude` with one entry: `ANTHROPIC_API_KEY`.
5. In Modal, **Settings → Proxy Auth Tokens**, create a token and give it access to the **main** environment (without
   that HQ gets "HTTP 401"). Keep its two parts for step 8.
6. Run `powershell -ExecutionPolicy Bypass -File cloud\modal\deploy.ps1`. The first build is long (about 10 GB of
   tools and models). It prints the address of `p1m-start-edit`.
7. Run `cloud\modal\.venv\Scripts\modal.exe run cloud/modal/app.py::check`. Expect `cuda True 1`, `whisper ok`, and exit 0
   on every line. No Claude spend. Then run the same with `::check_claude` (a few cents of Claude): expect
   `ENGINE_OK key=0`.
8. In Lovable (HQ project → Cloud → Secrets) add `MODAL_START_URL` (the address from step 6), `MODAL_PROXY_KEY`
   (starts with `wk-`) and `MODAL_PROXY_SECRET` (starts with `ws-`). **This switches client edits to Modal.**
9. Optional: put `P1M_CLIENT_API_KEY=<a Claude API key>` in the engine's `.env.worker` and restart the worker, so backup
   edits on the PC also use the API. Without it they run on the owner's Claude plan.

Never paste a key into a chat, a file in this folder or GitHub.

## After an engine change
Push it to GitHub, then run `deploy.ps1` again. Running edits finish on the old version.

## Daily reel measuring (HQ auto-research)
A second, smaller computer in the same app: `p1m-measure-reels` (`start_research` → `measure_reels`). HQ starts it at most
once a day with a one-day batch token; it asks HQ for one reel at a time, measures it (`p1m/jobs/research_batch.py`, speech
model loaded once), sends the facts back and deletes the video. No Claude, no R2, nothing stored. Limits: one computer,
60 reels, 25 minutes, stops after 8 failures in a row. HQ finds its address from `MODAL_START_URL` (same app, other
label), so there is no new secret. It runs only while auto-research is switched on in HQ's Script builder. Reels without a
Meta link come from their public Instagram page, logged out; Instagram may block that, and those reels are then skipped.

## Costs to expect (Modal's prices, 2026-12-15)
GPU L4 + 8 CPU cores + 32 GB is about $0.0229 a minute: a 10-minute edit ≈ $0.23 (time not measured yet), a 90-minute
worst case ≈ $2.06. Claude is billed by Anthropic. Each finished edit logs its time and Claude cost:
`modal app logs phase1media-edits`.

## Know before relying on it
- The $6 cap is Claude Code's own estimate, checked between calls, so an edit can end a little above it. It is **per
  try**: an edit that fails on Modal is tried once more on the PC.
- Modal can take a computer back at any time (GPU computers can't opt out). The edit then starts again from the
  beginning on a new one, and the Claude spend of the lost try isn't counted in the cap.
- Above 10 edits at once, the rest wait at Modal for a free computer. The Team plan allows 50: raise `MAX_PARALLEL`.
- Claude's commands can't read the API key: it never enters their space. The runner keeps it and adds it to Claude's
  requests through a door on that computer (`key_gate`), and Claude runs in its own process list (`ISOLATE`). Claude
  Code's own switch (`CLAUDE_CODE_SUBPROCESS_ENV_SCRUB`) doesn't work here: its sandbox has no internet. `check` and
  `check_claude` test this. If they fail, fix that before any client edit.
- iPhone HDR footage uses Mesa's software Vulkan, as in the cloud routine. Compare the colour of the first HDR edit with
  a PC render.
