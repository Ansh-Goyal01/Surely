# Decisions

Format: ID, decision, reason. Deviations from `SUTRA_PROMPT.md` / `SUTRA_UI_ADDENDUM.md` are marked **DEVIATION**.

## D-001 Architecture (from the master prompt)
Go gateway (REST, SSE, MCP, sagas, LLM client) -> Python solver service (OR-Tools CP-SAT, checker, repair) -> `InventoryProvider` (`SyntheticProvider` default, `TBOProvider` stub). React + TypeScript + Vite UI. The organisers recommend Go, so Go owns the gateway and MCP server.

## D-002 Solver language: Python
OR-Tools' Go wrapper needs cgo and native C++ libraries, which is fragile on Windows. The solver is a Python FastAPI service on `ortools` 9.15.x. The Go wrapper is tried only if boss asks, and abandoned if it does not build cleanly in one hour.

## D-003 Python 3.12 via uv
The machine has Python 3.12.10 (default) and 3.14.2 (`py`). The solver is pinned to `>=3.12,<3.13` so OR-Tools wheels are certain to exist. uv manages the venv and a workspace (`solver`, `inventory`).

## D-004 Ports
Gateway 8080, solver 8001, web 5173. The web dev server proxies `/api` to the gateway, so the browser never talks to the solver directly.

## D-005 Python package split (structural checker independence)
`solver/` contains three top-level packages: `sutra_models` (shared data types only), `sutra_solver` (planner, repair, FastAPI app) and `sutra_checker` (H1-H12). The checker may import `sutra_models` but never `sutra_solver`. A Phase 1 test enforces this. Reason: honesty rule 4, "0 invalid plans" is meaningless if the checker shares constraint code with the solver.

## D-006 Gateway uses the standard library only in Phase 0
No Go dependencies until Phase 4. The MCP Go SDK (`modelcontextprotocol/go-sdk`, v1.8.0 at time of writing) reports licence `NOASSERTION` on GitHub. Its LICENSE file must be read and recorded here before it is adopted. Its API is read from the repo docs at that point, never guessed.

## D-007 Agent skills are not committed
`.agents/` and `.claude/skills/` are symlinks (they break on Windows clones without Developer Mode). `skills-lock.json` is committed as the manifest. Restore with `npx skills experimental_install`. The GSAP skills (greensock/gsap-skills, MIT) were installed with boss's agreement.

## D-008 DEVIATION: hardcoded evidence numbers
The addendum hardcodes `97.9` (preloader) and `0.6% -> 44.4% -> 97.9%` (`/story` evidence strip). That conflicts with honesty rule 1. Resolution:
- numbers that are ours (preloader counter, validity rate, GTV retained) are read from `eval/reports/*.json`, with a labelled placeholder until Phase 2 produces them;
- literature figures (0.6% GPT-4 on TravelPlanner, 44.4% best multi-agent at ICLR 2026, 97-98% LLM+solver) live in `docs/CITATIONS.md`, are shown as "published, not ours", and are never shown as SUTRA's own measurement.
The preloader caption is reworded to describe our measured result.

## D-009 DEVIATION: currency
The addendum's disruption scene shows `+EUR 109` while the rest of the UI is in rupees. One display currency per scenario, taken from the report that produced it.

## D-010 DEVIATION: schema freeze order
The prompt freezes TripSpec, Itinerary, ProofCard and RepairProposal after Phase 1, but RepairProposal is built in Phase 3. RepairProposal is drafted in Phase 1 and frozen after Phase 3. The other three freeze after Phase 1.

## D-011 DEVIATION: extra UI dependencies (Phase 5)
The addendum's stack table omits two libraries its builds need: `html2canvas` (MIT, R1 DOM-to-canvas snapshot) and `d3-contour` (ISC, BG static fallback). Both are commercial-use friendly; add them to LICENSES.md when installed.

## D-012 DEVIATION: fidelity recordings stay local
`docs/media/fidelity/` embeds the Animmaster preview videos side by side with ours. Redistributing them in a public repo is not licensed, so that folder is gitignored.

## D-013 Fonts
Archivo's width axis (62-125) ships only in the `wdth` variant of `@fontsource-variable/archivo`; the default import is weight-only. Phase 0 installs the package and verifies the exact CSS path. OCR-B (`jaycee723/ocr-b`, OFL-1.1) is added in Phase 5 with a credit in LICENSES.md.

## D-014 Baseline LLM for the breaking test (open)
Phase 2 needs a real model API key for the LLM-only baseline. That is a paid service, so boss chooses the provider and model before Phase 2 starts. The `mock` provider is for the demo only and is never used as the baseline.
