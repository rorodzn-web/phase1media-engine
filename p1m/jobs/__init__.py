"""Edit jobs from the Editor app (contract: docs/JOB_CONTRACT_V2.md): parse a v1/v2 payload, keep its secrets in a
gitignored job folder, run the mechanical steps (download in order -> ingest -> transcribe -> analyze -> base cut),
report progress with a percent, render with live percent, deliver, and push/pull the job state.

The editorial judgement (beat sheet, frame checks, notes) stays with Claude, which runs these steps through
`p1m job ...` (skill p1m-cloud-job). Nothing here prints a token or a signed URL."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..project import ENGINE_ROOT
from ..util import P1MError

JOBS_ROOT = ENGINE_ROOT / "jobs"
# What the client may read when a computer has to pass an edit on. The real reason goes in `problems`.
PASSED_ON = "HQ is moving your edit to a computer that has the right version."
STAGES = ["footage", "references", "editing", "rendering", "completed", "failed"]
# stage -> (start, end) of the overall bar (docs/JOB_CONTRACT_V2.md §6)
BAR = {"footage": (0, 15), "references": (15, 20), "editing": (20, 55), "rendering": (55, 98), "completed": (100, 100)}

# v1 display names from the old Create page -> catalog style ids
V1_STYLES = {"talking head": "talking_head", "fast-paced social": "talking_head", "high-energy brand": "talking_head",
             "minimal clean": "talking_head", "event recap": "talking_head", "cinematic promo": "property_promo"}


# ---------------------------------------------------------------------------------------------------- payload
@dataclass
class Job:
    project_id: str
    name: str
    version: int
    runner: str
    attempt_id: str | None
    clips: list[dict]                     # ordered footage clips {order, name, url, size, duration}
    references: list[dict]
    reference_url: str | None
    selection: dict
    output: dict
    notes: str
    revision: dict | None
    endpoints: dict                       # {"progress": url, "output": url, "jobstate": url|None}
    auth: str                             # "Bearer <token>" - never print
    upload_mode: str = "sequence"
    broll: list[dict] = field(default_factory=list)   # extra shots (role "broll"): laid over the voice, never ingested
    raw: dict = field(default_factory=dict, repr=False)

    @property
    def slug(self) -> str:
        """Engine project folder. A manual edit works in the folder of the edit it was made from (its `workspace`:
        the original edit, a revision, or - through a chain of manual edits - the first one that ran the engine)."""
        ws = (self.raw.get("manual_edit") or {}).get("workspace") if self.raw.get("job") == "manual_edit" else None
        pid, name = (ws["project_id"], ws.get("project_name") or "") if ws and ws.get("project_id") else (
            self.project_id, self.name)
        base = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:40] or "job"
        return f"{base}-{str(pid)[:8]}"

    def public(self) -> dict:
        """Everything safe to log or show: no token, no signed URLs."""
        return {"project_id": self.project_id, "name": self.name, "slug": self.slug, "payload_version": self.version,
                "runner": self.runner, "attempt_id": self.attempt_id, "upload_mode": self.upload_mode,
                "clips": [{k: c.get(k) for k in ("order", "name", "size", "duration")} for c in self.clips],
                "broll": [{k: c.get(k) for k in ("order", "name", "size", "duration")} for c in self.broll],
                "references": len(self.references), "reference_url": bool(self.reference_url),
                "selection": self.selection, "notes": self.notes,
                "output": {k: ({"name": v.get("name"), "size": v.get("size")} if k == "track" else v)
                           for k, v in self.output.items()},
                "revision": {k: v for k, v in (self.revision or {}).items() if k != "previous_video_url"} or None,
                "manual_edit": ({"base_version": self.manual.get("base_version"),
                                 "steps": len(self.manual.get("steps") or [])} if self.manual else None)}

    @property
    def manual(self) -> dict | None:
        """The timeline editor's change list (job "manual_edit"), else None."""
        return self.raw.get("manual_edit") if self.raw.get("job") == "manual_edit" else None


