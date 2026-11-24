#!/usr/bin/env bash
# Phase1Media engine setup (macOS / Linux). Safe to re-run. Installs nothing system-wide except via
# your package manager prompts; Python deps go into ./.venv, Node deps into ./remotion/node_modules.
set -euo pipefail
cd "$(dirname "$0")/.."

need() { command -v "$1" >/dev/null 2>&1 || { echo "MISSING: $1 - $2"; MISSING=1; }; }
MISSING=0
need ffmpeg  "install: macOS 'brew install ffmpeg' | Ubuntu 'sudo apt install ffmpeg' (needs libass, libx264)"
need ffprobe "comes with ffmpeg"
need python3 "install Python 3.10+ (python.org or brew/apt)"
need node    "install Node.js 20+ (nodejs.org) for Remotion Studio"
need git     "install git"
[ "$MISSING" = 0 ] || { echo "Install the missing tools above, then re-run."; exit 1; }

ffmpeg -hide_banner -filters 2>/dev/null | grep -q " ass " || echo "WARNING: your ffmpeg lacks libass - captions cannot be burned in."

python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e ".[asr,dev]"
# Optional vision extras (Phase 2 tracking). Uncomment when you reach Phase 2:
# python -m pip install -e ".[vision]"

if command -v npm >/dev/null; then
  (cd remotion && npm install)
  # Official Remotion agent skills for Claude Code (optional, from remotion.dev/docs/agents/skills)
  (cd remotion && npx --yes remotion skills add) || echo "Remotion skills not installed (optional)."
fi

p1m schema
p1m doctor
echo
echo "Done. Activate with:  source .venv/bin/activate"
echo "Try:                  p1m demo   (renders a synthetic demo; no footage needed)"
echo "Note: the first 'p1m transcribe' downloads the Whisper model (free, MIT) from Hugging Face once."
