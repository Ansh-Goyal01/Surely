<#
  Starts the mock TBO platform (8010), solver (8001), gateway (8080) and web (5173).
    scripts\dev.ps1          start everything; Ctrl+C stops it
    scripts\dev.ps1 -Smoke   start, probe web -> gateway -> solver, print the result, stop (exit 0/1)
#>
param([switch]$Smoke)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

# Freshly installed tools (Go, uv) may not be on this session's PATH yet. Keep this process's PATH first: CI puts
# uv, Go and Node 24 there (setup-uv, setup-go, setup-node), and replacing it would pick older copies or none.
$env:Path = $env:Path + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host 'Created .env from .env.example (no secrets in it).'
}
Get-Content .env | ForEach-Object {
    # A value already set in this process (e.g. scripts\demo.ps1 pinning LLM_PROVIDER=mock) wins over .env.
    if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$' -and -not [Environment]::GetEnvironmentVariable($Matches[1], 'Process')) {
        [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim(), 'Process')
    }
}

$gatewayPort = if ($env:GATEWAY_PORT) { $env:GATEWAY_PORT } else { '8080' }
$solverPort = if ($env:SOLVER_PORT) { $env:SOLVER_PORT } else { '8001' }
$webPort = '5173'
$readyTimeoutSeconds = 90

Write-Host 'Installing dependencies if needed...'
& uv sync --all-packages --quiet
if (-not (Test-Path web\node_modules)) { Push-Location web; & npm install --no-audit --no-fund; Pop-Location }
Push-Location gateway
& go build -o bin\gateway.exe .\cmd\gateway
Pop-Location

New-Item -ItemType Directory -Force .run | Out-Null
$env:TBOSIM_DB = if ($env:TBOSIM_DB) { $env:TBOSIM_DB } else { "$root\.run\tbosim.db" }
$env:WATCH_DB = if ($env:WATCH_DB) { $env:WATCH_DB } else { "$root\.run\watch.db" }
$services = @(
    @{ Name = 'tbosim';  File = 'uv';              Args = 'run --package surely-tbosim uvicorn surely_tbosim.app:app --host 127.0.0.1 --port 8010'; Dir = $root },
    @{ Name = 'solver';  File = 'uv';              Args = "run --package surely-solver uvicorn surely_solver.app:app --host 127.0.0.1 --port $solverPort"; Dir = $root },
    @{ Name = 'gateway'; File = "$root\gateway\bin\gateway.exe"; Args = '';              Dir = "$root\gateway" },
    @{ Name = 'web';     File = 'npm.cmd';         Args = 'run dev';                      Dir = "$root\web" }
)

$started = @()
function Stop-All {
    foreach ($p in $started) { & taskkill /PID $p.Id /T /F 2>$null | Out-Null }
}

try {
    foreach ($s in $services) {
        $params = @{ FilePath = $s.File; WorkingDirectory = $s.Dir; PassThru = $true; NoNewWindow = $true }
        if ($s.Args) { $params.ArgumentList = $s.Args }
        if ($Smoke) {
            $params.RedirectStandardOutput = ".run\$($s.Name).out.log"
            $params.RedirectStandardError = ".run\$($s.Name).err.log"
        }
        $started += Start-Process @params
        Write-Host "started $($s.Name)"
    }

    $deadline = (Get-Date).AddSeconds($readyTimeoutSeconds)
    $viaWeb = $null
    while ((Get-Date) -lt $deadline -and -not $viaWeb) {
        try { $viaWeb = Invoke-RestMethod "http://127.0.0.1:$webPort/api/hello" -TimeoutSec 3 } catch { Start-Sleep -Milliseconds 700 }
    }

    if ($Smoke) {
        if ($viaWeb -and $viaWeb.solver.status -eq 'ok') {
            Write-Host 'GATE PASS: web -> gateway -> solver' -ForegroundColor Green
            $viaWeb | ConvertTo-Json -Depth 5
            exit 0
        }
        Write-Host "GATE FAIL: no healthy chain within ${readyTimeoutSeconds}s. See .run\*.log" -ForegroundColor Red
        exit 1
    }

    Write-Host "web http://127.0.0.1:$webPort   gateway http://127.0.0.1:$gatewayPort   solver http://127.0.0.1:$solverPort   mock TBO http://127.0.0.1:8010   Trip Watch http://127.0.0.1:$webPort/watch"
    Write-Host 'Ctrl+C to stop.'
    Wait-Process -Id ($started | ForEach-Object { $_.Id })
} finally {
    Stop-All
}
