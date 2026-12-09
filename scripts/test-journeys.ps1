<#
  Runs the five demo journeys (J1-J5) end to end, offline, with the mock LLM:
  starts the solver, gateway and web, waits until they are healthy, runs eval\tests\test_journeys.py, stops them.
  Exit code 0 means every journey passed.
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$env:LLM_PROVIDER = 'mock'
New-Item -ItemType Directory -Force "$root\.run" | Out-Null

$dev = Start-Process -FilePath powershell -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "$PSScriptRoot\dev.ps1" `
    -WorkingDirectory $root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput "$root\.run\journeys.out.log" -RedirectStandardError "$root\.run\journeys.err.log"
$code = 1
try {
    $healthy = $false
    $deadline = (Get-Date).AddSeconds(150)
    while ((Get-Date) -lt $deadline -and -not $healthy) {
        try { $healthy = (Invoke-RestMethod 'http://127.0.0.1:5173/api/hello' -TimeoutSec 3).solver.status -eq 'ok' } catch { Start-Sleep -Seconds 2 }
    }
    if (-not $healthy) {
        Write-Host 'The stack did not become healthy within 150 s. What answers:' -ForegroundColor Red
        foreach ($probe in @(
                @{ Name = 'mock TBO :8010'; Url = 'http://127.0.0.1:8010/sim/clock' },
                @{ Name = 'solver   :8001'; Url = 'http://127.0.0.1:8001/health' },
                @{ Name = 'gateway  :8080'; Url = 'http://127.0.0.1:8080/api/hello' },
                @{ Name = 'web      :5173'; Url = 'http://127.0.0.1:5173/api/hello' })) {
            try { Invoke-RestMethod $probe.Url -TimeoutSec 3 | Out-Null; Write-Host "  $($probe.Name)  up" }
            catch { Write-Host "  $($probe.Name)  DOWN ($($_.Exception.Message))" }
        }
        foreach ($log in @('journeys.out.log', 'journeys.err.log')) {
            Write-Host "---- .run\$log (last 60 lines)"
            try { Get-Content ".run\$log" -Tail 60 } catch { Write-Host "  (could not read: $($_.Exception.Message))" }
        }
        exit 1
    }
    & uv run --offline pytest eval/tests/test_journeys.py eval/tests/test_journeys_p7.py -v
    $code = $LASTEXITCODE
} finally {
    & taskkill /PID $dev.Id /T /F 2>$null | Out-Null
}
exit $code
