<#
  Advances the LLM-only baseline of the breaking test by one day of free Gemini quota (D-026).
    scripts\baseline.ps1                       gemini-flash-latest through Google's OpenAI-compatible endpoint
    scripts\baseline.ps1 -Model <name>         another model (its answers are kept apart: one model per baseline)

  The free tier allows about 20 requests per model per day. Each run re-scores the answers already saved
  (no API calls), asks the model about the next requests until the quota runs out, then writes
  eval\reports\breaking_test.* with Surely's saved results unchanged. Run it once a day until all 50 are done.
  The key is read from .env (LLM_API_KEY); nothing is printed or written with it.
#>
param([string]$Model = 'gemini-flash-latest')

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $root 'eval')

$env:LLM_PROVIDER = 'openai'
$env:LLM_MODEL = $Model
$env:PYTHONUNBUFFERED = '1'
& uv run --package surely-eval python -u -m breaking_test.run --resume --baseline-only
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$report = Get-Content (Join-Path $root 'eval\reports\breaking_test.json') -Raw | ConvertFrom-Json
$done = if ($report.llm_partial) { $report.llm_partial.requests_scored } elseif ($report.systems.llm_single.counts) { $report.requests } else { 0 }
Write-Host ''
Write-Host "Baseline progress: $done of $($report.requests) requests answered by $Model."
if ($done -lt $report.requests) {
    Write-Host 'Run this script again after the quota resets (about 24 h after it ran out).'
}
Write-Host 'Then run the web tests (cd web; npx vitest run): the /story guard fails until its baseline sentence matches the report.'
