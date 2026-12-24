"""Phase1Media client edits on Modal: one rented GPU computer per edit (setup: README.md, deploy: deploy.ps1).

    HQ --POST--> start  (checks the job, answers at once)
                   `--> watch (tiny CPU container: tells HQ if the edit's computer dies, runs too long or fails)
                          `--> edit (GPU computer: p1m engine + Claude Code with the owner's API key, then shuts off)

Costs while nothing is being edited: nothing runs. All limits are the constants below."""
import os
import subprocess
import sys
import time
from pathlib import Path

import modal

# ---- limits the owner may change (then run deploy.ps1 again)
MAX_PARALLEL = 10          # computers at once; Modal's free Starter plan allows 10 GPUs
MAX_BUDGET_USD = 6.0       # Claude API spend per try (an estimate Claude Code checks between calls)
MAX_JOB_MIN = 90           # time per try
WATCH_HOURS = 4            # waiting in line + every try together
GPU = "L4"                 # 24 GB; about $0.74 an hour
CPU, MEMORY_MB = 8.0, 32768
RESEARCH_CPU, RESEARCH_MEMORY_MB, RESEARCH_MAX_MIN = 4.0, 16384, 35    # the daily batch of hit reels
EDIT_MODEL = ""            # "" = Claude Code's default model for an API key

REPO = "https://github.com/rorodzn-web/phase1media-engine.git"
NODE = "24.14.0"
CLAUDE_CODE = "2.1.346"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))       # edit_runner.py


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=HERE, capture_output=True, text=True, check=True).stdout.strip()


if modal.is_local():
    # The image is built from GitHub, so deploy.ps1 refuses to run while this commit isn't pushed.
    ENGINE_REF = _git("rev-parse", "HEAD")
    # The slow layer (CUDA, models, Chrome) is rebuilt only when one of these files changes.
    DEPS_REF = _git("log", "-1", "--format=%H", "--", ":/scripts/setup_cloud.sh", ":/scripts/constraints.txt",
                    ":/pyproject.toml",
                    ":/remotion/package-lock.json")
else:
    ENGINE_REF = DEPS_REF = "HEAD"

app = modal.App("phase1media-edits")
secret = modal.Secret.from_name("p1m-claude", required_keys=["ANTHROPIC_API_KEY"])
assets = modal.Volume.from_name("p1m-assets", create_if_missing=True)      # the owner's private sounds and fonts
attempts = modal.Dict.from_name("p1m-attempts", create_if_missing=True)    # attempt id -> {call, since}

light = modal.Image.debian_slim(python_version="3.12").pip_install("fastapi[standard]==0.115.6") \
    .add_local_python_source("edit_runner")

engine = (
    modal.Image.from_registry("ubuntu:24.04", add_python="3.12")
    .apt_install("git", "curl", "ca-certificates", "xz-utils")
    .run_commands(
        f"cd /tmp && curl -fsSLO https://nodejs.org/dist/v{NODE}/node-v{NODE}-linux-x64.tar.xz"
        f" && curl -fsSL https://nodejs.org/dist/v{NODE}/SHASUMS256.txt | grep 'node-v{NODE}-linux-x64.tar.xz$'"
        " | sha256sum -c - && tar -xJf node-*.tar.xz -C /usr/local --strip-components=1 && rm node-*.tar.xz",
        f"npm install -g --no-fund --no-audit @anthropic-ai/claude-code@{CLAUDE_CODE} && claude --version",
        f"git clone --filter=blob:none {REPO} /engine && cd /engine && git checkout -q {DEPS_REF}",
        "cd /engine && P1M_GPU=1 bash scripts/setup_cloud.sh",
    )
    .run_commands(
        f"cd /engine && git fetch -q origin && git checkout -q {ENGINE_REF}"
        " && .venv/bin/python -m pip install -q --no-deps -e . && .venv/bin/p1m schema >/dev/null",
    )
    .env({
        "P1M_ENGINE_DIR": "/engine", "P1M_ASSETS_DIR": "/assets", "P1M_MAX_BUDGET_USD": str(MAX_BUDGET_USD),
        "P1M_MAX_JOB_MIN": str(MAX_JOB_MIN), "P1M_EDIT_MODEL": EDIT_MODEL,
        "P1M_REMOTION_CONCURRENCY": str(int(CPU)),
    })
    .add_local_python_source("edit_runner")
)