def parse_payload(p: dict[str, Any]) -> Job:
    if p.get("job") not in ("video_edit", "manual_edit"):
        raise P1MError("not a video_edit / manual_edit job payload")
    pid = str(p.get("project_id") or "")
    if not re.fullmatch(r"[0-9a-f-]{36}", pid):
        raise P1MError("payload has no valid project_id")
    pr = p.get("progress_reporting") or {}
    auth = (pr.get("headers") or {}).get("Authorization", "")
    if not re.fullmatch(r"Bearer [a-f0-9]{64}", auth):
        raise P1MError("payload has no per-job callback token")
    v = int(p.get("payload_version") or 1)
    if v >= 2 and p.get("clips"):
        clips = sorted([c for c in p["clips"] if c.get("kind", "footage") == "footage"],
                       key=lambda c: c.get("order", 0))
        refs = [c for c in p["clips"] if c.get("kind") == "reference"] + list(p.get("references") or [])
    else:
        clips = [{**c, "order": i + 1} for i, c in enumerate(p.get("footage") or [])]
        refs = list(p.get("references") or [])
    broll = [c for c in clips if c.get("role") == "broll"]
    clips = [c for c in clips if c.get("role") != "broll"]
    if not clips:
        raise P1MError("payload has no footage clips")
    sel = dict(p.get("selection") or {})
    if isinstance(sel.get("style"), dict):          # the app now sends {"preset": "<style id>"}
        sel["style"] = sel["style"].get("preset") or sel["style"].get("id")
    if not sel.get("style"):
        sel["style"] = V1_STYLES.get(str(p.get("editing_style", "")).lower(), "talking_head")
    sel.setdefault("captions", None)
    sel.setdefault("effects", None)
    sel.setdefault("intensity", "balanced")
    out = dict(p.get("output") or {})
    aspect = ((p.get("settings") or {}).get("aspect") or [None])[0] if not out.get("aspect") else out["aspect"]
    out.setdefault("aspect", aspect or "9:16")
    out.setdefault("resolution", "1080p")
    out.setdefault("music", "sfx_only")
    # "Use my track": the owner's audio arrives as a clip of kind "music" (+ output.music_license)
    track = next((c for c in (p.get("clips") or []) if c.get("kind") == "music"), None)
    if track:
        out["track"] = {k: track[k] for k in ("name", "url", "size") if k in track}
    js = p.get("job_state") or {}
    return Job(project_id=pid, name=str(p.get("project_name") or "Untitled"), version=v,
               runner=(p.get("attempt") or {}).get("runner", "cloud"), attempt_id=(p.get("attempt") or {}).get("id"),
               clips=clips, references=refs, reference_url=p.get("reference_url"), selection=sel, output=out,
               notes=str(p.get("notes") or p.get("creative_direction") or ""), revision=p.get("revision"),
               endpoints={"progress": pr.get("url"), "output": (p.get("video_delivery") or {}).get("url"),
                          "jobstate": js.get("url")},
               auth=auth, upload_mode=p.get("upload_mode") or ("single" if len(clips) == 1 else "sequence"),
               broll=broll, raw=p)


# ---------------------------------------------------------------------------------------------------- job folder
def job_dir(project_id: str) -> Path:
    return JOBS_ROOT / project_id


def save_job(job: Job) -> Path:
    d = job_dir(job.project_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "payload.json").write_text(json.dumps(job.raw), encoding="utf-8")     # secrets: gitignored folder only
    (d / "job.json").write_text(json.dumps(job.public(), indent=1), encoding="utf-8")
    return d


def load_job(project_id: str) -> Job:
    p = job_dir(project_id) / "payload.json"
    if not p.exists():
        raise P1MError(f"no job folder for {project_id} (run `p1m job init` first)")
    return parse_payload(json.loads(p.read_text(encoding="utf-8")))


