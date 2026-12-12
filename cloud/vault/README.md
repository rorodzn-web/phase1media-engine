# Project vault: Cloudflare R2 behind a small Worker

Every Phase1Media project can live in one private R2 bucket. Any machine can then open it: the PC, a laptop,
or a Claude cloud session. `p1m sync push` and `p1m sync pull` move a project in or out. `p1m projects` lists what is stored.

```
PC / laptop / cloud session  --HTTPS + bearer token-->  p1m-vault Worker  --binding-->  R2 bucket "phase1media"
```

**Why a Worker instead of R2's S3 keys?**
- Cloud sessions can only hold a secret that the network proxy adds as a request header.
- S3 requests have to be signed with the key, which a proxy cannot do.
- The Worker needs just one bearer token and works the same everywhere.
- It also has **no delete endpoint**. A leaked token can therefore add files but can never wipe the archive.

**Cost**
- R2 storage is $0.015 per GB-month, and the first 10 GB are free.
- Downloads have no egress fees.
- Uploads are $4.50 per million write requests. A typical project is a few hundred.
- The Worker fits Cloudflare's free plan of 100,000 requests a day.
- Example: 500 GB of footage costs about $7.50 a month.

## One-time setup (owner, about 15 minutes)

You need Node.js 18 or later on the PC. Run these in PowerShell inside the engine checkout.

1. **Cloudflare account and R2**
   - Sign in at dash.cloudflare.com and open **R2 Object Storage**.
   - Add a payment method to enable R2. You are only billed above the free tier.
2. **Log in from the PC**
   ```
   cd cloud\vault
   npm install
   npx wrangler login
   ```
3. **Create the bucket**
   ```
   npx wrangler r2 bucket create phase1media
   ```
4. **Deploy the Worker.**
   ```
   npx wrangler deploy
   ```
   - The first time, wrangler may ask you to pick a `workers.dev` subdomain. Any name works.
   - The deploy prints a URL like `https://p1m-vault.<your-subdomain>.workers.dev`.
   - Until step 5 is done, the Worker refuses every request. Only `/health` answers.
5. **Make a token and give it to the Worker.** The token is the vault's only password.
   - Generate one:
     ```
     python -c "import secrets; print(secrets.token_urlsafe(32))"
     ```
   - Store it in the Worker. Run this **inside `cloud\vault`** (elsewhere wrangler can't tell which Worker you
     mean). `wrangler` will ask you to paste the token:
     ```
     npx wrangler secret put VAULT_TOKEN
     ```
   - Keep the token in your password manager.
   - Never paste it into a chat.
   - Check it worked: `curl https://p1m-vault.<your-subdomain>.workers.dev/health` should answer `{"ok":true}`.
6. **Point the PC at the vault.** Open a new terminal after `setx`.
   ```
   setx P1M_VAULT_URL "https://p1m-vault.<your-subdomain>.workers.dev"
   setx P1M_VAULT_TOKEN "<the token>"
   ```
7. **Point Claude cloud sessions at the vault.** Tell Claude the Worker URL, which is not a secret. Claude will then:
   - add `P1M_VAULT_URL` to the cloud environment (you approve the change);
   - ask you for the token through the environment's secure credential form. The token goes in the form, never in chat.

   After that, every cloud session can run `p1m projects` and `p1m sync pull <project>`.
8. **First upload from the PC**
   ```
   p1m sync push --all --dry-run     # shows what would go up
   p1m sync push --all
   ```
   - Footage originals are read, never changed.
   - Symlinked originals (from `p1m ingest`) are followed.

## Daily use

| Task | Command |
|---|---|
| What is stored, and what is on this machine | `p1m projects` |
| Upload the latest work on a project | `p1m sync push <project>` |
| Open a project on another machine | `p1m sync pull <project>` |
| Compare this machine with the vault | `p1m sync status [<project>]` |
| Small machine: no footage or proxies | `p1m sync pull <project> --no-footage --no-proxies` |
| Also keep draft renders | `--previews` |
| Share the PC's SAM 2 masks (saves a cloud session up to ~3 s per masked frame) | `p1m sync push <project> --masks` |
| Find a project | `p1m projects find smith` or `p1m projects find --job <Lovable project id>` |
| Label a project | `p1m projects tag <project> --client "Smith Realty" --tag holiday` |

**Lovable Editor jobs**
- They save their project here after delivery.
- A revision continues the same project.
- `p1m sync pull` brings any job's edit, footage and final onto your PC.
- The cloud environment the routine runs in needs `P1M_VAULT_URL` and the token, the same as step 7.

**What is synced**
- Everything in the project folder, including your own folders such as `audio/`, `luts/`, `graphics/` and `music/`.
- Footage, proxies and exports are included unless you pass `--no-footage`, `--no-proxies` or `--no-exports`.
- Not synced:
  - `masks/` unless you push with `--masks` (masks pushed once stay in the vault, and pull takes them unless
    `--no-masks`);
  - `frames/` and `cache/`, which are rebuilt on demand;
  - draft renders in `renders/`, unless you pass `--previews`;
  - `incoming/` (a job's downloads; `footage/` already has them).

**Paths are made portable on the way up**
- Footage becomes `footage/<file>`.
- Engine files become `${P1M_ENGINE}/…`.
- A project pulled on the PC or in the cloud renders without hand edits.

**Conflicts**
- Each machine remembers what it last synced, in `cache/sync.json`.
- If a file changed both here and in the vault since then, push and pull report a **conflict** and skip it.
  - `push --force` keeps this machine's copy.
  - `pull --force` takes the vault's copy.
- Footage is never overwritten on pull, even with `--force`.
- Deleting a file locally removes it from the project's manifest. The stored object stays in the bucket.

## Naming projects

Use `YYYY-MM_<client>_<slug>`, for example `2026-12_smithrealty_holiday-gift`, so the index sorts by date and
client. Rename before the first push; the folder name is the project's identity in the vault.

## Bucket layout

```
index.json, INDEX.md                    every project: last push, from where, size, latest timeline/export
projects/<project>/manifest.json        file list with sha256 + size (written last: a push is atomic)
projects/<project>/files/<path>         the project's files
```

## Developing the Worker

- `node dev_server.mjs 8787 dev-token` runs it locally with an in-memory R2 (miniflare).
- `tests/test_sync.py` starts it automatically when `node_modules` exists.
- Endpoints:
  - `GET`, `HEAD`, `PUT` on `/o/<key>`;
  - multipart: `POST /mpu/<key>?action=create`, then `PUT ?uploadId&part=N`, then `POST ?action=complete`;
  - `GET /list?prefix=&cursor=`;
  - `GET /health`.
