"""The daily batch of hit reels on Modal (HQ auto-research, 2026-12-24).

HQ picks the hits, queues them and starts one GPU computer. That computer asks HQ for one reel at a time
(`/api/public/research-claim`), measures it exactly like the studio PC does (`research.run`) and posts the facts back
(`/api/public/research-result`) until nothing is waiting, then says it is done (`/api/public/research-finish`). The
speech model is loaded once for the whole batch. Videos are deleted right after measuring.

    python -m p1m.jobs.research_batch < {"base": "https://…", "batch_id": "…", "token": "…"}
"""
from __future__ import annotations

import json
import sys
import time

from ..util import P1MError
from . import _post, post_retry
from . import research

MAX_REELS = 60
MAX_SECONDS = 25 * 60          # stop taking new reels after this; Modal stops the computer at 35 minutes
MAX_FAILS_IN_A_ROW = 8         # e.g. Instagram stopped answering: don't keep knocking (nor pay for it)
CLAIM_TIMEOUT_S = 90           # HQ may first ask Meta for a fresh video link
PAUSE_S = 2.0                  # between page downloads
TEXT_SECONDS = 20.0            # on-screen text is read only this far (the hook): it takes most of the time


def run(spec: dict, log=print, sleep=time.sleep, clock=time.monotonic) -> dict:
    base, auth = spec["base"].rstrip("/"), f"Bearer {spec['token']}"
    me = {"batch_id": spec["batch_id"]}
    t0, measured, failed, in_a_row, note = clock(), 0, 0, 0, None
    transcriber = None
    seen: set[str] = set()
    while measured + failed < MAX_REELS:
        if clock() - t0 > MAX_SECONDS:
            note = "time limit"
            break
        if in_a_row >= MAX_FAILS_IN_A_ROW:
            note = f"{in_a_row} reels in a row failed"
            break
        try:
            code, data = _post(f"{base}/api/public/research-claim", auth, me, timeout=CLAIM_TIMEOUT_S)
        except OSError as e:
            code, data = 0, {"error": type(e).__name__}
        if code != 200:
            note = f"HQ refused the next reel (HTTP {code})"
            break
        job = data.get("job")
        if not job or job["job_id"] in seen:      # a reel given back for a retry waits for tomorrow's batch
            break
        seen.add(job["job_id"])
        body = {**me, "job_id": job["job_id"], "token": job["token"]}
        try:
            if transcriber is None:
                transcriber = research.reel_transcriber()
            observed = research.run(job, log=log, transcriber=transcriber, text_seconds=TEXT_SECONDS)
            # a reel without its words teaches nothing, and a broken speech tool must stop the batch, not pass as done
            deaf = next((u for u in observed.get("unavailable", []) if u.startswith("transcript:")), None)
            if deaf:
                raise P1MError(deaf)
            body["observed"] = observed
            ok = True
        except Exception as e:  # noqa: BLE001 - one bad reel never stops the batch
            body["error"] = str(e)[:380] or type(e).__name__
            ok = False
            log(f"[research] reel {job.get('reel_id')} failed: {type(e).__name__}")
        code, _ = post_retry(f"{base}/api/public/research-result", auth, body)
        ok = ok and code == 200
        measured, failed, in_a_row = (measured + 1, failed, 0) if ok else (measured, failed + 1, in_a_row + 1)
        if job.get("page_url"):
            sleep(PAUSE_S)
    result = {"measured": measured, "failed": failed, "seconds": round(clock() - t0), "note": note}
    post_retry(f"{base}/api/public/research-finish", auth, {**me, **result})
    return result


if __name__ == "__main__":
    print(json.dumps(run(json.load(sys.stdin), log=lambda *a: print(*a, file=sys.stderr))))