# ---------------------------------------------------------------------------------------------------- HTTP
# Cloudflare in front of the app's storage refuses urllib's default User-Agent (error 1010, HTTP 403)
UA = {"User-Agent": "p1m-engine/1.0 (+phase1media render worker)"}


def _post(url: str, auth: str, body: dict, timeout: int = 30) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": auth, "Content-Type": "application/json", **UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            data = json.loads(e.read() or b"{}")
        except ValueError:
            data = {}
        return e.code, data


def post_retry(url: str, auth: str, body: dict, tries: int = 3) -> tuple[int, dict]:
    """Retry network errors and 5xx with backoff; 4xx are final (401 = token replaced by a newer attempt)."""
    last: tuple[int, dict] = (0, {})
    for k in range(tries):
        try:
            last = _post(url, auth, body)
            if last[0] < 500:
                return last
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = (0, {"error": type(e).__name__})
        time.sleep(2 * (k + 1))
    return last


def overall(stage: str, frac: float | None) -> int | None:
    """Stage-local fraction (0..1) -> the overall bar percent the app shows."""
    if stage not in BAR:
        return None
    a, b = BAR[stage]
    return int(round(a + (b - a) * max(0.0, min(1.0, frac if frac is not None else 0.0))))


def report(job: Job, stage: str, message: str, percent: int | None = None, engine: dict | None = None) -> bool:
    if stage not in STAGES:
        raise P1MError(f"unknown stage {stage}")
    body = {"project_id": job.project_id, "stage": stage, "message": message.strip()[:1000] or stage}
    if job.raw.get("engine"):                                       # which version really made it (docs/RELEASES.md)
        from ..release.core import git_sha
        body["engine"] = {"sha": git_sha(ENGINE_ROOT), "runner": os.environ.get("P1M_RUNNER") or job.runner, **(engine or {})}
    if percent is not None:
        body["percent"] = int(max(0, min(100, percent)))
    code, _ = post_retry(job.endpoints["progress"], job.auth, body)
    if code == 401:
        raise SupersededError("this attempt's token was replaced (the job moved to another runner): stop work")
    if code == 200 and (d := job_dir(job.project_id)).is_dir():     # the Modal runner reads how the job ended here
        (d / "last_report.json").write_text(json.dumps({"stage": stage}), encoding="utf-8")
    return code == 200


class SupersededError(P1MError):
    """The app moved this job to another attempt; the runner must stop quietly."""


# ---------------------------------------------------------------------------------------------------- steps
def _p1m(*args: str, log=print) -> None:
    exe = Path(sys.executable).with_name("p1m.exe" if sys.platform == "win32" else "p1m")
    cmd = [str(exe) if exe.exists() else sys.executable, *([] if exe.exists() else ["-m", "p1m.cli"]), *args]
    r = subprocess.run(cmd, cwd=ENGINE_ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    tail = "\n".join(ln for ln in (r.stdout + r.stderr).splitlines() if "Fontconfig" not in ln)[-1500:]
    if r.returncode:
        raise P1MError(f"p1m {args[0]} failed: {tail}")
    log(tail[-400:])


def _download(url: str, dest: Path, size: int | None) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    for k in range(3):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
            if size and abs(tmp.stat().st_size - int(size)) > 1024:
                raise P1MError(f"size mismatch for {dest.name}")
            tmp.replace(dest)
            return
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise P1MError(f"download link expired or refused (HTTP {e.code})") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(3 * (k + 1))
    raise P1MError(f"download failed for {dest.name}")


def download_broll(job: Job, root: Path, log=print) -> list[Path]:
    """The client's extra shots go to projects/<slug>/broll/, out of the ingest, so they never join the main cut."""
    out = []
    for k, c in enumerate(job.broll):
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(c.get("name") or f"broll{k + 1}.mp4"))
        dest = root / "broll" / f"{k + 1:02d}_{safe}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            _download(c["url"], dest, c.get("size"))
        out.append(dest)
        log(f"  b-roll saved: broll/{dest.name}")
    return out


