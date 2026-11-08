# BLOCKERS and things boss must do by hand

Each entry: what, why, exact steps. Items are appended during the run; the final report repeats them in priority order.

## B-001: Claude Desktop / Claude Code MCP configuration (outside the project)
- What: SUTRA's MCP server has only been exercised with our own recorded client (`eval/mcp_session`), not from Claude Desktop or Claude Code.
- Why: editing the Claude Desktop config is outside this project folder, which this run must not touch.
- Steps: see `docs/MCP.md` (copy-paste `claude mcp add ...` and the `claude_desktop_config.json` block), then ask Claude to call `plan_trip`.
