# Surely: rules for Claude Code sessions

Neuro-symbolic trip engine for TBO VoyageHack 4.0. The user is Ansh; address him as "boss".
Full specs: `SURELY_PROMPT.md` (master) and `SURELY_UI_ADDENDUM.md` (authoritative for Phase 5 UI and `/story`).
Decisions and deviations: `docs/DECISIONS.md`.

## Architecture
Go gateway (REST, SSE, MCP, sagas, LLM client) -> Python solver service (OR-Tools CP-SAT, checker, repair) -> `InventoryProvider` (`SyntheticProvider` default, `TBOProvider` stub). React + TypeScript + Vite UI in `web/`.

## Non-negotiable rules
1. Every number in UI, README, deck or video comes from a seeded script in `eval/` with a saved report. Literature figures live in `docs/CITATIONS.md` and are labelled "published, not ours".
2. Simulated results and synthetic inventory are labelled as such, everywhere.
3. Never invent TBO API endpoints, fields or behaviour. `TBOProvider` stays a stub.
4. The checker (`solver/surely_checker`) is independent of the solver: shared types only (`surely_models`), no shared constraint code.
5. The LLM translates, code computes. LLM output is JSON-Schema validated, retried once, then falls back to asking the user.
6. Consequential actions (hold, book, cancel, apply repair) need an explicit approval token. Sagas use idempotency keys and compensate on failure.
7. Breaking test must be fair and honest, even if the baseline does better than expected.
8. Never copy code from animmasterlib.dev or any paid library. `/design-refs/` is gitignored.

## Design system
Cream `#F8F4E7` background, burgundy `#722F37` ink, rose `#D7A7B1` accent (never for small text). Archivo variable (expanded 800 headlines), OCR-B for codes and proof cards. Light, airy, thin rules. No generic template look.

## Stop and wait for boss
- End of every phase (print the Phase Report). Never start the next phase without "continue to Phase N".
- Before deleting files you did not create, rewriting git history, or pushing to any remote.
- Before any paid service, any dependency without a commercial-use licence, or any change to frozen schemas (TripSpec, Itinerary, ProofCard; RepairProposal is frozen after Phase 3).
- Before using real credentials, real TBO endpoints, real payment or personal data.
- After 3 failed attempts on one error: report what was tried, the error, a hypothesis, two options.

## Working conventions
- Plan first, tests first (RED, GREEN, IMPROVE), conventional commits.
- Windows only (D-015): every script is PowerShell. No bash, WSL, Linux tooling or system-wide installs.
- Python 3.12 via uv (`uv sync`, `uv run pytest`). Node 24, Go 1.27.
- Ports: gateway 8080, solver 8001, web 5173.
