<#
  Runs Surely the way Vercel runs it (Windows PowerShell): the whole backend as one Python app on 8080 (planner,
  Trip Watch, mock TBO platform, booking layer) and the web app on 5173. No Go needed. Ctrl+C stops both.

    scripts\hosted.ps1             start and open http://127.0.0.1:5173/watch
    scripts\hosted.ps1 -NoBrowser  start without opening a browser
#>
param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force "$root\.run" | Out-Null
$env:SURELY_STATE_DIR = "$root\.run\hosted"
if (-not $env:LLM_PROVIDER) { $env:LLM_PROVIDER = 'mock' }

$api = Start-Process uv -ArgumentList 'run --package surely-hosted uvicorn surely_hosted.app:app --host 127.0.0.1 --port 8080' `
    -WorkingDirectory $root -NoNewWindow -PassThru -RedirectStandardError "$root\.run\hosted-api.log"
$web = Start-Process npm.cmd -ArgumentList 'run dev -- --host 127.0.0.1 --port 5173' -WorkingDirectory "$root\web" -NoNewWindow -PassThru

Write-Host 'Waiting for the backend...'
$deadline = (Get-Date).AddSeconds(90)
while ((Get-Date) -lt $deadline) {
    try { $h = Invoke-RestMethod 'http://127.0.0.1:8080/api/ws/watch/health' -TimeoutSec 3; break } catch { Start-Sleep -Seconds 2 }
}
if ($h) { Write-Host "backend ok: watch=$($h.watch) tbo=$($h.tbo)   web http://127.0.0.1:5173/" }
else { Write-Host "backend did not answer in 90 s; see .run\hosted-api.log" -ForegroundColor Yellow }
if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:5173/watch' }

try { Wait-Process -Id $api.Id, $web.Id } finally {
    foreach ($p in @($api, $web)) { if ($p -and -not $p.HasExited) { & taskkill /PID $p.Id /T /F | Out-Null } }
}
