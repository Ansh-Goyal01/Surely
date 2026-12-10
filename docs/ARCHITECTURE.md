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
| `surely_models` | shared data types | nothing from the others |
| `surely_solver` | planner, repair, FastAPI app | `surely_models` |
| `surely_checker` | independent H1-H12 checker | `surely_models` only |

See `docs/DECISIONS.md` for why.

## As built (Phases 1 to 6)
**Request path.** `web` -> `gateway` -> `solver`. The gateway's `core.App` is the single application service; the REST handlers (`internal/api`) and the MCP tools (`internal/mcpserver`) are thin adapters over it, so approval tokens, idempotency and the audit log live in exactly one place.

| Layer | Package | Role |
|---|---|---|
| Intake | `gateway/internal/intake`, `internal/llm` | language -> `llm.Fields` (JSON-validated, one retry) -> defaults announced as assumptions -> TripSpec validated by the solver -> follow-up questions from solver-probed relaxations |
| Approval | `internal/approval` | one-use tokens bound to an action and a resource; issued only by `POST /api/approvals` (the human step) |
| Sagas | `internal/saga`, `internal/trips`, `internal/booking` | hold, confirm, cancel and repair-apply as idempotent steps with compensation; a mock supplier stands in for the real one |
| Booking Q&A | `internal/qa` | answers only from the booking record |
| Planning | `solver/surely_solver/planner.py` | CP-SAT model; up to 3 modes (cheapest, utility, flexible); fast-then-escalate time limits |
| Proof | `solver/surely_checker` | independent H1 to H12 checker; imports only `surely_models` |
| Guard and repair | `guard.py`, `disruption.py`, `repair.py`, `policies.py` | affected items, severity, lock-first penalty-aware re-solve, comparison with cancel-and-refund and a naive re-plan |
| Relaxations | `relax.py` | probes what would make a request feasible or cheaper; reports only found or proven-infeasible variants |
| Evaluation | `eval/` | `breaking_test`, `impact_sim`, `mcp_session`, `perf` (stage-timed plan and repair latency, before/after report), journey tests; every UI statistic is read from `eval/reports/*.json` through `GET /api/reports/{name}` |

**Web.** `/app` is the Copilot (chat, options, departure board, booking, disruption console, repair diff, evidence); it reads Surely's numbers from the gateway (`GET /api/reports/{name}`). `/story` is the approved scroll page (D-023): one script (`web/src/story/story.ts`) run once after mount, a WebGL cloud sky (`sky.ts`), Lenis and GSAP ScrollTrigger, all torn down on leaving the route. Its copy is fixed text; `story.test.ts` fails if any Surely figure or MCP console line drifts from `eval/reports`. The literature figures (0.6%, 44.4%) are shown as "published, not ours" and listed in `docs/CITATIONS.md`. Motion respects `prefers-reduced-motion` and `?demo=safe`.
