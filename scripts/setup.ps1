# Phase1Media engine setup (Windows PowerShell). Run:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Verified 2026-11-24 on Windows 10 Pro, i9-10850K, RTX 3070 Ti 8 GB, Python 3.10, Node 24, FFmpeg 9.1 (gyan full).
#   -NoGpu   skip CUDA PyTorch + SAM 2 (CPU-only machine)
param([switch]$NoGpu)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
# winget-installed tools may not be on this shell's PATH yet
$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
foreach ($t in "ffmpeg","ffprobe","python","node","git") {
  if (-not (Get-Command $t -ErrorAction SilentlyContinue)) {
    Write-Host "MISSING: $t  (winget install Gyan.FFmpeg / Python.Python.3.12 / OpenJS.NodeJS.LTS / Git.Git)"; exit 1 }
}
if (-not (Test-Path .venv)) { python -m venv .venv }
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --upgrade pip
$hasNvidia = [bool](Get-Command nvidia-smi -ErrorAction SilentlyContinue)
if ($hasNvidia -and -not $NoGpu) {
  # CUDA 12.8 PyTorch FIRST (also provides cuBLAS/cuDNN DLLs that faster-whisper/CTranslate2 uses, see p1m/env/gpu.py)
  & $py -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu128
}
& $py -m pip install -e ".[asr,dev]"
if ($hasNvidia -and -not $NoGpu) {
  $env:SAM2_BUILD_CUDA = "0"   # optional CUDA post-processing extension needs the CUDA toolkit + MSVC; not required
  & $py -m pip install "git+https://github.com/facebookresearch/sam2.git"
  New-Item -ItemType Directory -Force models\sam2 | Out-Null
  foreach ($n in "sam2.1_hiera_base_plus.pt","sam2.1_hiera_large.pt") {   # Apache-2.0, Meta
    if (-not (Test-Path "models\sam2\$n")) { curl.exe -sSL --fail -o "models\sam2\$n" "https://dl.fbaipublicfiles.com/segment_anything_2/092824/$n" }
  }
}
# official Remotion agent skills -> remotion/.agents/skills (+ junctions in remotion/.claude/skills for Claude Code).
# `npx remotion skills add` is interactive; the underlying installer with -y is not. Needs git on PATH.
Push-Location remotion; npm install; try { npx --yes skills add remotion-dev/skills -y } catch { Write-Host "Remotion skills install failed (optional)" }; Pop-Location
& .\.venv\Scripts\p1m.exe schema
& .\.venv\Scripts\p1m.exe doctor
Write-Host "Done. Activate with: .\.venv\Scripts\Activate.ps1   then try: p1m demo"
Write-Host "Models (Whisper, SAM 2) are stored in .\models (override with P1M_MODELS_DIR)."
Write-Host "Note: symlinks need Windows Developer Mode; otherwise ingest records original paths (still read-only)."
