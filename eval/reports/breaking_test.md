# Breaking test (50 requests, seed 20261107, SIMULATED inventory)

**Claim:** On 50 hard synthetic requests (8 deliberately impossible), Surely gave 41 valid plans and 8 correct 'no valid trip' answers, 0 invalid plans (independent checker, simulated inventory). LLM-only baseline: NOT RUN to completion. An interrupted run saved gemini-flash-latest answers for 6 of 50 requests (T1: 6); 6 were valid. Too few to compare, so no comparison is claimed.

| System | Model | valid plan | correctly declared infeasible | invalid plan | wrongly declared infeasible | no answer |
|---|---|---|---|---|---|---|
| Surely | OR-Tools CP-SAT 9.15.6755 + independent checker | 41 | 8 | 0 | 0 | 1 |
| LLM only (1 attempt) | NOT RUN: gemini-flash-latest reached its daily quota after 6 of 50 requests (partial answers listed separately, not compared) | | | | | |
| LLM only (self-corrected) | NOT RUN: gemini-flash-latest reached its daily quota after 6 of 50 requests (partial answers listed separately, not compared) | | | | | |

**Partial baseline (not a comparison):** saved gemini-flash-latest answers for 6 of 50 requests (T1: 6). Single attempt: valid plan 6, correctly declared infeasible 0, invalid plan 0, wrongly declared infeasible 0, no answer 0. After self-correction: valid plan 6, correctly declared infeasible 0, invalid plan 0, wrongly declared infeasible 0, no answer 0.

## Surely by tier

| Tier | Requests | Valid | Correctly infeasible | Invalid | Other |
|---|---|---|---|---|---|
| T1 | 12 | 12 | 0 | 0 | 0 |
| T2 | 14 | 14 | 0 | 0 | 0 |
| T3 | 10 | 9 | 0 | 0 | 1 |
| T4 | 6 | 6 | 0 | 0 | 0 |
| I | 8 | 0 | 8 | 0 | 0 |

Surely latency (all requests, this machine): median 1.86 s, p95 17.53 s, max 26.45 s.

Ground truth: 'feasible' = CP-SAT found a plan with a long limit; 'infeasible' = proven by CP-SAT. See docs/ASSUMPTIONS.md for limitations.

![violations](breaking_test_violations.svg)
