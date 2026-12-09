# Post-booking simulation (SIMULATED)

60 synthetic trips booked through the mock TBO APIs between 2026-11-20 and
2027-02-28 (departures in June 2027), watched by Surely until 2027-07-01.
Supplier events come from the mock platform's seeded "life" for each booking; every fix Surely proposed
was accepted, and a third of upgrade offers (seeded) were taken. Seed 20261204. Nothing here is real TBO data or behaviour.

| What we measured | Result |
|---|---|
| Supplier events that hit a live booking | 113 |
| Detected by Surely | 113 (113 before the flight or check-in date), missed 0 |
| Time to detection | median 1.5 days, 90th percentile 6.5, max 11.4 |
| Issues raised | 366: connection_broken 3, deadline 109, flight_cancelled 6, price_drop 75, reconfirmation_failed 13, schedule_change 80, supplier_cancelled 11, upgrade_offer 69 |
| Handled automatically (platform rules) | 253 |
| Needed an agent | 42 |
| Offers made in the traveller's app | 69 |
| Fixes proposed / proved by the checker / applied | 31 / 31 / 31 |
| Penalties paid on applied fixes | ₹86,810 |
| Penalties cancel-and-refund would have paid on the same trips | ₹39,66,260 |
| Price drops rebooked | 75, saving ₹3,14,250 (traveller ₹1,88,550, agent ₹78,562, platform ₹47,138) |
| Premium upgrades offered / accepted | 69 / 25: ₹38,940 of extra spend on premium rooms, agent markup ₹3,479 |
| Monitoring API calls | Surely 23,396 vs 98,048 checking daily (76.1% fewer) |
| Illustrative monitoring cost | Surely ₹7,941 vs ₹38,317 |

Per-call costs are illustrative (₹0.25 per booking-detail call, ₹1.0 per search);
real TBO API pricing is contractual and not public. "Moot" events (0) hit bookings Surely had already
replaced. Run time 220.5 s.