# One edit per computer, never reused: no client's footage can be seen by the next edit.
@app.function(image=engine, gpu=GPU, cpu=(CPU, CPU), memory=MEMORY_MB, timeout=MAX_JOB_MIN * 60 + 600, retries=0,
              max_containers=MAX_PARALLEL, single_use_containers=True, restrict_modal_access=True,
              secrets=[secret], volumes={"/assets": assets.read_only()})
def edit(payload: dict) -> dict:
    import edit_runner
    return edit_runner.run(payload)


@app.function(image=light, cpu=0.125, memory=128, timeout=WATCH_HOURS * 3600 + 600, retries=0, max_containers=100)
def watch(payload: dict) -> None:
    import edit_runner as r
    key = payload["attempt"]["id"]
    seen = attempts.get(key)
    if seen:                                   # this watcher was restarted: follow the same edit, never start a second
        call, since = modal.FunctionCall.from_id(seen["call"]), seen["since"]
    else:
        # Also tells HQ the edit arrived, so HQ doesn't hand it to the PC while it waits for a free computer.
        if r.report(payload, "footage", "HQ is getting your edit ready.", 1) == 401:
            print(f"[watch {key[:8]}] replaced before it started")
            return
        call, since = edit.spawn(payload), time.time()
        attempts[key] = {"call": call.object_id, "since": since}
    message, reason = r.BROKE, ""
    try:
        res = call.get(timeout=max(1, since + WATCH_HOURS * 3600 - time.time()))
        if res["ok"]:
            return
        message, reason = res["message"], res["reason"]
    except (TimeoutError, modal.exception.TimeoutError):     # our wait ran out, or Modal's own limit on the edit
        message, reason = r.TOO_LONG, "time_limit"
        call.cancel(terminate_containers=True)
    except Exception as e:  # noqa: BLE001 - the computer ran out of memory or was lost
        reason = type(e).__name__
    # If Claude already reported the failure with a clear reason, keep that one.
    code = None if reason == "reported_failed" else r.report(payload, "failed", message)
    print(f"[watch {key[:8]}] ended without a video: {reason} (HQ answered {code})")


# HQ must send the proxy token (Modal-Key / Modal-Secret headers); Modal refuses everyone else before this runs.
@app.function(image=light, cpu=0.125, memory=256, timeout=60, max_containers=2)
@modal.fastapi_endpoint(method="POST", label="p1m-start-edit", requires_proxy_auth=True)
def start(payload: dict):
    from fastapi.responses import JSONResponse

    import edit_runner
    try:
        edit_runner.check_payload(payload)
    except edit_runner.BadPayload as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"ok": True, "call_id": watch.spawn(payload).object_id}


# The daily batch of hit reels (HQ auto-research): one computer, one batch at a time, no API key on it.
@app.function(image=engine, gpu=GPU, cpu=(RESEARCH_CPU, RESEARCH_CPU), memory=RESEARCH_MEMORY_MB,
              timeout=RESEARCH_MAX_MIN * 60, retries=0, max_containers=1, single_use_containers=True,
              restrict_modal_access=True)
def measure_reels(payload: dict) -> dict:
    import edit_runner
    return edit_runner.run_research(payload, limit=(RESEARCH_MAX_MIN - 2) * 60)


@app.function(image=light, cpu=0.125, memory=256, timeout=60, max_containers=2)
@modal.fastapi_endpoint(method="POST", label="p1m-measure-reels", requires_proxy_auth=True)
def start_research(payload: dict):
    from fastapi.responses import JSONResponse

    import edit_runner
    try:
        spec = edit_runner.check_research(payload)
    except edit_runner.BadPayload as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    return {"ok": True, "call_id": measure_reels.spawn(spec).object_id}


