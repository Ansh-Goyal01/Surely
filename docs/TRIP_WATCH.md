# Trip Watch: after the booking

Three surfaces, one engine:

| Surface | Who | Route |
|---|---|---|
| **Control tower** | TBO operations and agents | `/watch`: every watched trip ranked by risk, one inbox across the book, platform rules, the cost of watching |
| **Traveller app** | The traveller, directly (D2C) | `/traveller/<id>`: live day-by-day plan, decisions that are theirs, money credited back, things to do in their free time, answers about their booking |
| **Planner** | Agents, while planning | `/planner`: after confirmation, **Hand over to Trip Watch** books the itinerary through the TBO APIs and starts watching it |

> Everything here is **simulated**: a mock TBO platform (`docs/TBO_MOCK.md`), synthetic inventory,
> illustrative prices and a simulated clock. Numbers come from `eval/reports/watch_sim.*`.

## Why after the booking

Complex trips are booked months ahead, often six months. Between the booking and the return home,
airlines retime and cancel flights, hotels overbook or fail to reconfirm, prices move and the customer
changes their mind. Planning a complex trip is hard, but most of the work, cost and risk comes after the
booking.

TBO says the same about its own business. In its March 2026 investor presentation and November 2026
earnings call, management said:
- AI bots are likely to take over simple point-to-point and flight-plus-hotel bookings.
- TBO is moving travel advisors toward complex luxury trips worth US$10–20k.
- Those multi-destination trips need help when a component changes or fails after booking.

Today TBO's APIs don't push changes. A schedule change is only visible to whoever calls
`GetBookingDetails`, and post-booking changes go through `SendChangeRequest` and TBO's Ops team. The
burden falls on agents, and it grows with exactly the trips TBO wants more of.

## Philosophy

1. **A booked trip is a live system, not a PDF.** Surely treats every trip like a service in production:
   it is monitored, problems are found before the customer notices, and each fix is verified before it
   ships.
2. **Plans are cheap; guarantees are valuable.** Every fix Surely proposes, including a customer's own
   change request, is re-solved around what is already booked, priced with the real penalties, and
   passed by the independent H1–H12 checker before anyone sees it.
3. **AI translates, maths decides, humans approve.** The solver decides what is valid and cheapest.
   Platform rules decide what can happen automatically. A person approves everything else.
4. **One engine, three winners.** Every feature has to help the traveller (more for their money), the agent (more margin, less work) and TBO (supply sold, trips kept) at the same time. A price drop is split three ways, an upgrade sells premium supply with an agent markup, and a fix keeps the booking value on the platform.
5. **The platform owns the rules, not each agent.** TBO sets what is automatic, what needs an agent, what a
   traveller can change themselves, and how money found after booking is shared. Agents get autopilot,
   travellers get a direct line, and TBO keeps the data, the customer relationship and a view of risk
   across every booking.
6. **Watching must be cheap.** Supplier calls cost money, so checking every booking every day doesn't
   scale. Surely spends calls where risk is.

## Pain points and what Surely does about them

| When | Pain point | Surely |
|---|---|---|
| Months before | Airline retimes a flight and nobody notices until the connection fails at the airport | Polls on a risk-based cadence. Re-checks every connection with the H1–H4 rules. A safe retime is accepted automatically and the traveller told. A breaking one gets a proved fix, free because the airline caused it |
| Months before | Price drops after booking; the money is left on the table | Searches refundable hotels until their free-cancellation date. Books the same room cheaper first, then cancels the old one. The saving is split by platform rule |
| Months before | Free-cancellation deadlines pass unnoticed | Warns before each deadline, with advice based on the trip's open issues |
| Weeks before | Customer changes plans ("one more night in Paris") and the agent redoes the whole trip by hand | A change request is re-solved around what is booked. Every penalty and price difference is shown, the result is proved, and travellers can approve within a self-serve limit |
| A week before | Hotel loses the booking or fails to reconfirm | Checks the day after reconfirmation is due, then proposes a proved replacement before arrival |
| Any time | Supplier cancels (overbooking, airline cancellation) | Penalty-aware repair: booked items stay locked and only what broke changes, compared against cancel-and-refund |
| Months before | Premium rooms go unsold while booked travellers would happily pay a little more | **Upgrade radar.** The same city-wide search that re-prices the traveller's room spots higher-star hotels on deal, so it costs no extra call. The upgraded plan is proved before it is offered, and the traveller decides in their app. TBO sells premium supply, and the agent earns a markup |
| Throughout | Communication is scattered across WhatsApp threads | Every change produces a plain traveller message and a timeline entry. The traveller app answers questions about the booking from the booking record (no LLM, never invents a time) and passes everything else to the agent |
| On the trip | "What do we do on our free afternoon in Barcelona?" | The traveller app suggests activities that fit the time actually free, ranked by the traveller's interests and checked against flights, hotels and opening hours. They are bookable in one tap through the Sightseeing API |
| Across the agency | Nobody sees which of 500 trips are at risk | The control tower ranks every trip by a risk score (open fixes, same-day connections, non-refundable exposure, days to departure, pending reconfirmation), with one inbox across the book |

