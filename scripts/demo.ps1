<#
  One-command demo (Windows PowerShell). Starts the solver (8001), gateway (8080) and web (5173) on this machine,
  uses a real language model when .env has a key (falling back to the offline parser by itself), opens the landing page
  page, and stops everything on Ctrl+C.

    scripts\demo.ps1             start and open http://127.0.0.1:5173/ (the landing page)
    scripts\demo.ps1 -NoBrowser  start without opening a browser
    scripts\demo.ps1 -Offline    never touch the network: the offline parser reads the requests

  Everything runs inside this project folder. Nothing is installed system-wide.
#>
param([switch]$NoBrowser, [switch]$Offline)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host 'Created .env from .env.example (no secrets in it).' }

# The assistant uses a real language model when .env has a key (Gemini Flash, then Groq as a backup), and falls back to
# the offline parser by itself per message if the network, a key or a quota fails. -Offline pins the parser: no network.
# Keys are read from .env by the gateway and are never printed.
$keys = @{}
Get-Content .env | ForEach-Object { if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)$') { $keys[$Matches[1]] = $Matches[2].Trim() } }
$hasKey = [bool]($keys['LLM_API_KEY'] -or $keys['GROQ_API_KEY'])
if ($Offline -or -not $hasKey) {
    $env:LLM_PROVIDER = 'mock'
    Write-Host $(if ($Offline) { 'AI: offline parser (-Offline)' } else { 'AI: offline parser (no key in .env)' })
} else {
    if (-not $env:LLM_PROVIDER -or $env:LLM_PROVIDER -eq 'mock') { $env:LLM_PROVIDER = 'openai' }
    if (-not $keys['LLM_MODEL'] -and -not $env:LLM_MODEL) { $env:LLM_MODEL = 'gemini-flash-latest' }
    if (-not $keys['LLM_BASE_URL'] -and -not $env:LLM_BASE_URL) { $env:LLM_BASE_URL = 'https://generativelanguage.googleapis.com/v1beta/openai/' }
    Write-Host 'AI: live language model with automatic offline fallback'
}

if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        $deadline = (Get-Date).AddSeconds(120)
        while ((Get-Date) -lt $deadline) {
            try { Invoke-RestMethod 'http://127.0.0.1:5173/api/hello' -TimeoutSec 2 | Out-Null; Start-Process 'http://127.0.0.1:5173/'; return } catch { Start-Sleep -Seconds 2 }
        }
    } | Out-Null
}

& "$PSScriptRoot\dev.ps1"
