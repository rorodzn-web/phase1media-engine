# OLD WAY, kept until the first release is active in HQ: replaces the one shared app. New versions: docs/RELEASES.md
# (cloud/modal/release.py stage), which never touches what clients use.
# Put the current engine version on Modal. Run it once after setup (README.md), then again after every engine change.
# Edits already running finish on the old version. Building and checking use a few cents of Modal time.
#   powershell -ExecutionPolicy Bypass -File cloud\modal\deploy.ps1
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..\..").Path
Set-Location $root
# temp files stay on this drive
$env:TEMP = $env:TMP = "$root\.tmp"; New-Item -ItemType Directory -Force $env:TEMP | Out-Null
$env:PIP_CACHE_DIR = "$root\.tmp\pip-cache"; $env:PYTHONUTF8 = "1"
$modal = "$PSScriptRoot\.venv\Scripts\modal.exe"

function Assert-Ok($what) { if ($LASTEXITCODE -ne 0) { throw "$what failed (exit $LASTEXITCODE). Nothing was changed for clients." } }

if (-not (Test-Path $modal)) {
  python -m venv "$PSScriptRoot\.venv"; Assert-Ok "Creating the Modal tool folder"
  & "$PSScriptRoot\.venv\Scripts\python.exe" -m pip install -q "modal>=1.6.4,<1.7" fastapi; Assert-Ok "Installing the Modal tool"
}

# Modal builds from GitHub: what isn't pushed would silently be missing there.
$engineFiles = "p1m", "remotion", "scripts", "library", "effects", "catalog", "presets", "styles", "schema", ".claude/skills", "pyproject.toml", "cloud/modal"
$changed = git status --porcelain -- $engineFiles
if ($changed) { throw "Commit and push these engine files first:`n$($changed -join "`n")" }
git fetch -q origin; Assert-Ok "Reaching GitHub"
git merge-base --is-ancestor HEAD origin/main
if ($LASTEXITCODE -ne 0) { throw "This engine version isn't on GitHub yet. Push it first." }

& $modal deploy cloud/modal/app.py; Assert-Ok "Deploying to Modal"
if (Test-Path "library\sfx\owner") {
  & $modal volume put --force p1m-assets library/sfx/owner /sfx/owner; Assert-Ok "Copying your own sounds"
}
Write-Host "`nDeployed. Check it with:  cloud\modal\.venv\Scripts\modal.exe run cloud/modal/app.py::check"
