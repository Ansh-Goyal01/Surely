# MCP server

Surely is also a headless trip engine: any MCP client can call it. The server is built on the official Go SDK (`github.com/modelcontextprotocol/go-sdk` v1.8.0) and speaks two transports from the same gateway process. Everything it returns is **simulated** (synthetic inventory).

| Transport | How |
|---|---|
| stdio | `gateway\bin\gateway.exe -mcp-stdio` (for Claude Desktop and Claude Code) |
| streamable HTTP | `http://127.0.0.1:8080/mcp` while the stack runs |

The solver must be running (`scripts\dev.ps1`, or `uv run --package surely-solver uvicorn surely_solver.app:app --port 8001`) because the gateway calls it. `scripts\dev.ps1` builds `gateway\bin\gateway.exe`.

## Tools
Read tools are free to call and change nothing:

| Tool | Does |
|---|---|
| `plan_trip` | plan from `request` (plain words) or `spec`; up to 3 options with proof cards, stored as quoted bookings |
| `get_trip`, `get_booking` | a booking: itinerary, items, statuses, each item's cancellation policy |
| `get_vouchers` | vouchers of a confirmed booking |
| `check_itinerary` | re-run the independent checker, return the proof card |
| `explain_options` | how the options differ in price, route, flexibility, experience |
| `simulate_disruption` | which items an event breaks and how urgent (guard) |
| `propose_repair` | the penalty-aware repair: kept / changed / cancelled, penalties, price delta, proof card, comparison with cancel-and-refund and a naive re-plan |

Action tools change state and **require an approval token** that a human advisor issued for exactly that action and resource:

| Tool | Resource the token must name |
|---|---|
| `hold_trip` | the booking id |
| `book_trip` | the booking id |
| `apply_repair` | the proposal id |
| `cancel_item` | `booking:item` |

There is deliberately no MCP tool that issues a token: the advisor presses Approve in the Copilot (`POST /api/approvals`). An assistant can propose but never authorise. A missing or wrong token returns `approval_required`. Retries with the same `idempotency_key` never double-book, and a failed step rolls back.

## Claude Code
```powershell
claude mcp add surely --env SOLVER_URL=http://127.0.0.1:8001 --env LLM_PROVIDER=mock -- D:\voyagehack-sutra\gateway\bin\gateway.exe -mcp-stdio
```
(Adjust the path if you cloned elsewhere. Check the flag order against `claude mcp add --help` for your version.)

## Claude Desktop
Add to `%APPDATA%\Claude\claude_desktop_config.json`, then restart Claude Desktop:
```json
{
  "mcpServers": {
    "surely": {
      "command": "D:\\voyagehack-sutra\\gateway\\bin\\gateway.exe",
      "args": ["-mcp-stdio"],
      "env": { "SOLVER_URL": "http://127.0.0.1:8001", "LLM_PROVIDER": "mock" }
    }
  }
}
```

## Verified, and what is not
`eval/mcp_session/record.py` (run it with `scripts\record-mcp.ps1`) drives the stdio server with a minimal MCP client and saves the real session to `eval/reports/mcp_session.json`. In the saved session `plan_trip` returned two options that each passed 14 of 14 checks, `propose_repair` returned a repair for "Paris closed", and `apply_repair` without a token was refused with `approval_required: approval token required`. `/story` replays that file.

**Not yet exercised from Claude Desktop or Claude Code themselves.** The configuration above follows their documented formats but has not been run end to end by us; try it and report back.
