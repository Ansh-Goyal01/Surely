# Demo script

Everything runs offline on one Windows machine with the mock LLM and synthetic inventory. Start it with `scripts\demo.ps1` (opens `http://127.0.0.1:5173/`); stop with Ctrl+C. Press **Shift+R** in the planner before each run to reset the seeded state. Add `?demo=safe` to any URL to switch off every WebGL/warp/scrub effect if a projector or laptop struggles.

**Say what is on screen.** The planner is time-limited, so a price can differ by a few percent between runs; read figures off the screen rather than from this script. Say "simulated" and "synthetic inventory" whenever you show a number.


## The platform in one pass (tabs, 4 minutes)

The app is one platform with six tabs under a fixed nav; each tab is its own view and switching draws a curtain transition.
1. **Story** (`/`): scroll the film, then press *Open the planner* at the finale.
2. **Planner**: pick a request card (or type one), open *Best experience*, then *Day by day*. Try *As a deck* on the options.
3. **How it works**: step through the six stages (Read, Search, Solve, Check, Book, Watch), deal the option deck, read the fourteen checks, flip the repair cards, and try *Test it yourself* with an impossible request.
4. **Explore**: hover a city (the photo dissolves into brass pixels), then choose one or a ready-made trip: the Planner opens already planning it.
5. **Live trips**: *Book the demo trip*, *Add the agency's book*, then *Fast-forward to next decision*.
6. **Traveller**: the Mehra family's app in a phone; accept the Paris upgrade.

## 2 to 3 minute script (the planner, journeys J1, J3, J5)
1. Open `http://127.0.0.1:5173/planner`. Point at the banner: *synthetic inventory, simulated*.
2. **J1 Plan.** Click the first example chip ("4 cities in Europe, 10 nights…"), click **Compile**. Read the three boxes: *what I understood*, *I assumed*, and (a few seconds later) a follow-up question with its measured saving. Click **Plan this trip**.
3. The options unfold (up to three: cheapest, best experience, most flexible). Read one column: total, route, free-cancellation items, "14/14 ✓". Click the **Cheapest** column: the proof card lists every check with its value.
4. In the booking panel click **Approve and hold**, then **Approve and book**. Vouchers appear beside each item. Say: the buttons are the human approval step; an assistant can never press them.
5. **J3 Disrupt.** In *Disruption console* leave "City closed" and Paris selected (dates default to the Paris stay), click **Inject and propose a repair**. Read the guard banner (severity, money at risk), then the repair: *Kept* and *Rerouted* stamps, penalties, price change, the three-policy comparison and the repair proof card.
6. Click **Approve repair**. The board flips and new vouchers appear.
7. **J5 Service.** In *Ask about this booking* type "what's my hotel's cancellation deadline in Paris?" The answer cites the booking. Then ask "what is the wifi password at the hotel?" and show it answers *not in the booking record*.

