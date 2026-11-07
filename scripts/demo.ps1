<#
  One-command demo (Windows PowerShell). Starts the solver (8001), gateway (8080) and web (5173) on this machine,
  forces the offline mock LLM, opens the story page, and stops everything on Ctrl+C.

    scripts\demo.ps1             start and open http://127.0.0.1:5173/story
    scripts\demo.ps1 -NoBrowser  start without opening a browser

  Everything runs inside this project folder. Nothing is installed system-wide.
#>
param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host 'Created .env from .env.example (no secrets in it).' }

# The demo must never depend on a network call: pin the mock provider for this process only.
$env:LLM_PROVIDER = 'mock'

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        $deadline = (Get-Date).AddSeconds(120)
        while ((Get-Date) -lt $deadline) {
            try { Invoke-RestMethod 'http://127.0.0.1:5173/api/hello' -TimeoutSec 2 | Out-Null; Start-Process 'http://127.0.0.1:5173/story'; return } catch { Start-Sleep -Seconds 2 }
        }
    } | Out-Null
}

& "$PSScriptRoot\dev.ps1"
