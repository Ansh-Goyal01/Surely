# Assumptions

> Stub. Every simulation parameter (synthetic inventory, manual-rebook policy, disruption scenarios) is recorded here as it is introduced, and every output built on them is labelled **simulated**.

- All inventory is synthetic and seeded (`INVENTORY_SEED`). Nothing here reflects real TBO inventory or prices.
- The synthetic inventory covers June 2027 only (D-018). The demo clock in `/app` is 2027-05-20 (`GET /api/meta`).

## Impact simulation (`eval/impact_sim`, report `eval/reports/impact_sim.*`)
| ID | Assumption |
|---|---|
| A-IMP-1 | The book is 499 synthetic trips: 2 to 4 cities drawn from 8 European cities, 5 to 10 nights, 1 to 4 adults, departing 6 to 16 June 2027, each booked at the cheapest plan the solver finds with a budget 15% above it. The repaired trip may cost up to 20% above its booked budget (`DEFAULT_SLACK`). |
| A-IMP-2 | A manual rebook is the result of a naive from-scratch re-plan (generous: the advisor is assumed to find the optimal unconstrained plan) and takes 45 minutes of handling. The 45 minutes is an assumption, not a measurement, and is labelled as such everywhere it appears. |
| A-IMP-3 | Value retained is capped at the trip's original booked value, so a repaired trip that costs more is not counted as more than 100% retained. |
| A-IMP-4 | A city closure is treated conservatively: affected items still incur their normal cancellation penalty, because we do not know that suppliers would waive it. Flight cancellations, overbookings and supplier failures carry no penalty (supplier-initiated). |
| A-IMP-5 | The disruption is "Paris closed 15 to 17 June 2027", detected on 10 June 2027. Items already consumed on that date (flights departed, stays begun) are locked. |
| A-IMP-6 | Planning the book runs in parallel; repairs run one at a time so measured latencies are not inflated by CPU contention. Timings are from one Windows 11 machine with 12 logical cores and are not a benchmark. |

## Limitations that apply to every reported number
- **Time-limited solves are not proven optimal.** The planner returns the best plan found within its time limit, so "cheapest" and relaxation savings vary between runs and between machines under load (observed: the same request priced at 2.98 and 3.24 lakh rupees). Counts such as "58 trips affected" (59 in an earlier run) can shift slightly on rerun, and a request near the time limit can return no answer on a busy machine (the breaking test gave 50, 50 and 49 of 50 in three runs on 2026-11-08); the checker verdicts (no invalid plan) do not change.
- **Targets not met.** Plan latency target is 2 s: the breaking-test median is 10 s and p95 19 s on this machine (the hardest 5 to 6 city requests escalate to a slower solve). Repair target is 1 s: the impact-sim median proposal time is 3.8 s.
- **Breaking test.** Ground truth for "feasible" is "CP-SAT found a plan within 8 s"; "infeasible" is a CP-SAT proof. The LLM-only baseline has NOT been run (it needs an API key, D-014), so no Surely-versus-LLM comparison exists yet.
- **Literature figures** in `docs/CITATIONS.md` (0.6%, 44.4%, 97.9%, 93.9% / 97.0%) were checked against their sources on 8 Nov 2026, with their conditions: 44.4% is ATLAS's validation-set figure (35.0% on test), 97.9% is self-reported by OpenSymbolicAI, and 97.0% is Hao et al.'s GPT-4 variant with a JSON pre-step (headline 93.9%). They are TravelPlanner results, a different benchmark from Surely's synthetic one.
- **Follow-up questions** quote a relaxation's saving measured with a time-limited solve, so the figure is indicative.
- **Repair window (D-024):** a repair first re-plans only the affected dates plus one day on each side and keeps every other day exactly as booked; only if no valid repair exists there does it re-plan the whole trip. The flights into and out of an affected stay, and its activities, are treated as unkeepable (a closed city cannot be flown out of).
- **Pruned candidates (D-024):** planning first considers the 2 cheapest flights per route and day, 3 hotels and 4 activities per city (required ones always kept), and falls back to every candidate before ever answering "no valid trip".
- **Illustrative content on `/story`:** the TripSpec card, the alert and repair cards in the five steps, the ticket stack and the disruption departure board are labelled examples ("Illustrative", "Example itinerary on synthetic inventory"); the MCP console replays a real recorded session; every Surely statistic matches `eval/reports` and is checked by `web/src/story/story.test.ts`. The destination images are Gemini-generated illustrations owned by the team.

## Phase 7 assumptions
- A-P7-1 Real attraction names label synthetic slots; prices, hours and availability stay synthetic.
- A-P7-3 Positions inside a city are illustrative (hash of the id). Walking 4.5 km/h up to 2 km, otherwise transit at 15 km/h including waiting; distance is straight line x 1.3.
- A-P7-4 Be at the airport 150 minutes before departure.
- A-P7-5 Food (INR 1,800 / 3,200 / 6,000 per adult per day by hotel tier) and local transport (INR 600) are planning assumptions, children at 60%; insurance is not priced.
- A-P7-6 A hold lasts 30 minutes (simulated, tracked in the browser); the payment step is a mock and takes no card.
- A-P7-7 Calendar files use UTC times so every client shows the right moment.
