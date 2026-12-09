# Gateway API

REST and Server-Sent Events on `http://127.0.0.1:8080` (the web app reaches it through the Vite proxy at `/api`). MCP lives on the same process: see `docs/MCP.md`. All inventory, prices and bookings are **simulated**. Money is integer rupees; dates are ISO (`2027-06-10`).

Errors share one shape: `{"error": "<code>", "detail": "<message>"}`. Codes: `bad_request` 400, `approval_required` 403, `not_found` 404, `wrong_state` 409, `invalid_request` 422, `upstream_error` 502.

## Health and housekeeping
| Method | Path | Description |
|---|---|---|
| GET | `/healthz` | gateway liveness |
| GET | `/api/hello` | gateway status plus the solver's `/health`; 502 if the solver is unreachable |
| GET | `/api/meta` | `{today, llm, synthetic, note}`: the demo clock policies are evaluated against, the LLM provider in use |
| POST | `/api/demo/reset` | restore the seeded demo state (bookings, approvals, audit log) |
| GET | `/api/audit` | every step taken so far (saga steps, approvals, refusals) |
| GET | `/api/events` | the same audit log as Server-Sent Events (`event: ready`, then one `data:` line per entry) |
| GET | `/api/reports/{name}` | a saved evaluation report: `breaking_test.json`, `impact_sim.json`, `mcp_session.json` (and the `.md` / `.svg` files). 404 with a "run its eval script" message if not generated |

