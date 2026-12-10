<#
  Proves a judge can clone this repo and run the whole demo with one command.

    scripts\verify-fresh-clone.ps1            clone the COMMITTED state to a temp folder, install, build, run every test
                                              suite and the ten journeys, run the dev smoke test, then delete the clone
    scripts\verify-fresh-clone.ps1 -KeepDir   keep the clone for inspection

  Only committed files are cloned, so a file that exists on this machine but was never committed (or a secret in .env)
  cannot hide a problem. The clone gets .env.example as its .env: no keys, offline parser. Needs network once for
  dependency downloads (uv, npm, Go modules). Exit code 0 means everything passed.
#>
param([switch]$KeepDir)
$ErrorActionPreference = 'Stop'
$source = Split-Path -Parent $PSScriptRoot
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$clone = Join-Path $env:TEMP "surely-fresh-$stamp"
$results = [ordered]@{}
$started = Get-Date
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')
$env:LLM_PROVIDER = 'mock'   # tests and the smoke run must not depend on a key or the network

function Step([string]$name, [scriptblock]$body) {
    $t = Get-Date
    Write-Host "`n== $name" -ForegroundColor Cyan
    $global:LASTEXITCODE = 0
    # tools such as vite and uv print warnings on stderr; success is judged by exit code, not by stderr noise
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $body } catch { Write-Host $_ -ForegroundColor Red; $global:LASTEXITCODE = 1 } finally { $ErrorActionPreference = $previous }
    $ok = ($global:LASTEXITCODE -eq 0)
    $results[$name] = @{ ok = $ok; seconds = [int]((Get-Date) - $t).TotalSeconds }
    Write-Host ("{0}: {1} ({2}s)" -f $name, $(if ($ok) { 'PASS' } else { 'FAIL' }), $results[$name].seconds) -ForegroundColor $(if ($ok) { 'Green' } else { 'Red' })
}

try {
    Step 'clone committed state' { git clone --quiet $source $clone; if (-not (Test-Path "$clone\README.md")) { throw 'clone failed' } }
    Set-Location $clone
    Copy-Item .env.example .env
    Step 'python dependencies (uv sync)' { & uv sync --all-packages --quiet }
    Step 'web dependencies (npm ci)' { Push-Location web; & npm ci --no-audit --no-fund --silent; $c = $LASTEXITCODE; Pop-Location; $global:LASTEXITCODE = $c }
    Step 'gateway builds (go build)' { Push-Location gateway; & go build -o bin\gateway.exe .\cmd\gateway; $c = $LASTEXITCODE; Pop-Location; $global:LASTEXITCODE = $c }
    Step 'python tests (solver, inventory, eval)' { & uv run pytest solver/tests inventory/tests eval/tests --deselect eval/tests/test_journeys.py --deselect eval/tests/test_journeys_p7.py -q }
    Step 'go tests' { Push-Location gateway; & go test ./...; $c = $LASTEXITCODE; Pop-Location; $global:LASTEXITCODE = $c }
    Step 'web type-check, tests and build' { Push-Location web; & npx tsc --noEmit; if ($LASTEXITCODE -eq 0) { & npx vitest run }; if ($LASTEXITCODE -eq 0) { & npx vite build }; $c = $LASTEXITCODE; Pop-Location; $global:LASTEXITCODE = $c }
    Step 'journeys J1-J10 (starts and stops the stack)' { & "$clone\scripts\test-journeys.ps1" }
    Step 'dev smoke: web -> gateway -> solver' { & "$clone\scripts\dev.ps1" -Smoke }
} finally {
    Set-Location $source
    if (-not $KeepDir -and (Test-Path $clone)) { Remove-Item $clone -Recurse -Force -ErrorAction SilentlyContinue }
}

Write-Host "`n==== FRESH CLONE REPORT ====" -ForegroundColor Cyan
foreach ($k in $results.Keys) { Write-Host ("{0,-52} {1} {2,4}s" -f $k, $(if ($results[$k].ok) { 'PASS' } else { 'FAIL' }), $results[$k].seconds) }
$failed = @($results.Keys | Where-Object { -not $results[$_].ok })
$total = [int]((Get-Date) - $started).TotalMinutes
if ($failed.Count -eq 0) { Write-Host "ALL PASSED in $total min. Clone: $(if ($KeepDir) { $clone } else { 'removed' })" -ForegroundColor Green; exit 0 }
Write-Host "FAILED: $($failed -join '; ')" -ForegroundColor Red; exit 1
