# The studio PC's own copy of the engine for render jobs, apart from the folder where the engine is developed
# (docs/RELEASES.md). Safe to run again. Nothing in the development folder is changed: it is only read.
#   powershell -ExecutionPolicy Bypass -File scripts\setup_runtime.ps1 -Data Z:\Phase1Media-Editor\phase1media [-Sha <commit>]
#   -Install   also make the render worker start from here (replaces the "Phase1Media render worker" task's command).
#              Go back with scripts\install_worker_task.ps1 in the development folder.
param([Parameter(Mandatory)][string]$Data, [string]$RuntimeHome = "", [string]$Sha = "",
      [string]$Repo = "https://github.com/rorodzn-web/phase1media-engine.git", [switch]$Install)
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
if (-not $RuntimeHome) { $RuntimeHome = Join-Path (Split-Path -Parent $Data) "engine-runtime" }
$py = Join-Path $Data ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { throw "no Python in $Data\.venv" }
$base = Join-Path ((Get-Content (Join-Path $Data ".venv\pyvenv.cfg") | Where-Object { $_ -match "^home" }) -replace "^home\s*=\s*", "") "python.exe"
New-Item -ItemType Directory -Force $RuntimeHome, "$RuntimeHome\.tmp", "$RuntimeHome\launcher\p1m\release" | Out-Null
$conf = @{ data = $Data; repo = $Repo } | ConvertTo-Json
[IO.File]::WriteAllText("$RuntimeHome\runtime.json", $conf)            # UTF-8 without the mark at the front
# the launcher outlives every release, so it is a copy of its own
[IO.File]::WriteAllText("$RuntimeHome\launcher\p1m\__init__.py", "")
Copy-Item "$engine\p1m\release\*.py" "$RuntimeHome\launcher\p1m\release\" -Force
$env:PYTHONPATH = $engine; $env:PYTHONUTF8 = "1"
Push-Location $engine                                                 # Python takes the engine code from the folder it starts in
try {
    if ($Sha) {
        & $py -m p1m.release sync $Sha --home $RuntimeHome
        if ($LASTEXITCODE -ne 0) { throw "the release was not installed" }
    }
} finally { Pop-Location; Remove-Item Env:PYTHONPATH }
if ($Install) {
    if (-not (Test-Path "$RuntimeHome\current.json")) { throw "install a release first (-Sha <commit>)" }
    $log = Join-Path $Data "jobs\worker.log"
    $run = "/c `"set PYTHONPATH=$RuntimeHome\launcher&& set PYTHONUTF8=1&& `"$base`" -m p1m.release.pc `"$RuntimeHome`" >> `"$log`" 2>&1`""
    $action = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless cmd.exe $run" -WorkingDirectory $RuntimeHome
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
    Stop-OldWorker
    Register-ScheduledTask -TaskName "Phase1Media render worker" -Action $action -Trigger $trigger -Settings $settings `
        -Description "Phase1Media: render edit jobs on this PC with the released engine" -Force | Out-Null
    Start-ScheduledTask -TaskName "Phase1Media render worker"
    Write-Host "The render worker now runs the released engine from $RuntimeHome. Log: $log"
}
