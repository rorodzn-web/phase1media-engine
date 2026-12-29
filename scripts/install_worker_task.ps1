# Editor rework R4: start the studio PC render worker at logon (Windows Task Scheduler, current user, no admin).
# Run once in PowerShell from the engine folder:   powershell -ExecutionPolicy Bypass -File scripts\install_worker_task.ps1
#   Hidden by default (no window; the owner asked 2026-12-12). Add -Visible for the old Command Prompt window.
# Is it running?    Get-ScheduledTask -TaskName "Phase1Media render worker" | Get-ScheduledTaskInfo
#                   Get-Content jobs\worker.log -Tail 15
# Stop / start:     Stop-ScheduledTask / Start-ScheduledTask -TaskName "Phase1Media render worker"
# Remove it again:  Unregister-ScheduledTask -TaskName "Phase1Media render worker" -Confirm:$false
# The worker only makes outbound HTTPS calls to the Editor app; it needs .env.worker (token) and a signed-in
# standalone Claude Code CLI (`claude setup-token`).
param([switch]$Visible)
$ErrorActionPreference = "Stop"
# Windows ends the task but not the worker it started, and that one keeps the log file open. An edit that is rendering is never stopped.
function Stop-OldWorker {
    $all = Get-CimInstance Win32_Process
    $own = @($all | Where-Object { $_.Name -match '^(python|p1m|cmd|conhost)\.exe$' -and
        $_.CommandLine -match 'p1m\.exe"? +worker|p1m\.cli worker|p1m\.release\.pc ' })
    $ids = @($own | ForEach-Object { $_.ProcessId })
    if (@($all | Where-Object { $_.ParentProcessId -in $ids -and $_.ProcessId -notin $ids -and $_.Name -ne 'conhost.exe' }).Count) {
        throw "the render worker is making a video: try again when it is done"
    }
    Stop-ScheduledTask -TaskName "Phase1Media render worker" -ErrorAction SilentlyContinue
    foreach ($i in $ids) { Stop-Process -Id $i -Force -ErrorAction SilentlyContinue }
    if ($ids) { Start-Sleep -Seconds 1 }
}
$engine = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $engine ".venv\Scripts\p1m.exe"
if (-not (Test-Path $exe)) { throw "p1m not found at $exe" }
if (-not (Test-Path (Join-Path $engine ".env.worker"))) { throw ".env.worker (worker token) is missing" }
$log = Join-Path $engine "jobs\worker.log"
New-Item -ItemType Directory -Force (Join-Path $engine "jobs") | Out-Null
# cmd /c so the worker's output goes to a log file on Z: (never C:)
$run = "/c `"`"$exe`" worker >> `"$log`" 2>&1`""
if ($Visible) {
    $action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $run -WorkingDirectory $engine
} else {
    # conhost --headless: a console with no window. Everything the worker starts (Claude Code, ffmpeg, node)
    # shares that console, so no window opens for a job either.
    $action = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless cmd.exe $run" -WorkingDirectory $engine
}
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
Stop-OldWorker
Register-ScheduledTask -TaskName "Phase1Media render worker" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Phase1Media Editor: render edit jobs on this PC (p1m worker)" -Force | Out-Null
Start-ScheduledTask -TaskName "Phase1Media render worker"
$mode = if ($Visible) { "in a Command Prompt window" } else { "hidden (no window)" }
Write-Host "Installed and started $mode. Log: $log"
