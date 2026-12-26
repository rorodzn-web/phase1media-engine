# Client files: one private R2 folder per brand

Client uploads and finished videos live in the bucket `phase1media-clients`, behind the Worker `p1m-client-files`.
It is separate from the vault (`cloud/vault`), which holds the studio's own projects.

```
clients/_index.json                              brand id -> name
clients/<brand id>/_brand.txt                    made when the brand is created
clients/<brand id>/<edit id>/originals/<clip>    uploaded from the brand's Upload page, straight from the browser
clients/<brand id>/<edit id>/finished/<video>    delivered by the machine that made the edit
```

**Access.** HQ is the only one that can sign passes (secret `CLIENT_FILES_SECRET` in HQ = `FILES_SECRET` here).
A pass allows one action on one file until it expires. The browser and the editing machine never hold a key, and a
machine working on one edit can read that edit's files only. Deleting is limited to one brand's files per pass.
Emptying a whole brand needs its own kind of pass (`brand`), which HQ signs only for the owner's "Delete brand"; the
brand's folder is forgotten only when no file is left in it.

**Deploy** (from this folder; `wrangler` is installed in `../vault`):
```
npx wrangler r2 bucket create phase1media-clients
npx wrangler secret put FILES_SECRET
npx wrangler deploy
```
**Test:** `node test.mjs` (in-memory bucket). To change the secret, save the new value here and in HQ: old links stop
working at once.
