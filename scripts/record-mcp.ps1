<#
  Records a real MCP session (plan_trip -> propose_repair -> apply_repair refused without a token) into
  eval\reports\mcp_session.json, which /story replays. The stack must be running: scripts\dev.ps1 in another window.
#>
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$env:LLM_PROVIDER = 'mock'
& uv run --package surely-eval python eval\mcp_session\record.py
exit $LASTEXITCODE
