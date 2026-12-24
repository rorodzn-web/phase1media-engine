#!/usr/bin/env bash
# Phase1Media engine - non-interactive setup for the Claude Code cloud routine (Linux container, CPU only).
# Integration plan P0 (docs/INTEGRATION_PLAN.md). Idempotent: safe to re-run in the same container.
#
# What it installs (all free / open licences):
#   apt:    ffmpeg (with libass + libx264), fonts/libs Chrome needs, git, mesa-vulkan-drivers (HDR colour)
#   python: ./.venv with CPU-only torch, p1m[asr,dev], SAM 2 (Meta, Apache-2.0)
#   models: SAM 2.1 'small' checkpoint (~185 MB, Apache-2.0) -> models/sam2/
#           Whisper weights download on first `p1m transcribe` (Hugging Face, MIT)
#   node:   remotion deps (npm ci) + Remotion's pinned headless Chrome
# P1M_GPU=1 (the Modal image, cloud/modal/app.py): CUDA torch, the SAM 2 sizes a GPU uses, and every model downloaded
#   now instead of during the first edit.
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
  $SUDO apt-get install -y -qq --no-install-recommends ffmpeg git ca-certificates curl xz-utils \
    python3-venv python3-pip fontconfig \
    libnss3 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 \
    libxfixes3 libxrandr2 libgbm1 libasound2t64 libpango-1.0-0 libcairo2 >/dev/null 2>&1 \
  || $SUDO apt-get install -y -qq --no-install-recommends ffmpeg git ca-certificates curl xz-utils python3-venv \
    python3-pip fontconfig libnss3 libgbm1 libasound2 >/dev/null
  # software Vulkan (lavapipe): libplacebo HDR->SDR on CPU, so iPhone HLG colour matches the PC's GPU renders
  # (without it renders fall back to zscale: grey, flat skin - rejected by the owner 2026-12-12)
  $SUDO apt-get install -y -qq mesa-vulkan-drivers >/dev/null 2>&1 || echo "warning: mesa-vulkan-drivers not installed"
fi
# The studio PC's ffmpeg version. Ubuntu's 6.1 makes iPhone HDR footage about 7% brighter and reads sound and frames
# slightly differently; with 9.1 they are the same as on the PC (measured 2026-12-24). A month-end build: those stay online.
FF_URL="https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/ffmpeg-n9.1-7-gb19b76de55-linux64-gpl-9.1.tar.xz"
FF_SHA="1baa4ab43583a6c9882e7c7e61ed3bf16f8f09254c9a4265d616c30fe1fdf173"
if [ "$(uname -sm)" = "Linux x86_64" ] && ! ffmpeg -version 2>/dev/null | head -1 | grep -q "version n9\.1-7-"; then
  log "ffmpeg 9.1"
  FF_TMP=$(mktemp -d)
  if curl -fsSL --retry 3 -o "$FF_TMP/f.tar.xz" "$FF_URL" && echo "$FF_SHA  $FF_TMP/f.tar.xz" | sha256sum -c - >/dev/null; then
    $SUDO mkdir -p /opt/ffmpeg
    $SUDO tar -xJf "$FF_TMP/f.tar.xz" -C /opt/ffmpeg --strip-components=1
    $SUDO ln -sf /opt/ffmpeg/bin/ffmpeg /opt/ffmpeg/bin/ffprobe /usr/local/bin/
    hash -r
  elif [ "${P1M_GPU:-0}" = 1 ]; then
    echo "ERROR: couldn't download ffmpeg 9.1"; exit 1
  else
    echo "warning: ffmpeg 9.1 not installed, using the system's (iPhone HDR footage comes out brighter)"
  fi
  rm -rf "$FF_TMP"
fi
# capture first: under pipefail, `ffmpeg | grep -q` fails (grep exits early -> ffmpeg SIGPIPE 141) even when found
FILTERS=$(ffmpeg -hide_banner -filters 2>/dev/null || true)
grep -q " ass " <<<"$FILTERS" || { echo "ERROR: ffmpeg lacks libass"; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3, 10), sys.version' || { echo "ERROR: need Python 3.10+"; exit 1; }
# process.exit needs a number (Node >= 20 throws on a boolean)
node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 18 ? 1 : 0)' \
  || { echo "ERROR: need Node 18+ (found $(node --version 2>&1))"; exit 1; }

P1M_GPU="${P1M_GPU:-0}"
log "python venv ($([ "$P1M_GPU" = 1 ] && echo CUDA || echo CPU) torch)"
[ -d .venv ] || python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q --upgrade pip
if [ "$P1M_GPU" = 1 ]; then      # same versions as the studio PC
  python -m pip install -q torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cu128
else
  python -m pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cpu
fi
# every library in the studio PC's version (scripts/constraints.txt), so the cloud works like the PC
PINS=scripts/constraints.txt
python -m pip install -q -c "$PINS" -e ".[asr,dev,ref]"
# reference analysis OCR (Apache-2.0; models bundled). --no-deps: it would pull the GUI opencv-python
python -c 'import rapidocr_onnxruntime' 2>/dev/null || python -m pip install -q --no-deps -c "$PINS" rapidocr_onnxruntime
# no build isolation: sam2's build requires torch, and an isolated build would pull the multi-GB CUDA torch;
# SAM2_BUILD_CUDA=0 skips the optional CUDA extension (CPU host)
python -m pip install -q setuptools wheel
python -c 'import sam2' 2>/dev/null || SAM2_BUILD_CUDA=0 python -m pip install -q --no-build-isolation \
  -c "$PINS" "git+https://github.com/facebookresearch/sam2.git@2b90b9f5ceec907a1c18123530e92e794ad901a4"
python scripts/pin_versions.py --check || [ "$P1M_GPU" != 1 ]

if [ "$P1M_GPU" = 1 ]; then SAM_SIZES="large base_plus"; else SAM_SIZES="small"; fi      # small = CPU default
log "SAM 2.1 checkpoints: $SAM_SIZES"
mkdir -p models/sam2
for size in $SAM_SIZES; do
  ck="models/sam2/sam2.1_hiera_$size.pt"
  [ -s "$ck" ] || curl -sSL --fail -o "$ck" "https://dl.fbaipublicfiles.com/segment_anything_2/092824/sam2.1_hiera_$size.pt"
done
if [ "$P1M_GPU" = 1 ]; then
  log "Whisper large-v3 + face tracker weights"
  python -c 'from faster_whisper import download_model; download_model("large-v3", cache_dir="models/whisper")'
  TORCH_HOME="$PWD/models/torch" python -c 'from torchvision.models.detection import KeypointRCNN_ResNet50_FPN_Weights as W; W.DEFAULT.get_state_dict(progress=False)'
fi
export P1M_SAM2_CPU_MODEL="${P1M_SAM2_CPU_MODEL:-small}"

log "remotion (node deps + pinned headless Chrome)"
(cd remotion && npm ci --no-audit --no-fund --loglevel=error && npx --yes remotion browser ensure >/dev/null)

log "verify"
p1m schema >/dev/null
p1m doctor
# (tests run in scripts/cloud_acceptance.sh, not here: keeps the env setup short enough to be cached)
echo
echo "Cloud setup OK. Activate with: source .venv/bin/activate"
