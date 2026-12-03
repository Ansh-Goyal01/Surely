# Impact simulation (499 synthetic trips, seed 20261107, SIMULATED)

**Claim:** In a SIMULATED disruption (Paris closed 15-17 Jun 2027) over 499 synthetic trips, 58 were affected. Surely repair kept 100.0% of them and 98.5% of their booked value, versus 96.6% / 95.4% for a manual re-plan (assumed model) and 0.0% / 0.0% for cancel-and-refund. Penalties paid: 2,916,550 INR (Surely) vs 10,354,120 INR (cancel and refund).

Scenario: Paris closed 15-17 Jun 2027. Detected 2027-06-10.

Trips affected: 58 of 499 (441 unaffected). Booked value at risk: 15,510,590 INR.

| Policy | Trips retained | Value retained | Penalties paid | Penalties avoided vs cancel | Extra cost to customers | Mean items changed |
|---|---|---|---|---|---|---|
| Cancel and refund | 0 (0.0%) | 0 (0.0%) | 10,354,120 | 0 | 10,354,120 | 7.55 |
| Manual rebook (assumed) | 56 (96.6%) | 14,796,310 (95.4%) | 8,718,420 | 1,635,700 | 10,835,950 | 7.34 |
| Surely repair | 58 (100.0%) | 15,272,500 (98.5%) | 2,916,550 | 7,437,570 | 4,291,830 | 6.29 |

Time to repair proposal (measured, this machine): median 1.075 s, p95 1.803 s, max 1.948 s.
Time to a checked quote (measured, includes comparison policies): median 1.834 s, p95 2.118 s.
Manual rebook handling time: 45 minutes per trip is an ASSUMPTION (A-IMP-2), not a measurement.

All inventory, prices, trips and policies here are synthetic. Assumptions: docs/ASSUMPTIONS.md.

![value retained](impact_sim_gtv.svg)