## Intake ("Compile")
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/intake` | `{text}` | `Draft`: `{fields, spec, understood[], assumptions[], missing[], errors[], ready, source}` |
| POST | `/api/intake/refine` | `{draft, text}` | the updated `Draft` ("swap Barcelona for Florence and add a cooking class") |
| POST | `/api/intake/questions` | `{draft}` | `{questions: [{id, text, relaxation, saving}]}`: relaxations probed with the real solver (several seconds); the saving is indicative |

The LLM only maps words to fields. Its reply is schema-validated, retried once with the error, and otherwise the draft asks the user to rephrase. `source` names the provider (`mock` offline).

## Planning
| Method | Path | Body | Returns |
|---|---|---|---|
| POST | `/api/plan` | `{spec}` | `{status: ok\|infeasible\|unknown, options[], relaxations[], timings, escalated, invalid, note, synthetic}`; each option is a stored, quoted booking with its itinerary and proof card (`checks_passed` / `checks_total`) |
| POST | `/api/check` | `{itinerary, spec}` | the independent checker's proof card |
| POST | `/api/recommend` | `{origin, interests, month, travellers, budget, nights, limit}` | ranked destinations with reasons |
| GET | `/api/cities` | | `[{code, name, country}]` |

`options` holds up to 3 diverse itineraries (cheapest, best_experience, most_flexible); modes that converge on one itinerary are merged. `infeasible` comes with measured `relaxations`.

## Bookings and actions
| Method | Path | Description |
|---|---|---|
| GET | `/api/trips`, `/api/trips/{id}` | bookings with items, statuses, cancellation policies and vouchers |
| POST | `/api/trips/{id}/ask` | `{question}` -> `{text, grounded, sources}`, answered only from the booking; "not in the booking record" otherwise |
| POST | `/api/trips/{id}/explain` | `{booking_ids?}` -> `{text}` comparing options in words |
| POST | `/api/approvals` | **the human step.** `{action, resource, approver}` -> `{approval_token, expires_at}`. Deliberately not an MCP tool |
| POST | `/api/trips/{id}/hold` | action `hold_trip`, resource = booking id |
| POST | `/api/trips/{id}/book` | action `book_trip`, resource = booking id; issues vouchers |
| POST | `/api/trips/{id}/cancel` | action `cancel_item`, resource = `booking:item`; body adds `item_id` |
| POST | `/api/disruptions` | `{trip_id, disruption}` -> `{proposal_id, status, alert, proposal, comparison, seconds}`. Read-only: nothing changes until the repair is applied |
| POST | `/api/repairs/{proposal_id}/apply` | action `apply_repair`, resource = proposal id |

Every action body is `{approval_token, idempotency_key}`. A token is valid for exactly one action on exactly one resource; a missing, expired or mismatched token is refused with `403 approval_required`. Actions run as sagas: any failing step compensates back to the last consistent state, and a repeated idempotency key never executes twice.

Disruption kinds: `city_closed {city, start, end}`, `flight_cancelled {flight_ids}`, `hotel_overbooked {hotel_ids}`, `supplier_failure {flight_ids, hotel_ids}`.

## Phase 7 workspace endpoints (all under `/api/ws/`, proxied to the solver service; money is integer INR, everything SIMULATED)
| Endpoint | Purpose |
|---|---|
| `POST /turn` | one conversational turn: a real model (if configured and healthy) proposes an Intent, otherwise the rule parser does; the solver executes it; the reply carries `agent.source` (`llm` or `rules`) and why |
| `POST /plan`, `POST /plan/stream` | three genuinely different options with a comparison; the stream (SSE) sends real progress counts, then the result |
| `POST /edit` | minimal-change re-solve of a changed brief, with a diff; nothing applies until the client confirms |
| `POST /day-edit` | lock, unlock, swap or move one activity (`{brief, itinerary, edit:{op, activity_id, to_activity_id?, to_date?}}`): same re-solve, checker proof and diff as `/edit`; a swap or move that breaks a rule is refused in plain words |
| `POST /alternatives` | `{brief, itinerary, activity_id}` -> what the activity could be swapped for (same city, not in the trip, not swapped out) and the days it could move to |
| `POST /followups` | at most two questions whose effect was measured by a solve |
| `POST /workspace` | day by day, costs, money calendar, before-you-go pack and map for one proved trip (the trip is re-checked first: 409 if it no longer passes) |
| `POST /register` | store proved trips as quoted bookings (each re-checked) so they can be held and booked |
| `POST /doc/itinerary`, `/doc/visa`, `/doc/wallet`, `/doc/quote` | PDFs |
| `POST /share/ics`, `/share/whatsapp`, `/quote` | calendar file, message text, agent quote (agent view and client view) |
| `POST /share`, `GET /shared/{token}`, `POST /shared/{token}/approve` | local read-only links and the simulated client approval |
| `GET /facts/sources` | every source with licence, date and how it was verified |

## Trip Watch (`/api/ws/watch/*`, served by the solver, forwarded by the gateway)

| Method | Path | What it does |
|---|---|---|
| GET | `/api/ws/watch/state` | Summary, platform rules, API-call meter, trips, all issues |
| POST | `/api/ws/watch/demo` | Reset, book the scripted demo trip through the mock TBO APIs |
| POST | `/api/ws/watch/book` | `{spec, itinerary, name, agent}`: book a proved itinerary through the TBO APIs and start watching it |
| POST | `/api/ws/watch/advance` | `{days, stop_on_action}`: move the simulated clock, running every check that falls due |
| GET | `/api/ws/watch/trips/{id}` | The trip: items with TBO references, ledger, timeline, traveller messages, issues |
| POST | `/api/ws/watch/issues/{id}/approve` | `{by: agent \| traveller}`: carry out the fix through the TBO APIs (book new first, then cancel) |
| POST | `/api/ws/watch/issues/{id}/dismiss` | Dismiss an issue |
| POST | `/api/ws/watch/trips/{id}/change` | `{kind: extend_city \| shorten_city \| shift_dates, city, days}`: a priced, proved change request |
| GET/PUT | `/api/ws/watch/rules` | Platform rules |
| POST | `/api/ws/watch/agency` | `{trips}`: plan and book an agency's book of trips (with unscripted supplier events) at the simulated date |
| GET | `/api/ws/watch/traveller/{id}` | Traveller app view: live day-by-day plan, next up, the traveller's decisions, credits, messages |
| GET | `/api/ws/watch/trips/{id}/suggestions` | Activities that fit the traveller's free time, each checked against the whole plan |
| POST | `/api/ws/watch/trips/{id}/activities` | `{activity_id, day, start}`: book a suggestion through the Sightseeing API |
| POST | `/api/ws/watch/trips/{id}/ask` | `{question}`: answered from the booking record, otherwise passed to the agent |

Issue kinds: `price_drop`, `upgrade_offer`, `schedule_change`, `connection_broken`, `flight_cancelled`,
`supplier_cancelled`, `reconfirmation_failed`, `deadline`, `change_request`. Each issue says who decides it
(`needs`: `agent` or `traveller`).

Errors: 404 for an unknown trip or issue, 409 when an action cannot be carried out (issue already decided, the lower price is gone, the supplier refused).
