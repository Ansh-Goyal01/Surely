<#
  Rebuild the offline facts store (facts\*.json): climate (NASA POWER), public holidays (Nager.Date), Wikivoyage
  advice, official Schengen rules. Needs network ONCE; the demo reads the cached JSON and runs offline.
  Every curated fact is kept only if its evidence quote is found in the downloaded source page.

    scripts\build-facts.ps1
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
uv run python facts\build_facts.py
if ($LASTEXITCODE -ne 0) { throw "facts build failed" }
