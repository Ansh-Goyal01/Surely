# Plan and repair latency: before vs after

All SIMULATED: synthetic inventory, the 50 breaking-test requests and 24 fixed bookings hit by "Paris closed 15-17 Jun 2027" (`eval/perf/repair_cases.json`). One request at a time on Windows-11-10.0.26300-SP0, 12 logical CPUs. Reproduce: `uv run --package surely-eval python -m perf.run --label <name>`, then `python -m perf.compare before after`. Raw data: `eval/reports/perf_before.json`, `perf_after.json`.

## Headline

| Metric | before | after | Change |
|---|---|---|---|
| Plan latency, median (target 2 s) | 2.08 s | 1.79 s | -14% |
| Plan latency, mean (target 2 s) | 4.74 s | 2.97 s | -37% |
| Plan latency, p95 (target 2 s) | 14.53 s | 9.31 s | -36% |
| Plan latency, max (target 2 s) | 14.99 s | 17.93 s | +20% |
| Plan requests that needed an escalated solve | 12 | 7 | |
| Repair, time to proposal, median (target 1 s) | 3.63 s | 0.78 s | -79% |
| Repair, time to proposal, mean (target 1 s) | 3.16 s | 0.85 s | -73% |
| Repair, time to proposal, p95 (target 1 s) | 4.00 s | 1.62 s | -59% |
| Repair, time to proposal, max (target 1 s) | 4.04 s | 1.73 s | -57% |
| Repair, full response incl. comparison, median | 4.78 s | 1.64 s | -66% |
| Repair, full response incl. comparison, p95 | 5.76 s | 1.89 s | -67% |
| Cold start: process start to port open | 1.54 s | 1.52 s | -2% |
| Cold start: first /plan request | 1.65 s | 1.56 s | -6% |
| Cold start: second /plan request | 1.53 s | 1.53 s | -0% |
| Cold start: process start to first answer | 3.19 s | 3.08 s | -4% |
| LLM intake, mock LLM, median | 5 ms | 6 ms |  |
| LLM intake, gemini-flash-latest, median of successful intakes | n/a | n/a |  |
| LLM intake, gemini-flash-latest, failed | 3 of 3 | 3 of 3 | |

Cold start for `before` was measured with `SOLVER_WARMUP=0` (the service as it started before the warm-up existed); everything else in both columns is the same code path.

Inventory fetch: loading the fixture takes 0.03 s and indexing it 0.04 s, once per process (8,098 flights, 48 hotels, 96 activities); a warm service spends no time on it per request.

## Correctness did not move

| Plan outcome (50 requests) | before | after |
|---|---|---|
| valid | 42 | 42 |
| correct infeasible | 8 | 8 |
| wrong infeasible | 0 | 0 |
| invalid feasible claim | 0 | 0 |
| no answer | 0 | 0 |
| itineraries rejected by the independent checker | 0 | 0 |

| Repair (24 bookings) | before | after |
|---|---|---|
| status ok | 24 | 24 |
| penalties paid, total INR | 1,400,000 | 1,312,300 |
| items changed, total | 201 | 155 |
| price change, total INR | 1,054,670 | 596,600 |

Cheapest option's price, per request planned in both runs (42): median change +0.0%, 20 cheaper, 15 dearer, 7 unchanged. Solves are time-limited, so prices also vary a little between identical runs.

## Where the time goes: plan (seconds per request)

| Stage | before median | before mean | after median | after mean |
|---|---|---|---|---|
| model build | 0.339 | 0.449 | 0.189 | 0.298 |
| solve | 1.642 | 3.752 | 1.594 | 2.229 |
| checker | 0.004 | 0.004 | 0.003 | 0.003 |
| relaxation probe | 0.000 | 0.533 | 0.000 | 0.441 |
| other | 0.000 | 0.000 | 0.000 | 0.000 |

## Where the time goes: repair (seconds per request)

| Stage | before median | before mean | after median | after mean |
|---|---|---|---|---|
| disrupted inventory | 0.152 | 0.157 | 0.000 | 0.001 |
| model build | 1.470 | 1.454 | 0.477 | 0.478 |
| solve | 3.257 | 2.739 | 0.272 | 0.376 |
| comparison wait | 0.000 | 0.049 | 0.800 | 0.745 |
| checker | 0.006 | 0.006 | 0.002 | 0.002 |
| other | 0.006 | 0.006 | 0.004 | 0.005 |