# `modal run cloud/modal/app.py::check` - a minute of one GPU computer (about a cent), no Claude spend.
@app.function(image=engine, gpu=GPU, cpu=(CPU, CPU), memory=MEMORY_MB, timeout=900,
              volumes={"/assets": assets.read_only()})
def check() -> None:
    import edit_runner as r
    env = r.child_env({**os.environ, "ANTHROPIC_API_KEY": ""}, r.ENGINE)
    print("owner sounds and fonts:", r.install_assets(r.ASSETS, r.ENGINE))
    for cmd in (["nvidia-smi", "-L"], ["python", "scripts/pin_versions.py", "--check"], ["claude", "--version"], ["p1m", "doctor"],
                ["python", "-c", "import torch, ctranslate2, sam2; print('cuda', torch.cuda.is_available(),"
                                 " ctranslate2.get_cuda_device_count()); import os; print('cpus', os.cpu_count())"],
                ["python", "-c", "import subprocess, tempfile; from pathlib import Path as P;"
                                 " from p1m.analysis.transcribe import transcribe_source;"
                                 " from p1m.jobs.research import reel_transcriber; d = P(tempfile.mkdtemp());"
                                 " subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',"
                                 " 'sine=300:duration=3', str(d / 'a.m4a')], check=True);"
                                 " t = transcribe_source(d / 'a.m4a', d, reel_transcriber(), language=None)[0];"
                                 " print('whisper ok, heard a', round(t['duration'], 1), 's file')"],
                # the isolation that hides the API key from Claude's commands: graphics card and internet still work
                [*r.ISOLATE, "python", "-c",
                 "import torch, os, urllib.request as u; from p1m.env.gpu import libplacebo_available as h;"
                 " print('isolated: cuda', torch.cuda.is_available(), '| hdr', h(), '| programs it can see',"
                 " sum(p.isdigit() for p in os.listdir('/proc')), '| hq',"
                 " u.urlopen(u.Request('https://phase1mediahq.lovable.app/home', headers={'User-Agent': 'p1m-engine/1.0'})).status)"],
                [*r.ISOLATE, "bash", "-c", "cd remotion && npx remotion browser ensure | tail -3"]):
        p = subprocess.run(cmd, cwd=r.ENGINE, env=env, capture_output=True, text=True)
        print(f"--- {' '.join(c for c in cmd if c not in r.ISOLATE)[:60]}: exit {p.returncode}\n{(p.stdout + p.stderr)[-3000:]}")


# `modal run cloud/modal/app.py::check_claude` - Claude Code runs one real command with the same settings as an edit.
# Costs a few cents of Claude. A failure here is what would send a client's edit to the PC.
@app.function(image=engine, gpu=GPU, cpu=(CPU, CPU), memory=MEMORY_MB, timeout=600, secrets=[secret])
def check_claude() -> None:
    import edit_runner as r
    env = r.child_env(dict(os.environ), r.ENGINE)
    cmd = r.command(r.Path("none.json"), False, {"P1M_MAX_BUDGET_USD": "0.50", "P1M_EDIT_MODEL": EDIT_MODEL})
    cmd[cmd.index("-p") + 1] = ("Run this one command with Bash and answer with its exact output only: "
                                "p1m --help >/dev/null && echo ENGINE_OK key=$(cat /proc/[0-9]*/environ | "
                                "tr '\\0' '\\n' | grep -c sk-ant)")
    with r.key_gate(os.environ["ANTHROPIC_API_KEY"].strip()) as door:
        out = subprocess.run([*r.ISOLATE, *cmd], cwd=r.ENGINE, env={**env, **door}, stdin=subprocess.DEVNULL,
                             capture_output=True, text=True)
    res = r.claude_result(out.stdout)
    print(r.redact(f"exit {out.returncode}, cost ${res.get('total_cost_usd')} {list(res.get('modelUsage') or {})}: {res.get('result') or out.stdout[-800:]}"
                   f" {out.stderr[-800:]}"))
