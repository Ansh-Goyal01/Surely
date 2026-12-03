# SUTRA

**Complex trips, compiled and kept alive.** A neuro-symbolic trip engine for TBO VoyageHack 4.0 (Virtual Travel Agent and Travel Agent Copilot track). An LLM turns a request into a typed spec; a CP-SAT solver builds only itineraries that satisfy every hard constraint; an independent checker writes a proof card for each; a guard detects disruptions; a penalty-aware repair re-solves with booked items locked and executes the change as a safe saga after an advisor approves. Everything is also exposed headlessly as MCP tools.

> **Everything here is simulated.** All inventory, prices, bookings and vouchers are synthetic and seeded. No real TBO API is called (`TBOProvider` is a documented stub). Every number below comes from a seeded script in `eval/` with a saved report in `eval/reports/`; published figures are labelled "published, not ours" in `docs/CITATIONS.md`.

## Run it (Windows, PowerShell)
Prerequisites already on this machine: Python 3.12 + [uv](https://docs.astral.sh/uv/), Node 24, Go 1.27. Nothing is installed system-wide: dependencies live in `.venv`, `web\node_modules` and the Go module cache.

```powershell
scripts\demo.ps1               # solver :8001, gateway :8080, web :5173; opens http://127.0.0.1:5173/story
scripts\test-journeys.ps1      # starts the stack, runs the five demo journeys, stops it (exit 0 = all pass)
scripts\record-mcp.ps1         # records a real MCP session (stack must be running)
```
`scripts\demo.ps1` uses a real language model when `.env` holds a key (Gemini Flash, then Groq as a backup) and falls back to the offline rule parser by itself for any message the model cannot answer; `scripts\demo.ps1 -Offline` never touches the network. The model only translates words into a structured request: every price, time, rule and fact is computed by code or read from a sourced facts store. `Shift+R` in the Copilot resets the seeded state; add `?demo=safe` to a URL to disable WebGL/warp/scrub effects. Scripts for the demo: `docs/DEMO.md`. `scripts\verify-fresh-clone.ps1` clones the committed repo, installs, builds, runs every test suite and journeys J1 to J10, and reports.

## The one-stop workspace (Phase 7): `/app`
Chat on the left, the Trip Workspace on the right (tabs on a phone). Everything is simulated (synthetic inventory) and every real-world fact carries its source.
| Tab or feature | What it does | See it |
|---|---|---|
| Discover | "10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian" gives four priced trip ideas | type that request in `/app` |
| Trip brief | Editable chips (travellers, dates, cities, budget, pace, hotels, interests, food, accessibility); "I assumed" chips marked; every change shows a diff before it applies | Overview tab |
| Options | Three genuinely different trips (route, hotel tier, pace), each with "why this works for you", "what you give up" and a side-by-side table | Overview tab |
| Day by day | Timeline per day with flights, transfers, check-in, activities, meal ideas for your food needs, usual weather, holidays, tips | Day by day tab |
| Map, Costs | Schematic route map with pins; exact versus estimated costs, currency toggle, money calendar (free-cancellation deadlines and money at risk) | Map, Costs tabs |
| Before you go | Visa, insurance, money, power, safety and transport notes, weather, a packing list, closures, phrases, each with source, licence and date | Before you go tab |
| Bookings | Review, hold (a saga), simulated payment, confirm; hold expiry; wallet PDF; visa-support itinerary PDF; documents checklist | Bookings tab |
| Live trip | Today view with next item, countdown, map link, booking reference, emergency numbers; disruption, guard and repair with approval | Live trip tab |
| Share | Read-only traveller page, itinerary PDF, `.ics` calendar, WhatsApp text; agent mode adds markup, branded quote PDF and a client approval link (commission never reaches the client) | Share tab |
| Evidence | This trip's proof with real values, price freshness, every source; "Try to break it" explains impossible requests and offers measured fixes | Evidence tab |
Facts store: `facts/` (rebuild with `scripts\build-facts.ps1`; each curated fact is kept only if its evidence quote is found in the source page).

## What it does, against the problem statement
| The agent should | Where in SUTRA |
|---|---|
| understand preferences, budget, dates, constraints in natural conversation | Copilot chat: `POST /api/intake`, confirmation of what was understood and assumed |
| ask relevant follow-up questions | `POST /api/intake/questions`: relaxations probed with the real solver, each with its measured effect (indicative) |
| recommend destinations | `POST /api/recommend` (explainable ranking); the intake picks cities when only a count is given. `/story` has a destination strip; a `/app` destination list is not built yet |
| build itineraries combining hotels, flights, transfers, sightseeing | CP-SAT planner: up to 3 diverse options, each checked H1 to H12 |
| discover and compare options | three-option view, `POST /api/trips/{id}/explain`, MCP `explain_options` |
| validate prices and availability | checker rules H7 (seats, rooms) and H12 (prices equal inventory) on every itinerary |
| estimate total trip cost | every option carries its total; items listed with amounts |
| refine itineraries dynamically | `POST /api/intake/refine` then re-plan |
| post-booking: confirmations, vouchers, questions | booking view with vouchers; `POST /api/trips/{id}/ask` answers only from the booking |
| cancellations, modifications, rebooking, disruptions | cancel one item (approved), disruption console, guard, penalty-aware repair, apply as a saga |
| explain options and implications | option cards, proof cards, repair comparison against cancel-and-refund and a naive re-plan |
| seek confirmation before any consequential action | hold, book, cancel and apply-repair all need a one-use approval token issued by a human; MCP has no token-issuing tool |

## Results (all simulated; reproduce with the scripts)
**Breaking test** (`uv run --package sutra-eval python -m breaking_test.run`, seed 20261107, report `eval/reports/breaking_test.md`): on 50 hard synthetic requests (8 deliberately impossible), SUTRA gave **41 valid plans, 8 correct "no valid trip" answers, 0 invalid plans, and no answer on 1** (98%), judged by an independent checker. Latency: median 1.86 s, p95 17.53 s. Two other complete runs of the same code today gave 50 of 50; the saved run is the one reported (D-025). **The LLM-only baseline has not been run in full.** The free-tier Gemini key allows 20 requests a day, so it stopped after 6 of 50 requests. Those 6 (all tier T1, the easiest) were valid, and they are listed in the report as partial. There is no SUTRA-versus-LLM comparison and none is claimed.

**Impact simulation** (`uv run --package sutra-eval python -m impact_sim.run`, report `eval/reports/impact_sim.md`): 499 synthetic trips, "Paris closed 15 to 17 June 2027". 58 trips were affected. SUTRA repair kept all 58 and 98.5% of their booked value, versus 96.6% of trips and 95.4% of value for an assumed manual rebook and 0% for cancel-and-refund. Penalties paid: 2,916,550 INR for SUTRA against 8,718,420 INR for the manual rebook and 10,354,120 INR for cancel-and-refund. Repair proposal on this book: median 1.08 s, p95 1.80 s. The manual-rebook model and its 45-minute handling time are assumptions (`docs/ASSUMPTIONS.md`).

**Timings** (`uv run --package sutra-eval python -m perf.run`, report `eval/reports/perf.md`, one Windows 11 laptop, one request at a time): plan latency median **1.79 s** (target 2 s, met at the median), mean 2.97 s, p95 9.3 s (not met: 7 of 50 hard requests still need an escalated solve); repair, time to proposal, median **0.78 s** (target 1 s, met at the median), p95 1.62 s, over 24 bookings hit by the Paris closure. Before the optimisations in D-024 the same script measured 2.08 s / 14.5 s (plan median / p95) and 3.63 s (repair median), with the same correctness (50 of 50 plan requests answered correctly, 0 invalid itineraries). Solves are time-limited and not proven optimal, so "cheapest" prices vary a few percent between runs. With the free-tier Gemini key, real-LLM intake did not complete within the gateway's 60 s timeout (3 of 3; the gateway now retries 503 and 429 twice); the mock intake takes about 5 ms.

**Tests:** Python 80 (including tests that the latency optimisations keep plans and repairs correct), Go (6 packages, including the LLM client's retry rules), web 15 (including a test that ties every SUTRA figure on `/story` to `eval/reports` by exact value), plus six journey tests (`scripts\test-journeys.ps1`). The checker has unit, property (Hypothesis) and mutation tests.

## Architecture
```
Advisor Copilot (React + TS)         Claude / ChatGPT / any MCP client
        | REST + SSE                         | MCP (stdio + streamable HTTP)
        +------------> Go gateway <----------+   orchestration, sagas, idempotency, audit, LLM client
                            | HTTP/JSON
                   Python solver service          OR-Tools CP-SAT planner, repair, guard, independent checker
                            |
                   InventoryProvider              SyntheticProvider (seeded)  |  TBOProvider (stub)
```
The checker (`solver/sutra_checker`) imports only shared types, never solver code, so "0 invalid plans" is meaningful. Details and reasons: `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`. API: `docs/API.md`. MCP: `docs/MCP.md`.

## Limitations (also in `docs/ASSUMPTIONS.md` and `docs/DECISIONS.md`)
- Synthetic inventory covers June 2027 only; the impact simulation is one month of departures, not a quarter.
- Latency targets are met at the median (plan 1.79 s, repair 0.78 s) but not at p95 (plan 9.3 s, repair 1.62 s); solves are time-limited, not proven optimal, and a request near the limit can return no answer on a busy machine (R34 in the saved breaking-test run). On the impact-sim book the repair median is 1.08 s, just over the 1 s target.
- LLM baseline is partial (6 of 50) because the free-tier Gemini key allows about 20 requests a day. `scripts\baseline.ps1` advances it by one day of quota: it re-scores saved answers, stops cleanly when the quota runs out, and keeps SUTRA's saved results unchanged. Run it daily until 50 of 50 are answered; a paid key would finish it in one run. The mock LLM is the demo default and is never used as a baseline.
- `/story` is the team's approved redesign (D-023), ported from `handoff/sutra-story/` and checked against it by screenshots at 1440x900 and 390x844. Its copy is fixed text; a test fails if a SUTRA figure on it drifts from `eval/reports`. Lighthouse (production build, D-026): accessibility, best practices and SEO are 100 on `/app` and on `/story` once scrolled (97 at first paint, because the lede's words are lit by scrolling). Performance, median of 3 runs: `/app` 99 desktop and about 70 to 80 mobile; `/story` 64 desktop and about 35 mobile. The live WebGL sky and pinned scroll scenes are heavy on a throttled phone CPU.
- The MCP server is verified with our own recorded client, not yet from Claude Desktop or Claude Code.
- Literature figures (0.6%, 44.4%, 97.9%, 93.9% / 97.0%) are verified against their sources with their conditions in `docs/CITATIONS.md`; they are TravelPlanner results, not comparable head-to-head with SUTRA's synthetic benchmark.
- Windows only by decision (D-015).

## How TBO would plug in real inventory
`inventory/sutra_inventory/provider.py` defines the `InventoryProvider` interface the solver reads through. `TBOProvider` (`tbo.py`) is a stub whose `describe()` raises `NotImplementedError`: no TBO endpoint, field or behaviour has been invented. Plugging in means implementing that interface (cities, flights with minimum connection times, hotels with last-cancellation dates, transfers, activities) against TBO's documented APIs once real documentation and credentials exist. Holds, confirmations and cancellations go through the `Supplier` interface in `gateway/internal/booking`, currently a mock; a real supplier implements the same interface, and the saga, idempotency and approval layers stay unchanged.

## Layout
`gateway/` Go REST, SSE, MCP, sagas, LLM client | `solver/` planner, repair, guard, checker | `models/` shared types | `inventory/` synthetic generator, fixtures, TBO stub | `web/` React app (`/story`, `/app`) | `eval/` breaking test, impact sim, MCP recorder, journey tests, reports | `docs/` | `scripts/` PowerShell runners.
#   S u r e l y  
 