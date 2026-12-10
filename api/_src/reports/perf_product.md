# Product layer latency (SIMULATED inventory, warm solver, one request at a time)

Machine: Windows-11-10.0.26300-SP0. 5 fixed trips x 3 runs. Reproduce: `uv run --package surely-eval python -m perf.product`.

| Step | n | median | p95 | max |
|---|---|---|---|---|
| Engine plan (3 objectives, reference) | 15 | 0.814 s | 1.828 s | 1.917 s |
| Product plan (3 different options, checked, compared) | 15 | 1.138 s | 2.43 s | 2.443 s |
| Edit with diff | 15 | 0.341 s | 1.134 s | 1.14 s |
| Trip bundle (day by day, costs, calendar, before you go, map) | 15 | 0.012 s | 0.023 s | 0.024 s |
| Discover (4 priced ideas) | 3 | 2.208 s | 2.322 s | 2.322 s |

Plan target: 2.0 s at the median. The engine-level before and after of the earlier optimisations is in `perf.md`.