def require_version(job: Job) -> None:
    """A job sent for a release only runs on exactly that release, on a computer that can make its look. Otherwise HQ is
    told why, so it can use another computer, and nothing is rendered here."""
    from ..release import Incompatible, check_job
    try:
        check_job(job.raw, ENGINE_ROOT)
    except Incompatible as e:
        report(job, "failed", PASSED_ON, engine={"refused": e.code, "problems": [p[:200] for p in e.problems[:5]]})
        raise P1MError(f"not run here ({e.code}): {e}") from None


def init_job(payload: dict, *, preset: str = "talking_head_high_retention", log=print) -> Job:
    """footage stage: download in order, init, ingest, transcribe, analyze, base cut."""
    job = parse_payload(payload)
    save_job(job)
    require_version(job)
    report(job, "footage", f"Downloading {len(job.clips)} clip(s).",
           overall("footage", 0.0))
    from ..project import Project
    try:
        Project.open(job.slug)
    except Exception:  # noqa: BLE001 - not there yet
        _p1m("init", job.slug, log=log)
    inc = ENGINE_ROOT / "projects" / job.slug / "incoming"
    inc.mkdir(parents=True, exist_ok=True)
    files = []
    for k, c in enumerate(job.clips):
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(c.get("name") or f"clip{k + 1}.mp4"))
        dest = inc / f"{int(c.get('order', k + 1)):02d}_{safe}"
        if not dest.exists():
            _download(c["url"], dest, c.get("size"))
        files.append(dest)
        report(job, "footage", f"Downloaded clip {k + 1} of {len(job.clips)}.", overall("footage", 0.3 * (k + 1) / len(job.clips)))
    track = job.output.get("track")
    if track and track.get("url"):                                   # "Use my track": stays out of the ingest
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", str(track.get("name") or "track.mp3"))
        tdest = inc.parent / "music" / safe
        tdest.parent.mkdir(parents=True, exist_ok=True)
        if not tdest.exists():
            _download(track["url"], tdest, track.get("size"))
        log(f"  music track saved: music/{safe} (licence: {'given' if job.output.get('music_license') else 'MISSING'})")
    download_broll(job, inc.parent, log)
    _p1m("ingest", job.slug, *map(str, files), log=log)              # ingest order = clip order = edit order
    report(job, "footage", "Transcribing the speech.", overall("footage", 0.45))
    _p1m("transcribe", job.slug, log=log)
    report(job, "footage", "Analysing shots, audio and where the speaker is.", overall("footage", 0.7))
    _p1m("analyze", job.slug, log=log)
    _p1m("plan", job.slug, "--preset", preset, log=log)
    from ..analysis.dialogue import cut_lines
    from ..project import Project
    for f in sorted(Project.open(job.slug).dir("analysis").glob("*.dialogue.json")):
        for line in cut_lines(json.loads(f.read_text(encoding="utf-8"))):
            log(f"  {f.name.split('.')[0]}: {line}")
    report(job, "footage", "Footage ready: first cut assembled.", overall("footage", 1.0))
    return job


# render log line -> stage-local fraction of the rendering bar
_RENDER_MARKS = [(r"\[render\] (draft|final)", 0.02), (r"\[composite\] depth layers", 0.05),
                 (r"\[composite\] mixing audio", 0.45), (r"\[composite\] rendering plate", 0.5),
                 (r"\[composite\] Remotion", 0.62), (r"\[render\] validation", 0.97)]