Not built yet, stated plainly: in-trip delays and missed transfers (needs live flight status), monitoring of
booked activities, transfers through TBO's API, FX movement on unpaid balances, and post-trip refunds and claims.

## How it works

```
Planner (plan + prove)  →  book through TBO APIs  →  Trip Watch
                                                       │ cadence: when to look
                                                       │ GetBookingDetails / BookingDetail / Search
                                                       ▼
                                               detect (retime, cancel, reconfirm, price, deadline)
                                                       ▼
                                               fix: repair or re-plan around booked items, then the H1–H12 checker
                                                       ▼
                                               platform rules: automatic / agent / traveller
                                                       ▼
                                               apply through TBO APIs (book new first, then cancel), ledger, message
```

**Cadence** (`watch/policy.py`):

| Days to the item | Booking-detail check |
|---|---|
| more than 120 | every 14 days |
| 46–120 | weekly |
| 15–45 | every 3 days |
| 14 or fewer | daily |

Legs in a same-day connection are checked twice as often. Hotels are checked the day after reconfirmation
is due. Refundable hotels are price-searched weekly, then every 3 days in the month before their deadline,
and never after it.

**Platform rules** (illustrative defaults, editable on `/watch`):
- Accept safe retimes automatically.
- Price drops: act when the saving is at least ₹2,000 and 4%. Split 60% traveller, 25% agent, 15% platform.
- Travellers can approve their own changes up to ₹15,000 extra.
- Upgrades: offer only rooms at least 15% below their published rate that cost at most 35% more than the traveller
  paid. The agent's markup is 8% of the extra cost.
- Warn 3 days before a free-cancellation deadline.

## Results (simulated, `eval/reports/watch_sim.md`)

60 synthetic trips booked between November 2026 and February 2027 through the mock TBO APIs, watched
until everyone was home. Supplier events are seeded; every proposed fix was accepted, and a third of upgrade
offers were taken.

- **113 of 113** supplier changes on live bookings were caught **before** the flight or check-in date.
  The median time to notice was 1.5 days.
- **31 of 31** fixes passed the checker. They paid ₹86,810 in penalties in total, compared with
  ₹39,66,260 if those trips had been cancelled and refunded.
- **75** price drops rebooked, worth **₹3,14,250**: ₹1,88,550 back to travellers, ₹78,562 to agents and
  ₹47,138 to the platform.
- **69** premium upgrades offered and **25** accepted: ₹38,940 of extra spend on premium rooms
  that would otherwise have gone unsold. Agents earned ₹3,479 in markup.
- **253 of 366** issues needed no one: safe retimes, price drops and deadline checks under platform rules.
  42 needed an agent, and 69 were offers made in the traveller's app.
- **76.1% fewer API calls** than checking every booking daily (23,396 versus 98,048).

The supplier event rates and the upgrade take rate are assumptions (`docs/TBO_MOCK.md`, `docs/ASSUMPTIONS.md`),
not measured industry rates. Solves are time-limited, so a rerun can book slightly different trips and the counts
shift a little; `/story` and its test read the saved report.

## Business case

- **For TBO:** trips are kept instead of refunded, revenue comes from post-booking changes, and fewer
  Ops tickets need a person. TBO also gains a direct relationship with the traveller, and a platform
  share of the money found after booking.
- **For agents:** autopilot on the routine work, a share of savings, markup on upgrades and activities, and a
  priced, proved answer to "what would this change cost?" before promising anything to the customer.
- **For travellers:** problems are fixed before they show up at the airport, money comes back when
  prices fall, better rooms are offered when they go on deal, and the app answers "what's my flight time?" and
  "what can we do on Tuesday afternoon?" at 2 a.m. They can make small changes themselves.
- **Cost to run:** one small server. The solver only runs when something changed, and the LLM is not
  used in Trip Watch at all (messages and booking answers are templates). Polling cost falls by about three
  quarters, and one city-wide hotel search serves both the price check and the upgrade radar.

## Run it

```bash
# 4 terminals (Linux/macOS), or scripts\dev.ps1 on Windows, which starts all of them
uv run --package surely-tbosim uvicorn surely_tbosim.app:app --host 127.0.0.1 --port 8010
uv run --package surely-solver uvicorn surely_solver.app:app --host 127.0.0.1 --port 8001
cd gateway && SOLVER_URL=http://127.0.0.1:8001 LLM_PROVIDER=mock go run ./cmd/gateway
cd web && npm run dev          # then open http://127.0.0.1:5173/watch
```

Evaluation: `uv run --package surely-eval python -m watch_sim.run` (about 2 minutes for 60 trips).
Tests: `uv run --package surely-solver pytest solver/tests/test_watch.py` and
`uv run --package surely-tbosim pytest tbosim/tests`.
