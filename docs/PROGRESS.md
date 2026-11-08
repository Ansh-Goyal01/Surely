# PROGRESS (resume point for a new session)

Mission (2026-11-09, boss): build Phase 7 from `SUTRA_ONE_STOP_SPEC.md` in one run, in this order:
P0 (F1-F9 first) -> P1 -> P2 -> hardening (J1-J10, Lighthouse, latency, fresh-clone script) -> citations -> LLM baseline resume (last, alone).
Rules for the run: never stop to ask; blockers go to `docs/BLOCKERS.md`, decisions to `docs/DECISIONS.md`; local commits only, never push; no secrets in commits; one dev server at a time.

## Design (decided 2026-11-09, D-027)
- Frozen schemas (TripSpec, Itinerary, ProofCard, RepairProposal) are NOT changed. New concepts live in new models in `solver/sutra_solver/product/` (Brief, DayPlan, CostBreakdown, ...).
- `planner.py` is NOT changed (the saved breaking-test and impact-sim reports depend on its exact behaviour). Diverse options use a new module that reuses its model builder.
- Product layer is Python (stateless `/ws/*` endpoints on the solver service); the Go gateway proxies them, hosts the LLM client (intent only) and keeps bookings/approvals/sagas.
- Facts store: `facts/*.json`, every entry has source_url, source_name, last_checked. Built by `scripts/build-facts.ps1` from free, licence-checked sources; cached in the repo so the demo is offline.

## Status
| Item | State |
|---|---|
| Read all four spec files | done |
| P0 | in progress |
| P1 | not started |
| P2 | not started |
| Hardening | not started |
| Citations | not started |
| Baseline resume | not started (must be last) |

## Log (newest first)
- 2026-11-09 01:40: servers stopped; design recorded; starting P0 backend.
