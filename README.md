<div align="center">

# SUTRA <sub>सूत्र</sub>

### Complex trips, compiled and kept alive.

A neuro-symbolic trip engine for travel advisors and AI assistants.<br/>
An LLM understands the request, a constraint solver **proves** the itinerary against live inventory,<br/>
and when a city closes mid-journey, SUTRA **repairs** the trip instead of cancelling it.

[![OR-Tools CP-SAT](https://img.shields.io/badge/solver-OR--Tools_CP--SAT-722F37?style=flat-square)](https://developers.google.com/optimization/cp/cp_solver)
[![MCP](https://img.shields.io/badge/MCP-headless_tools-722F37?style=flat-square)](docs/MCP.md)
[![Go](https://img.shields.io/badge/gateway-Go-00ADD8?style=flat-square&logo=go&logoColor=white)](gateway)
[![Python](https://img.shields.io/badge/solver-Python_3.12-3776AB?style=flat-square&logo=python&logoColor=white)](solver)
[![React](https://img.shields.io/badge/web-React_%2B_TypeScript-61DAFB?style=flat-square&logo=react&logoColor=black)](web)

**[How it works](#how-it-works)** · **[Results](#results)** · **[Run it](#run-it-in-5-minutes)** · **[MCP](#headless-any-ai-assistant-can-call-it)** · **[Demo script](docs/DEMO.md)** · **[Docs](#documentation)**

<br/>

<img src="docs/media/hero.jpg" alt="SUTRA landing page: Complex trips, compiled and kept alive." width="100%"/>

</div>

> [!IMPORTANT]
> **Everything in this repository is simulated.** Inventory, prices, bookings and vouchers are synthetic and seeded. No real supplier API is called. Every SUTRA number on this page comes from a seeded script in [`eval/`](eval) with a saved report in [`eval/reports/`](eval/reports). Figures from published papers are marked *published, not ours* and sourced in [`docs/CITATIONS.md`](docs/CITATIONS.md).

---

## The problem

AI chatbots can describe ten nights across four European cities in seconds. They cannot tell you that the connection is shorter than the airport allows, the museum is closed on the day it booked, or the total is over budget. On the TravelPlanner benchmark, GPT-4 alone produced a plan meeting every constraint **0.6%** of the time *(published, not ours: [Xie et al., ICML 2024](https://arxiv.org/abs/2402.01622))*.

Point-to-point bookings are moving to bots. **Complex, multi-city trips stay with human advisors.** Those trips are the ones that break when a city closes, a flight is cancelled or a hotel overbooks. Today the default answer is to cancel and refund, which loses the booking and charges the penalties.

**SUTRA is the engine for those trips.** It plans them so that every booking rule is checked before anyone sees an option. When something goes wrong, it repairs the trip while keeping what is already booked.

## What makes it different

| | Chatbot travel planner | **SUTRA** |
|---|---|---|
| Who builds the itinerary | The LLM writes it | A **CP-SAT solver** builds it from inventory; the LLM only translates words into a typed spec |
| Is it valid? | Hope so | **Proved.** An independent checker verifies 12 hard rules (H1 to H12) and attaches a proof card to every option |
| Impossible request | Invents a plan anyway | Says **"no valid trip"**, explains why, and offers measured fixes ("flexible by 2 days saves ₹X") |
| City closes mid-trip | Cancel and refund | **Penalty-aware repair**: non-refundable items stay locked, the cheapest valid fix is proposed with a diff |
| Booking or cancelling | One tool call away | **Needs a human.** One-use approval tokens; idempotent sagas that roll back on failure; full audit log |
| Other AI assistants | Not reachable | **Headless MCP server.** Claude, ChatGPT or any MCP client can plan and propose, but never approve |

## How it works

```mermaid
flowchart LR
    A["Request in plain words<br/>'4 cities in Europe, 10 nights,<br/>2 adults, ₹4 lakh, museums'"] --> B["1 · Compile<br/>LLM to typed TripSpec<br/>(JSON-schema validated)"]
    B --> C["2 · Solve<br/>OR-Tools CP-SAT<br/>3 diverse options"]
    C --> D["3 · Prove<br/>independent checker<br/>H1 to H12 proof card"]
    D --> E["4 · Guard<br/>detects disruptions,<br/>severity and money at risk"]
    E --> F["5 · Repair<br/>re-solve with booked<br/>items locked"]
    F --> G["Human approves<br/>saga executes,<br/>new vouchers"]
    C -.->|no valid trip| H["Measured relaxations<br/>dates ±2, budget +10%,<br/>drop a city"]
```

1. **Compile.** The language model maps a conversation to a typed `TripSpec`: travellers, dates, cities, nights, budget, hotel stars, pace, interests, accessibility. Every constraint is tagged hard or soft. Its output is schema-validated and retried once. It never produces a price, a time or a feasibility judgement. Offline, a deterministic rule parser takes its place, so the whole demo runs with no API key.
2. **Solve.** A CP-SAT model picks flights, hotels, transfers and activities from inventory and returns up to three genuinely different trips: cheapest, best experience and most flexible cancellation. Before asking a follow-up question, SUTRA probes the solver with candidate relaxations and asks only about the one that changes the trip most.
3. **Prove.** A separate checker (`solver/sutra_checker`) re-verifies every itinerary against the rule table. It imports only shared data types and none of the solver's code, so "0 invalid plans" means something.
4. **Guard.** Disruption events (city closed, flight cancelled, hotel overbooked, supplier failure) are matched to affected bookings, with severity based on time to departure and money at risk.
5. **Repair.** SUTRA re-solves with consumed and non-refundable items locked. It minimises cancellation penalties (judged against each item's last cancellation date), price change and number of changes, and compares the result with "cancel and refund" and a naive re-plan. Nothing changes until an advisor approves.

<details>
<summary><b>The 12 hard rules every itinerary must pass (H1 to H12)</b></summary>

| ID | Rule |
|---|---|
| H1 | Continuity: the traveller is physically in the city of every night's hotel |
| H2 | Every connection is at least the airport's minimum connection time |
| H3 | Hotel check-in no earlier than arrival plus transfer, and no earlier than the hotel's check-in time |
| H4 | Activities only on open days and hours, inside the city stay, with no overlaps |
| H5 | Total cost within budget |
| H6 | Room occupancy fits the travellers |
| H7 | Seats and rooms available at quote time |
| H8 | Return to origin by the end of the window |
| H9 | Nights per city within bounds |
| H10 | Every must-visit city included |
| H11 | No date or time errors across time zones |
| H12 | Every price equals the inventory price (no invented prices) |

The checker has unit tests per rule, property-based tests (Hypothesis) and mutation tests that corrupt valid itineraries and confirm each corruption is caught by the right rule ID.
</details>

<table>
<tr>
<td width="50%"><img src="docs/media/itinerary-tickets.jpg" alt="An itinerary assembling as tickets, each checked against inventory"/><br/><sub><b>Solve and prove.</b> Every piece is checked against inventory before the traveller sees it.</sub></td>
<td width="50%"><img src="docs/media/repair.jpg" alt="Repair: Rome kept, Paris rerouted to Barcelona, Amsterdam kept"/><br/><sub><b>Repair.</b> Booked items are locked; only what the disruption breaks is changed.</sub></td>
</tr>
<tr>
<td width="50%"><img src="docs/media/disruption-board.jpg" alt="Departure board: Paris closed, Barcelona rerouted, 100% of trips kept, 98.5% of value kept"/><br/><sub><b>Disruption.</b> "Paris closed 15 to 17 June" across 58 simulated trips.</sub></td>
<td width="50%"><img src="docs/media/mcp-refused.jpg" alt="Recorded MCP session: plan_trip and propose_repair succeed, apply_repair refused without a token"/><br/><sub><b>Headless.</b> A recorded MCP session: planning works, approving is refused.</sub></td>
</tr>
</table>

## Results

All results are **simulated**: synthetic inventory with 13 cities, 8,098 flights, 48 hotels and 96 activities, seed `20261107`. Each row links to the report that produced it.

| What we measured | Result | Report |
|---|---|---|
| **Breaking test**: 50 hard requests, 8 of them deliberately impossible | **41 valid plans + 8 correct "no valid trip" answers, 0 invalid plans** (49 of 50; one request timed out with no answer) | [`breaking_test.md`](eval/reports/breaking_test.md) |
| **Disruption impact**: "Paris closed 15 to 17 Jun", 499 booked trips, 58 affected | SUTRA repair kept **all 58 trips and 98.5% of booked value** | [`impact_sim.md`](eval/reports/impact_sim.md) |
| **Penalties paid** on those 58 trips | **₹29.2 lakh** with SUTRA, vs ₹87.2 lakh for a manual rebook and ₹1.04 crore for cancel-and-refund | [`impact_sim.md`](eval/reports/impact_sim.md) |
| **Plan latency** on the 50 requests | median **1.79 s** (target 2 s); p95 9.31 s | [`perf.md`](eval/reports/perf.md) |
| **Repair latency**, time to proposal | median **0.78 s** (target 1 s); p95 1.62 s | [`perf.md`](eval/reports/perf.md) |

<p align="center"><img src="eval/reports/impact_sim_gtv.svg" alt="Booked value retained under each policy, simulated" width="640"/></p>

**Context, not a head-to-head.** On TravelPlanner, a different benchmark with its own data, GPT-4 alone scores 0.6% and ATLAS, a multi-agent LLM system, scores 44.4% on the validation set (35.0% on test). Solver-backed planners report far higher. *(Published, not ours; conditions and sources in [`docs/CITATIONS.md`](docs/CITATIONS.md).)* An LLM-only baseline on our own 50 requests has been run for 6 of 50 so far, limited by a free-tier API quota. Until it reaches 50 of 50, **no SUTRA-versus-LLM comparison is claimed.**

<details>
<summary><b>Reproduce every number</b></summary>

```bash
uv run --package sutra-eval python -m breaking_test.run   # eval/reports/breaking_test.{json,md,svg}
uv run --package sutra-eval python -m impact_sim.run      # eval/reports/impact_sim.{json,md,svg}
uv run --package sutra-eval python -m perf.run --label after   # eval/reports/perf_after.json
```
Seeds are fixed. Solves are time-limited rather than proven optimal, so "cheapest" prices can differ by a few percent between runs. The manual-rebook policy and its 45-minute handling time are assumptions, listed in [`docs/ASSUMPTIONS.md`](docs/ASSUMPTIONS.md). The web app reads every figure it shows from these report files, and a test fails if the landing page drifts from them.
</details>

## The product: one workspace for the whole trip

`/app` is the Advisor Copilot: chat on the left, the trip workspace on the right (tabs on a phone). `/story` is the landing page.

| Tab | What it does |
|---|---|
| **Discover** | "10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian" returns four priced trip ideas |
| **Trip brief** | Editable chips for travellers, dates, cities, budget, pace, hotels, interests, food and accessibility. Assumptions are marked, and every change shows a diff before it applies |
| **Options** | Three different trips (route, hotel tier, pace), each with "why this works for you" and "what you give up" |
| **Day by day** | Flights, transfers, check-ins and activities on open days, meal ideas for dietary needs, usual weather, holidays. Lock, swap or move any activity |
| **Map and costs** | Route map; exact versus estimated costs; currency toggle; a money calendar of free-cancellation deadlines and money at risk |
| **Before you go** | Visa, insurance, money, power, safety, packing and phrases, each with its source, licence and date |
| **Bookings** | Hold (a saga), simulated payment, confirm; wallet PDF; visa-support itinerary PDF |
| **Live trip** | Today view; inject a disruption; guard alert; repair diff; approve |
| **Share** | Traveller page, itinerary PDF, `.ics` calendar, WhatsApp text. Agent mode adds markup and a branded quote; the client never sees the commission |
| **Evidence** | This trip's proof card with real values, price freshness and every source. "Try to break it" explains impossible requests and offers measured fixes |

## Headless: any AI assistant can call it

Travel is moving into AI assistants, and complex trips need an engine those assistants can call. The Go gateway serves an MCP server ([official Go SDK](https://github.com/modelcontextprotocol/go-sdk)) over stdio and streamable HTTP.

| Read tools: free to call, change nothing | Action tools: need a human-issued approval token |
|---|---|
| `plan_trip`, `get_trip`, `get_booking`, `get_vouchers`, `check_itinerary`, `explain_options`, `simulate_disruption`, `propose_repair` | `hold_trip`, `book_trip`, `apply_repair`, `cancel_item` |

No MCP tool can issue a token. An advisor presses **Approve** in the Copilot (`POST /api/approvals`), which mints a one-use token bound to exactly one action on one resource. An assistant can propose but never authorise. A recorded session ([`eval/reports/mcp_session.json`](eval/reports/mcp_session.json)) shows `plan_trip` returning options that passed 14 of 14 checks, `propose_repair` returning a repair, and `apply_repair` without a token refused with `approval_required`. Setup for Claude Desktop and Claude Code is in [`docs/MCP.md`](docs/MCP.md).

## Run it in 5 minutes

**Prerequisites:** [uv](https://docs.astral.sh/uv/getting-started/installation/) (it installs Python 3.12 for you), [Node.js](https://nodejs.org/) 24, [Go](https://go.dev/dl/) 1.27.3 or newer, and Git. No API key and no network are needed: the default is the offline rule parser on synthetic inventory.

```bash
git clone https://github.com/Ansh-Goyal01/surely.git sutra
cd sutra
```

### Windows (PowerShell): one command

```powershell
scripts\demo.ps1              # solver :8001, gateway :8080, web :5173, then opens /story
scripts\demo.ps1 -Offline     # guaranteed no network calls
scripts\test-journeys.ps1     # starts the stack, runs the demo journeys end to end, stops it
```

### macOS and Linux: three terminals

```bash
# 1 · solver
uv sync --all-packages
uv run --package sutra-solver uvicorn sutra_solver.app:app --host 127.0.0.1 --port 8001

# 2 · gateway
cd gateway
SOLVER_URL=http://127.0.0.1:8001 LLM_PROVIDER=mock go run ./cmd/gateway

# 3 · web
cd web && npm ci && npm run dev
```

Then open **http://127.0.0.1:5173/story** for the landing page or **http://127.0.0.1:5173/app** for the Copilot. Press `Shift+R` in the Copilot to reset the seeded demo state, or add `?demo=safe` to any URL to switch off the WebGL and scroll effects on slow machines.

> [!NOTE]
> The scripted runners and CI target Windows. On Linux, the Python suite and the web build and tests have been run from a fresh clone. The gateway commands above follow `scripts/dev.ps1` exactly.

<details>
<summary><b>Use a real language model (optional)</b></summary>

Copy `.env.example` to `.env` and set `LLM_PROVIDER` (`openai`-compatible, `anthropic` or `local`), `LLM_MODEL`, `LLM_API_KEY` and `LLM_BASE_URL`. Gemini works through its OpenAI-compatible endpoint, and Groq is supported as a backup. The model only fills the typed request. If it fails or times out, SUTRA falls back to the rule parser for that message. `.env` is git-ignored.
</details>

<details>
<summary><b>Run the tests</b></summary>

```bash
uv run pytest -q --ignore=eval/tests/test_journeys.py   # solver, checker, inventory, eval
cd gateway && go vet ./... && go test ./...              # gateway, sagas, approvals, MCP, LLM client
cd web && npx tsc --noEmit && npx vitest run              # web: types, unit tests, figures-match-reports test
```
On a fresh Linux clone: 135 Python tests pass (6 skipped), and 26 web tests pass with a clean type check and a production build.
</details>

## Capabilities

| A virtual travel agent should | Where SUTRA does it |
|---|---|
| Understand preferences, budget, dates and constraints in natural conversation | Copilot chat → typed `TripSpec`, with a "what I understood / what I assumed" confirmation |
| Ask relevant follow-up questions | Relaxations probed with the real solver; at most two questions, each with its measured effect |
| Recommend destinations | Discover tab and `POST /api/recommend`, with an explained ranking |
| Build itineraries combining hotels, flights, transfers and sightseeing | CP-SAT planner; every option checked against H1 to H12 |
| Discover and compare options | Three diverse options, a side-by-side table, `explain_options` |
| Validate prices and availability | Rules H7 (seats, rooms) and H12 (prices equal inventory) on every itinerary |
| Estimate total trip cost | Costs tab: exact versus estimated, currency toggle, money calendar |
| Refine itineraries dynamically | Brief edits and day edits trigger a minimal-change re-solve with a diff |
| Handle confirmations, vouchers and reservation questions | Bookings tab; Q&A answered only from the booking record ("not in the booking record" otherwise) |
| Handle cancellations, modifications, rebooking and disruptions | Cancel one item, disruption console, guard, penalty-aware repair, applied as a saga |
| Explain options and their implications | "Why this works / what you give up", proof cards, repair comparison against cancel-and-refund |
| **Seek confirmation before any consequential action** | Hold, book, cancel and apply-repair all need a one-use, human-issued approval token |

## Architecture

```mermaid
flowchart TB
    UI["Advisor Copilot<br/>React + TypeScript + Vite"] -->|REST + SSE| GW
    AI["Claude · ChatGPT · any MCP client"] -->|MCP over stdio or HTTP| GW
    GW["Go gateway<br/>orchestration · approval tokens · sagas · idempotency · audit log · LLM client · MCP server"] -->|HTTP and JSON| SV
    SV["Python solver service<br/>OR-Tools CP-SAT planner · guard · repair · product layer"] --> CK["Independent checker<br/>H1 to H12 · imports shared types only"]
    SV --> INV{{"InventoryProvider"}}
    INV --> SYN["SyntheticProvider<br/>seeded fixtures"]
    INV --> TBO["Real supplier provider<br/>stub until API access"]
```

**Why two services?** OR-Tools' Go wrapper needs native C++ libraries that are fragile on Windows, so the solver is a small Python service. Go handles what Go is good at: the gateway, concurrency, the MCP server, sagas and the approval layer. Every architectural choice and deviation is recorded in [`docs/DECISIONS.md`](docs/DECISIONS.md).

```
gateway/     Go: REST, SSE, MCP server, approvals, sagas, audit, LLM client
solver/      Python: CP-SAT planner, guard, repair, product layer, FastAPI app
  sutra_checker/   independent H1 to H12 checker (no solver imports)
models/      shared data types (TripSpec, Itinerary, ProofCard, RepairProposal)
inventory/   seeded synthetic generator, fixtures, real-supplier provider stub
facts/       sourced travel facts (visa, weather, holidays, phrases), each with source and date
web/         React app: /story (landing) and /app (Copilot workspace)
eval/        breaking test, impact simulation, latency, MCP recorder, journey tests, reports/
docs/        architecture, decisions, API, MCP, demo script, assumptions, citations, licences
scripts/     one-command runners
```

## Plugging in real inventory

The solver reads all inventory through one interface, [`InventoryProvider`](inventory/sutra_inventory/provider.py). [`TBOProvider`](inventory/sutra_inventory/tbo.py) is a deliberate stub for a real supplier: **no supplier endpoint, field or behaviour has been invented.** Going live means implementing that interface (cities, flights with minimum connection times, hotels with last cancellation dates, transfers, activities) against a supplier's documented APIs. Holds, confirmations and cancellations go through the `Supplier` interface in [`gateway/internal/booking`](gateway/internal/booking), which is currently a mock. A real supplier implements the same interface, and the saga, idempotency and approval layers stay unchanged.

## Honest limitations

- **Simulated data only.** Synthetic inventory covers June 2027. The impact simulation is one month of departures.
- **Latency targets are met at the median, not the tail.** Plan p95 is 9.31 s and repair p95 is 1.62 s. Solves are time-limited, not proven optimal, and one breaking-test request returned no answer within its limit.
- **The LLM-only baseline is partial** (6 of 50, free-tier quota). `scripts/baseline.ps1` resumes it without touching SUTRA's saved results.
- **MCP** is verified with our own recorded client. Configurations for Claude Desktop and Claude Code are documented in [`docs/MCP.md`](docs/MCP.md).
- **Travel facts** are complete for France, Italy and Spain (plus Schengen-wide visa and insurance rules). Other countries say "not covered yet" rather than guess.

## Documentation

| Doc | What's in it |
|---|---|
| [ARCHITECTURE](docs/ARCHITECTURE.md) | Request path, packages, layers |
| [DECISIONS](docs/DECISIONS.md) | Every architectural decision and deviation, with reasons |
| [API](docs/API.md) | REST and SSE endpoints, error shapes, approval rules |
| [MCP](docs/MCP.md) | Tools, transports, Claude Desktop and Claude Code setup |
| [DEMO](docs/DEMO.md) | Timed demo scripts with exact clicks and inputs |
| [ASSUMPTIONS](docs/ASSUMPTIONS.md) | Every modelling assumption behind the simulations |
| [CITATIONS](docs/CITATIONS.md) | Published figures, their exact conditions and sources |
| [LICENSES](docs/LICENSES.md) | Licences for every dependency, font, image and data source |

<div align="center"><sub>Every trip, provably possible.</sub></div>
