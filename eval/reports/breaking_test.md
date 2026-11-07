# Breaking test (50 requests, seed 20261107, SIMULATED inventory)

**Claim:** On 50 hard synthetic requests (8 deliberately impossible), SUTRA gave 40 valid plans and 8 correct 'no valid trip' answers, 0 invalid plans (independent checker, simulated inventory). LLM-only baseline: NOT RUN yet (no API key configured), so no comparison is claimed.

| System | Model | valid plan | correctly declared infeasible | invalid plan | wrongly declared infeasible | no answer |
|---|---|---|---|---|---|---|
| sutra | OR-Tools CP-SAT 9.15.6755 + independent checker | 40 | 8 | 0 | 0 | 2 |
| llm_single | NOT RUN: --sutra-only | | | | | |
| llm_corrected | NOT RUN: --sutra-only | | | | | |

## SUTRA by tier

| Tier | Requests | Valid | Correctly infeasible | Invalid | Other |
|---|---|---|---|---|---|
| T1 | 12 | 12 | 0 | 0 | 0 |
| T2 | 14 | 14 | 0 | 0 | 0 |
| T3 | 10 | 8 | 0 | 0 | 2 |
| T4 | 6 | 6 | 0 | 0 | 0 |
| I | 8 | 0 | 8 | 0 | 0 |

SUTRA latency (all requests, this machine): median 10.0 s, p95 19.09 s, max 45.87 s.

Ground truth: 'feasible' = CP-SAT found a plan with a long limit; 'infeasible' = proven by CP-SAT. See docs/ASSUMPTIONS.md for limitations.

![violations](breaking_test_violations.svg)
