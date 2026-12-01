# Editor rework R4: start the studio PC render worker at logon (Windows Task Scheduler, current user, no admin).
# Run once in PowerShell from the engine folder:   powershell -ExecutionPolicy Bypass -File scripts\install_worker_task.ps1
# Remove it again:                                  Unregister-ScheduledTask -TaskName "Phase1Media render worker" -Confirm:$false
# The worker only makes outbound HTTPS calls to the Editor app; it needs .env.worker (token) and a signed-in
# standalone Claude Code CLI (`claude setup-token`).
$ErrorActionPreference = "Stop"
$engine = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $engine ".venv\Scripts\p1m.exe"
if (-not (Test-Path $exe)) { throw "p1m not found at $exe" }
if (-not (Test-Path (Join-Path $engine ".env.worker"))) { throw ".env.worker (worker token) is missing" }
$log = Join-Path $engine "jobs\worker.log"
New-Item -ItemType Directory -Force (Join-Path $engine "jobs") | Out-Null
# cmd /c so the worker's output goes to a log file on Z: (never C:)
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"`"$exe`" worker >> `"$log`" 2>&1`"" -WorkingDirectory $engine
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName "Phase1Media render worker" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Phase1Media Editor: render edit jobs on this PC (p1m worker)" -Force | Out-Null
Start-ScheduledTask -TaskName "Phase1Media render worker"
Write-Host "Installed and started. Log: $log"