def render_job(project_id: str, *, final: bool = True, log=print) -> dict:
    """rendering stage with live percent (masks + Remotion segments drive the bar)."""
    from ..project import Project
    from ..render.pipeline import render
    from ..timeline.store import TimelineStore
    job = load_job(project_id)
    proj = Project.open(job.slug)
    tl = TimelineStore(proj).load()
    state = {"frac": 0.0, "masks": 0, "masks_total": max(1, len(tl.masks) or 1), "last": 0.0, "seg": (0, 1)}
    report(job, "rendering", f"Rendering the {'final' if final else 'draft'} video.", overall("rendering", 0.0))

    def on_log(line: str) -> None:
        log(line)
        frac = state["frac"]
        for pat, f in _RENDER_MARKS:
            if re.search(pat, line):
                frac = max(frac, f)
        if line.strip().startswith("[mask]"):
            state["masks"] += 1
            frac = max(frac, 0.05 + 0.38 * min(1.0, state["masks"] / max(state["masks_total"], state["masks"] + 1)))
        m = re.search(r"\[segments\] rendering (\d+)/(\d+)", line)
        if m:
            frac = max(frac, 0.62 + 0.3 * (1 - int(m.group(1)) / max(1, int(m.group(2)))))
        if frac - state["last"] >= 0.08 or (frac >= 0.97 > state["last"]):
            state["last"] = frac
            report(job, "rendering", "Rendering: " + _human(line), overall("rendering", frac))
        state["frac"] = frac

    mode = "final" if final else "draft"
    target = proj.dir("exports" if final else "previews") / f"{job.slug}_v{tl.version:04d}_{mode}.mp4"
    info = {sid: s["probe"] for sid, s in proj.meta["sources"].items() if sid in tl.sources}
    res = render(tl, target, proj.root, mode=mode, workdir=proj.dir("cache") / f"render_v{tl.version}",
                 source_info=info, log=on_log)
    if not res["validation"]["ok"]:
        raise P1MError("render QA failed: " + ", ".join(c["name"] for c in res["validation"]["checks"] if not c["ok"]))
    return res


def _human(line: str) -> str:
    line = re.sub(r"\s+", " ", line.strip())
    if "[mask]" in line:
        return "masking the speaker for the behind-the-head words."
    if "Remotion" in line or "[segments]" in line:
        return "drawing the text and graphics."
    if "mixing audio" in line:
        return "mixing the sound."
    if "validation" in line:
        return "checking the finished video."
    return "working."


def deliver(project_id: str, video: Path, summary: str) -> None:
    job = load_job(project_id)
    name = re.sub(r"[^A-Za-z0-9._-]", "_", f"{job.slug}-final.mp4")[:100]
    code, data = post_retry(job.endpoints["output"], job.auth, {"project_id": job.project_id, "filename": name})
    if code == 401:
        raise SupersededError("this attempt's token was replaced: not uploading")
    if code != 200 or not data.get("upload_url"):
        report(job, "failed", f"Couldn't get an upload link for the video (HTTP {code}).")
        raise P1MError(f"edit-output HTTP {code}")
    if data.get("multipart") and Path(video).stat().st_size > SINGLE_PUT_MAX:
        _put_parts(data["multipart"], Path(video))
    else:
        _put(data["upload_url"], Path(video), "video/mp4")
    report(job, "completed", summary or "Your edit is ready.", 100)


# Cloudflare refuses request bodies over 100 MB; HQ then also gives a `multipart` link for the brand's folder.
SINGLE_PUT_MAX = 90 * 1024 * 1024


def _put_parts(mp: dict, f: Path) -> None:
    """Uploads a large video in parts to the client storage (cloud/client-files)."""
    url, size = mp["url"], int(mp["part_size"])

    def call(method: str, query: str, body: bytes = b"") -> dict:
        for k in range(4):
            try:
                req = urllib.request.Request(f"{url}&{query}", data=body, method=method,
                                             headers={"Content-Type": "application/octet-stream", **UA})
                with urllib.request.urlopen(req, timeout=600) as r:
                    return json.loads(r.read() or b"{}")
            except urllib.error.HTTPError as e:
                if e.code < 500:
                    raise P1MError(f"upload refused (HTTP {e.code})") from None
            except (urllib.error.URLError, TimeoutError, OSError):
                pass
            time.sleep(3 * (k + 1))
        raise P1MError("upload failed after 4 tries")

    uid = urllib.parse.quote(call("POST", "action=create")["uploadId"], safe="")
    parts = []
    with open(f, "rb") as fh:
        while chunk := fh.read(size):
            parts.append(call("PUT", f"uploadId={uid}&part={len(parts) + 1}", chunk))
    done = call("POST", f"action=complete&uploadId={uid}", json.dumps({"parts": parts}).encode())
    if done.get("size") != f.stat().st_size:
        raise P1MError("the uploaded video is incomplete")


