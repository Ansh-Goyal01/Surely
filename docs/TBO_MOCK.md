# Mock TBO platform (`tbosim/`)

Supplier APIs are paid and need credentials, so Surely runs against a **mock TBO platform**: a separate
service that copies the shape of TBO's public API documentation on top of Surely's synthetic inventory.
Everything it returns is **simulated**. Prices are illustrative, and no real TBO endpoint is called.

```
uv run --package surely-tbosim uvicorn surely_tbosim.app:app --host 127.0.0.1 --port 8010
```

## What is copied from TBO's documentation

| Product | TBO call order (public docs) | Mock endpoints |
|---|---|---|
| Air (Universal Air API) | Authenticate → Search → FareRule → FareQuote → SSR → Book (non-LCC hold) → Ticket → GetBookingDetails | `/air/Authenticate`, `/air/Search`, `/air/FareRule`, `/air/FareQuote`, `/air/Book`, `/air/Ticket`, `/air/GetBookingDetails` |
| Air, post-booking | GetCancellationCharges, SendChangeRequest (full/partial cancellation or reissue, processed by TBO Ops), GetChangeRequest | `/air/GetCancellationCharges`, `/air/SendChangeRequest`, `/air/GetChangeRequest` |
| Hotel (API v2.x) | Search → PreBook → Book → BookingDetail → Cancel | `/hotel/Search`, `/hotel/PreBook`, `/hotel/Book`, `/hotel/BookingDetail`, `/hotel/Cancel` |
| Sightseeing | Search → Book → Cancel (simplified) | `/sightseeing/Book`, `/sightseeing/Cancel` |

Behaviour taken from the docs:
- LCC fares go straight to `Ticket`. Non-LCC fares are held with `Book` until a ticketing deadline, then ticketed.
- `FareQuote` and `PreBook` re-price, and they report `IsPriceChanged` when the live price has moved since search.
- A change request is raised with `SendChangeRequest`. The first `GetChangeRequest` answers *Pending* (Ops is working on it), and a later one answers *Processed*.
- **There are no push notifications.** A schedule change or supplier cancellation only shows up when the client calls `GetBookingDetails` / `BookingDetail`. This is why Surely's polling policy, and the cost of its calls, matter.

## What is simulated (assumptions)

| ID | Assumption |
|---|---|
| A-TBO-1 | Live prices are a deterministic function of the item and the simulated week. Flights are cheaper far out and rise in the last three weeks. Hotels move ±8% week to week and drop about 20% in occasional "deal weeks" (unsold rooms). |
| A-TBO-2 | Every booked flight gets a seeded "life": 30% are retimed between booking and departure (−90 to +170 minutes, same day) and 3% are cancelled. |
| A-TBO-3 | Every booked hotel reconfirms 7 days before arrival. 7% fail to reconfirm, and 5% cancel on the supplier side (overbooking) 3–25 days before arrival. |
| A-TBO-4 | Refundable fares are free to cancel. Non-refundable fares lose the whole fare on a voluntary cancellation, matching the solver's policy model. Airline-initiated changes (a cancellation, or a retime of 60+ minutes) are free. |
| A-TBO-5 | Hotel cancellation is free until the last cancellation date. After it, the charge is the first night or the whole stay. Supplier-side failures are free. |
| A-TBO-6 | Per-call costs for comparing polling policies are illustrative (₹0.25 per booking-detail call, ₹1 per search). Real TBO API pricing is contractual and not public. |
| A-TBO-7 | Transfers are not mocked. They are arranged locally and noted on each trip. |

The rates for A-TBO-2 and A-TBO-3 are assumptions chosen to exercise every path. They are not
measured industry rates.

## Simulator controls (not part of any TBO API)

`/sim/clock` (get/set), `/sim/advance`, `/sim/reset`, `/sim/config` (`seeded_life` on or off),
`/sim/script` (a scripted event for a flight or hotel code), `/sim/inject` (an event for one booking),
`/sim/promo` (a hotel promotion), `/sim/meter` (calls per endpoint and per caller) and `/sim/events`
(a "god view" of every scheduled event, used only by tests and the evaluation).

## Pointing Surely at the real TBO APIs

All of Surely's post-booking traffic goes through one class, `solver/surely_solver/watch/client.py`
(`TBOClient`), using TBO's method names and call order. Moving to the real APIs means swapping the
base URL, adding TBO's authentication and mapping TBO's field names where the mock simplified them.
The engine, the cadence and the platform rules stay as they are.
