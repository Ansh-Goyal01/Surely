# Impact simulation (499 synthetic trips, seed 20261107, SIMULATED)

**Claim:** In a SIMULATED disruption (Paris closed 15-17 Jun 2027) over 499 synthetic trips, 59 were affected. SUTRA repair kept 100.0% of them and 99.0% of their booked value, versus 88.1% / 83.1% for a manual re-plan (assumed model) and 0.0% / 0.0% for cancel-and-refund. Penalties paid: 3,071,150 INR (SUTRA) vs 10,350,430 INR (cancel and refund).

Scenario: Paris closed 15-17 Jun 2027. Detected 2027-06-10.

Trips affected: 59 of 499 (440 unaffected). Booked value at risk: 15,602,570 INR.

| Policy | Trips retained | Value retained | Penalties paid | Penalties avoided vs cancel | Extra cost to customers | Mean items changed |
|---|---|---|---|---|---|---|
| Cancel and refund | 0 (0.0%) | 0 (0.0%) | 10,350,430 | 0 | 10,350,430 | 7.59 |
| Manual rebook (assumed) | 52 (88.1%) | 12,968,900 (83.1%) | 9,024,620 | 1,325,810 | 10,906,490 | 7.47 |
| SUTRA repair | 59 (100.0%) | 15,442,420 (99.0%) | 3,071,150 | 7,279,280 | 5,285,900 | 8.0 |

Time to repair proposal (measured, this machine): median 3.838 s, p95 4.097 s, max 4.107 s.
Time to a checked quote (measured, includes comparison policies): median 5.09 s, p95 5.947 s.
Manual rebook handling time: 45 minutes per trip is an ASSUMPTION (A-IMP-2), not a measurement.

All inventory, prices, trips and policies here are synthetic. Assumptions: docs/ASSUMPTIONS.md.

![value retained](impact_sim_gtv.svg)
