# PROGRESS (resume point for a new session)

Mission (2026-11-09, boss): build Phase 7 from `SURELY_ONE_STOP_SPEC.md` in one run, in this order:
P0 (F1-F9 first) -> P1 -> P2 -> hardening (J1-J10, Lighthouse, latency, fresh-clone script) -> citations -> LLM baseline resume (last, alone).
Rules for the run: never stop to ask; blockers go to `docs/BLOCKERS.md`, decisions to `docs/DECISIONS.md`; local commits only, never push; no secrets in commits; one dev server at a time.

## Design (decided 2026-11-09, D-027)
- Frozen schemas (TripSpec, Itinerary, ProofCard, RepairProposal) are NOT changed. New concepts live in new models in `solver/surely_solver/product/` (Brief, DayPlan, CostBreakdown, ...).
- `planner.py` is NOT changed (the saved breaking-test and impact-sim reports depend on its exact behaviour). Diverse options use a new module that reuses its model builder.
- Product layer is Python (stateless `/ws/*` endpoints on the solver service); the Go gateway proxies them, hosts the LLM client (intent only) and keeps bookings/approvals/sagas.
- Facts store: `facts/*.json`, every entry has source_url, source_name, last_checked. Built by `scripts/build-facts.ps1` from free, licence-checked sources; cached in the repo so the demo is offline.

## Status
| Item | State |
|---|---|
| Read all four spec files | done |
| P0 | backend + gateway + web workspace BUILT and demoed in a browser (discover, plan, day by day, map, costs, before-you-go); NOT yet verified: edit diff + visa answer in the UI, mobile layout, journeys J6-J10, Lighthouse |
| P1 | backend + gateway + web built (PDFs: itinerary, visa-support, wallet, quote; .ics; WhatsApp; traveller + quote pages; agent mode; evidence panel + try-to-break; bookings flow with mock payment; Today view). J1-J10 pass. NOT yet browser-checked |
| P2 | done except tiles/MapLibre and more countries: packing checkboxes, multi-currency toggle, more facts, Natural Earth outlines on the map (D-032), lock / swap / move activities (D-031) |
| Hardening | J1-J10 pass; fresh-clone script passes; product latency report; /story Lighthouse about 70 desktop (below 85): cause measured, needs boss's design call (B-002) |
| Citations | verified 2026-11-08 (docs/CITATIONS.md), no changes needed |
| Baseline resume | run last and alone: quota exhausted, still 6 of 50 (B-003) |

## Log (newest first)
- 2026-11-09 ~14:00: day-plan lock / swap / move (D-031, commits cdb2c3d), map outlines (D-032, ca7cdbd), B-002 diagnosed (two full-viewport overlays; hiding both = 94). Baseline NOT run (boss will run it last). Next: boss decides B-002 and B-001; baseline last.
- 2026-11-09 ~07:00: after the limit reset: journeys J6-J10 written and passing (J1-J10 = 11 tests green), P1 built (see Status). Next: browser-check Share/Bookings/Evidence + mobile 390px; Discover polish; P2 (Natural Earth outlines, more facts, multi-currency done in Costs, packing checkboxes done); demo.ps1 use .env LLM; Lighthouse; latency script; scripts/verify-fresh-clone; citations; baseline LAST.
- 2026-11-09 ~03:30: USAGE LIMIT HIT. Committed: facts store, solver product layer (38 tests), Go agent + /api/ws proxy + register, web workspace (web/src/app/workspace). TODO next: (1) run web tests + vite build + go/py suites; (2) browser-check edit diff (J7), visa answer (J8), mobile 390px; (3) write journey tests J6-J10 in eval/tests; (4) demo.ps1 should use .env LLM (Gemini/Groq) unless -Offline; (5) P1: wallet/PDFs, share/.ics, agent mode quote, evidence page + try-to-break, discover polish; (6) P2; (7) Lighthouse, latency script, scripts/verify-fresh-clone; (8) citations check; (9) baseline resume LAST (alone). Known gaps: drag-reorder/swap in day plan not built; map is schematic (no Natural Earth outlines); commit 030cdc3 subject has a BOM (cosmetic).
- 2026-11-09 01:40: servers stopped; design recorded; starting P0 backend.



