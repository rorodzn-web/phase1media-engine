#!/usr/bin/env bash
# Phase1Media engine - non-interactive setup for the Claude Code cloud routine (Linux container, CPU only).
# Integration plan P0 (docs/INTEGRATION_PLAN.md). Idempotent: safe to re-run in the same container.
#
# What it installs (all free / open licences):
#   apt:    ffmpeg (with libass + libx264), fonts/libs Chrome needs, git
#   python: ./.venv with CPU-only torch, p1m[asr,dev], SAM 2 (Meta, Apache-2.0)
#   models: SAM 2.1 'small' checkpoint (~185 MB, Apache-2.0) -> models/sam2/
#           Whisper weights download on first `p1m transcribe` (Hugging Face, MIT)
#   node:   remotion deps (npm ci) + Remotion's pinned headless Chrome
# Network hosts needed: archive.ubuntu.com/security.ubuntu.com (apt), pypi.org + files.pythonhosted.org,
#   download.pytorch.org, github.com (sam2 source), dl.fbaipublicfiles.com (SAM 2 weights), huggingface.co +
#   cdn-lfs*.huggingface.co (Whisper), registry.npmjs.org, storage.googleapis.com/remotion.media (Chrome),
#   api.openverse.org + freesound.org + cdn.freesound.org (only for `p1m sfx-source`).
set -euo pipefail
cd "$(dirname "$0")/.."
log() { printf '\n== %s\n' "$*"; }
SUDO=""; [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && SUDO="sudo"

log "system packages"
if command -v apt-get >/dev/null; then
  export DEBIAN_FRONTEND=noninteractive
  $SUDO apt-get update -qq
  $SUDO apt-get install -y -qq --no-install-recommends ffmpeg git ca-certificates curl \
    python3-venv python3-pip fontconfig \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 \
    libxfixes3 libxrandr2 libgbm1 libasound2t64 libpango-1.0-0 libcairo2 >/dev/null 2>&1 \
  || $SUDO apt-get install -y -qq --no-install-recommends ffmpeg git ca-certificates curl python3-venv \
    python3-pip fontconfig libnss3 libgbm1 libasound2 >/dev/null
fi
# capture first: under pipefail, `ffmpeg | grep -q` fails (grep exits early -> ffmpeg SIGPIPE 141) even when found
FILTERS=$(ffmpeg -hide_banner -filters 2>/dev/null || true)
grep -q " ass " <<<"$FILTERS" || { echo "ERROR: ffmpeg lacks libass"; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3, 10), sys.version' || { echo "ERROR: need Python 3.10+"; exit 1; }
# process.exit needs a number (Node >= 20 throws on a boolean)
node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 18 ? 1 : 0)' \
  || { echo "ERROR: need Node 18+ (found $(node --version 2>&1))"; exit 1; }

log "python venv (CPU torch)"
[ -d .venv ] || python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q --upgrade pip
python -m pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu
python -m pip install -q -e ".[asr,dev]"
# reference analysis OCR (Apache-2.0; models bundled), optional: rapidocr_onnxruntime 1.4+ has no wheels for
# Python >= 3.13, so a failure here only disables `p1m analyze-ref` OCR. --no-deps: it would pull GUI opencv-python
python -m pip install -q -e ".[ref]" 2>/dev/null || echo "WARN: [ref] extra unavailable on $(python -V); analyze-ref OCR disabled"
python -c 'import rapidocr_onnxruntime' 2>/dev/null || python -m pip install -q --no-deps "rapidocr_onnxruntime>=1.4,<2" \
  || echo "WARN: rapidocr_onnxruntime unavailable on $(python -V); analyze-ref OCR disabled"
# no build isolation: sam2's build requires torch, and an isolated build would pull the multi-GB CUDA torch;
# SAM2_BUILD_CUDA=0 skips the optional CUDA extension (CPU host)
python -m pip install -q setuptools wheel
python -c 'import sam2' 2>/dev/null || SAM2_BUILD_CUDA=0 python -m pip install -q --no-build-isolation \
  "git+https://github.com/facebookresearch/sam2.git"

log "SAM 2.1 small checkpoint (CPU default)"
mkdir -p models/sam2
ck=models/sam2/sam2.1_hiera_small.pt
[ -s "$ck" ] || curl -sSL --fail -o "$ck" "https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_small.pt"
export P1M_SAM2_CPU_MODEL="${P1M_SAM2_CPU_MODEL:-small}"

log "remotion (node deps + pinned headless Chrome)"
# NODE_USE_ENV_PROXY: Node's fetch ignores HTTPS_PROXY otherwise (cloud egress proxy -> ENOTFOUND remotion.media)
(cd remotion && npm ci --no-audit --no-fund --loglevel=error && NODE_USE_ENV_PROXY=1 npx --yes remotion browser ensure >/dev/null)

log "verify"
p1m schema >/dev/null
p1m doctor
# (tests run in scripts/cloud_acceptance.sh, not here: keeps the env setup short enough to be cached)
echo
echo "Cloud setup OK. Activate with: source .venv/bin/activate"
