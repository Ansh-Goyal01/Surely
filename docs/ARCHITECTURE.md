# Architecture

> Status: Phase 0 skeleton. Expanded each phase.

```
Advisor Copilot UI (React + TypeScript)      Claude / ChatGPT / any MCP client
              |  REST + SSE                            |  MCP (stdio + streamable HTTP)
              +----------------> Go gateway <----------+
                     (orchestration, sagas, idempotency, MCP server, LLM client)
                              | HTTP/JSON
              Python solver service (OR-Tools CP-SAT, checker, repair)
                              |
                InventoryProvider interface
                +-- SyntheticProvider (default, seeded, realistic)
                +-- TBOProvider (stub only until real API docs and credentials exist)
```

## Phase 0 wiring (what runs today)
- `web` (5173) calls `GET /api/hello` through the Vite proxy.
- `gateway` (8080) answers `/healthz` and `/api/hello`; `/api/hello` calls the solver's `/health`.
- `solver` (8001) answers `/health` with the OR-Tools version and a tiny CP-SAT smoke solve.

## Python packages (under `solver/`)
| Package | Role | May import |
|---|---|---|
| `sutra_models` | shared data types | nothing from the others |
| `sutra_solver` | planner, repair, FastAPI app | `sutra_models` |
| `sutra_checker` | independent H1-H12 checker | `sutra_models` only |

See `docs/DECISIONS.md` for why.