def _put(url: str, f: Path, ctype: str) -> None:
    for k in range(3):
        try:
            req = urllib.request.Request(url, data=f.read_bytes(), method="PUT", headers={"Content-Type": ctype, **UA})
            with urllib.request.urlopen(req, timeout=600) as r:
                if r.status < 300:
                    return
        except urllib.error.HTTPError as e:
            if e.code < 500:
                raise P1MError(f"upload refused (HTTP {e.code})") from None
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(5 * (k + 1))
    raise P1MError("upload failed after 3 tries")


def state_push(project_id: str, log=print) -> bool:
    """Job state (timelines, transcripts, analysis, plan; no footage, no masks) -> private jobstate bucket."""
    from ..bundle import export_bundle
    from ..project import Project
    job = load_job(project_id)
    if not job.endpoints.get("jobstate"):
        log("  no job_state endpoint in this payload (v1): state kept locally only")
        return False
    tmp = job_dir(project_id) / "state"
    shutil.rmtree(tmp, ignore_errors=True)
    export_bundle(Project.open(job.slug), tmp, footage_mode="none")
    z = job_dir(project_id) / "state.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in tmp.rglob("*"):
            if p.is_file():
                zf.write(p, p.relative_to(tmp))
    code, data = post_retry(job.endpoints["jobstate"], job.auth, {"project_id": job.project_id, "op": "upload"})
    if code != 200 or not data.get("upload_url"):
        log(f"  job state upload link refused (HTTP {code})")
        return False
    _put(data["upload_url"], z, "application/zip")
    return True


def state_pull(project_id: str, log=print) -> Path | None:
    """For a revision: download the parent's state zip into the job folder (None when there is none)."""
    job = load_job(project_id)
    if not job.endpoints.get("jobstate"):
        return None
    code, data = post_retry(job.endpoints["jobstate"], job.auth, {"project_id": job.project_id, "op": "download"})
    if code != 200 or not data.get("download_url", data.get("url")):
        log(f"  no parent job state (HTTP {code}); rebuild from the previous video")
        return None
    z = job_dir(project_id) / "parent_state.zip"
    _download(data.get("download_url") or data["url"], z, None)
    out = job_dir(project_id) / "parent_state"
    shutil.rmtree(out, ignore_errors=True)
    with zipfile.ZipFile(z) as zf:
        for m in zf.namelist():                      # no path traversal from a downloaded zip
            if m.startswith(("/", "\\")) or ".." in Path(m).parts:
                raise P1MError("unsafe path in job state zip")
        zf.extractall(out)
    return out


def fetch_brand_logo(url: str, folder: Path, max_bytes: int = 10_000_000, stem: str = "logo") -> Path | None:
    """Download the client's logo (signed HQ link) once into the job's project folder. Images only (PNG / JPEG /
    WebP / SVG by content type); anything else, or a failure, returns None and the logo bug is skipped."""
    import urllib.request
    types = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp", "image/svg+xml": ".svg"}
    folder.mkdir(parents=True, exist_ok=True)
    for ext in types.values():
        if (folder / f"{stem}{ext}").exists():
            return folder / f"{stem}{ext}"
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            ext = types.get((r.headers.get("Content-Type") or "").split(";")[0].strip().lower())
            data = r.read(max_bytes + 1)
    except Exception:
        return None
    if not ext or len(data) > max_bytes or not data:
        return None
    out = folder / f"{stem}{ext}"
    out.write_bytes(data)
    return out