## 5 minute finale script
1. **Story (90 s).** Open the Story tab (`/`). The loader counts 00 to 100 ("Checking twelve rules before take-off") while the photos and fonts load, then the window shade lifts onto the live sky. Scroll: the window opens until you fly through it, "Chatbots guess trips. Surely proves them.", the three Refused rules and the evidence strip. Say clearly that 0.6% and 44.4% are *published, not ours* (TravelPlanner, sources in `docs/CITATIONS.md`; 44.4% is ATLAS's validation-set figure), and that 98% is Surely's own result on simulated inventory with no LLM head-to-head claimed (the Gemini baseline stopped at 6 of 50 on a free-tier quota). Then the five steps, the tickets falling into place, and the disruption board flipping Paris to Barcelona (100% of trips and 98.5% of value kept across 58 simulated trips).
2. **Planner (2 min).** Run steps 2 to 6 above. Mention the audit trail: `GET /api/audit`.
3. **Refinement, J2.** Plan "Paris, Rome and Barcelona for 9 nights, 2 adults, budget ₹5 lakh", then type "swap Barcelona for Florence and add a cooking class" in *Change something*. Optional: use the Amsterdam wording and show Surely saying there is *no valid trip* and why, with measured fixes (cooking classes exist only in Barcelona, Bali, Florence and Kyoto in this inventory).
4. **Evidence (60 s).** Click **Evidence**. Impact simulation: of the affected trips Surely repair kept all of them and 98.5% of their value, against the assumed manual rebook (96.6% / 95.4%, close behind) and cancel-and-refund; Surely's clearer win is penalties (2.9 M INR against 8.7 M and 10.4 M). Say the 45-minute manual time is an assumption. Say the latency honestly (`eval/reports/perf.md`): plan median 1.79 s and repair median 0.78 s meet the 2 s and 1 s targets, but the slowest requests do not (plan p95 9.3 s, repair p95 1.62 s).
5. **Headless, J4 (60 s).** Back on the Story tab (`/`), scroll to *Any AI assistant can call it. None can approve it.* This is a real recorded MCP session: `plan_trip`, `propose_repair`, then `apply_repair` refused without a token. To show it live: `scripts\record-mcp.ps1`, or add the server to Claude Desktop or Claude Code with `docs/MCP.md`.

## Before presenting
- `scripts\test-journeys.ps1` should report 6 passed (J1 to J5, plus the infeasible J2 wording) and exit 0.
- `eval/reports/mcp_session.json` is committed; re-run `scripts\record-mcp.ps1` (with the stack up) to refresh it.
- the Story tab (`/`) loads its fonts and images locally, so it works offline. If the projector machine struggles with the WebGL sky, use `/?demo=safe` (static sky images, no pinned scenes).

## Phase 7 demo (3 minutes, `scripts\demo.ps1`, open http://127.0.0.1:5173/planner)
Seeded data, so the results repeat. With a key in `.env` the assistant uses a live model; `-Offline` uses the rule parser (same flow).

| Time | Do this | What you see |
|---|---|---|
| 0:00 to 0:15 | Open the Story tab (`/`): the hook "Chatbots guess trips. Surely proves them." | the approved story page |
| 0:15 to 1:15 | In the Planner tab (`/planner`) send `10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian`; pick the idea with Florence; open Best experience | four priced ideas, the live progress ("Checking 1,262 flights…"), three different trips with why and what you give up, then day by day with vegetarian meal ideas, the Uffizi on an open day, weather with its source, the map and costs |
| 1:15 to 1:45 | Send `make day 4 lighter and add a cooking class in Florence`; press Apply | a diff (kept, changed, added, removed, cost change), still 12/12 hard rules |
| 1:45 to 2:05 | Send `do we need a visa, and what should we pack?`; then Bookings, Visa-support itinerary (PDF) | sourced visa facts and a packing list, each with a source chip; a PDF for the consulate |
| 2:05 to 2:35 | Bookings: hold, simulated payment, book; Live trip: inject Paris closed 15 to 17 June, approve the repair | the guard alert, a repair that keeps the non-refundable nights, new vouchers |
| 2:35 to 2:50 | Switch to Agent, Share: 8% markup, Build quote, download the branded quote, open the client link | agent sees net, markup and commission; the client page and PDF show only the total |
| 2:50 to 3:00 | `scripts\record-mcp.ps1` output or Claude calling the MCP tools; the closing line | the headless engine |

## Trip Watch: after the booking (about 4 minutes)

Open `http://127.0.0.1:5173/watch` (the control tower).

1. **Book the demo trip.** Say: "Booked on 15 December, six months before travel. Eight bookings made through TBO-shaped APIs: PNRs and hotel confirmations on the right."
2. **Add the agency's book.** Eighteen more trips, each with its own unscripted supplier events. Point at the KPI strip and the book sorted by risk. Say: "This is TBO's view: what is at risk across every booking, right now."
3. **Fast-forward to next decision.** Price drops are rebooked automatically under the platform rule (same room, still free to cancel), and safe retimes are accepted. Point at **Handled with no one** and **Found in price drops**. Say: "Nobody had to click." Keep fast-forwarding, handling what the agents' inbox shows, until 2 April.
4. On 2 April, click the Mehra trip (T-0001) in the book. **Connection broken:** "The airline moved the Delhi–Dubai leg 63 minutes. TBO doesn't push this; Surely polls connection legs more often. One change, zero penalty, proved 14 of 14, against ₹92,990 to cancel and refund." **Apply fix.**
5. Under *Waiting on the traveller*: **Upgrade on offer**, a 5★ Paris hotel pushing unsold rooms since March. Say: "The same search that re-priced their room found it, so it cost no extra call. TBO sells premium supply, the agent earns a markup, and the family gets a better hotel, if they want it."
6. **Open the traveller app** (a phone-sized page). **For you to decide** → **Upgrade**. Then **Day by day** (the new flight time is flagged), **Things to do in your free time** → **Book** one, and **Ask about your booking**: "Can I still cancel?" Say: "Answered from the booking record, never invented. A restaurant question goes to the agent."
7. **Traveller asks for a change:** one more night in PAR → **Price it**. Say: "Before anyone says yes, the real cost, proved." Dismiss.
8. **Fast-forward** to June: the hotel that fails to reconfirm a week before arrival (**Apply fix**). Free-cancellation deadlines are kept automatically when nothing on the trip is at risk (a platform rule); otherwise they come to the agent.
9. Scroll to the foot: **Platform rules** (set by TBO, not by each agent), **What watching costs** and **At scale** (60 trips, from `eval/reports/watch_sim.json`).
