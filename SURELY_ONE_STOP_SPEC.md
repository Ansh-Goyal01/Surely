# Surely One-Stop Spec: Phase 7 (for Claude Code)

> Read this together with `SURELY_PROMPT.md` and `SURELY_UI_ADDENDUM.md`. Where this file conflicts with them on product scope, this file wins. Honesty rules, the independent checker and the design system stay exactly as they are.

---

## 0. The problem, in boss's words

> "When I run this, only three pop-ups come up. No explanation, no proper planning. Nobody will ever plan a tour with an app like this. Make it a one-stop solution so people can plan their entire tour here and not have to Google anything else."

**The goal.** A traveller or travel agent opens Surely, has a natural conversation, and leaves with everything they need:
- a complete, verified, day-by-day trip;
- a full cost and payment plan;
- everything they need to know before going;
- bookings, documents, and a way to share it all;
- a companion that watches the trip while they travel.

Every fact is either checked by the solver or comes from a named source.

The problem statement asks for exactly this: a consultant that covers *"the entire travel lifecycle: from inspiration and planning to booking, trip management, and post-booking support."*

**What Surely must not become:** another chatbot that writes a pretty itinerary. The verified core (solver, checker, proof cards, repair) stays the spine. Every new feature is built on top of it and shows its proof.

---

## 1. Fix first: what is wrong on the current Copilot screen

| # | Problem seen | Fix |
|---|---|---|
| F1 | The "Try" chip says "swap Vienna for Florence" but the trip has no Vienna | Suggestions must be generated from the current trip (cities actually in it) |
| F2 | Follow-ups offer to **drop cities the user asked for** ("skip BCN?") | Never suggest removing a must-visit city unless the trip is impossible otherwise. Ask about dates, budget, pace and hotel style instead |
| F3 | Airport codes (BCN, PAR) and jargon ("±0 days", "adult(s)", "time-limited solve") | Use plain language: city names, "2 adults", "fixed dates", "about ₹10,000 less" |
| F4 | All three options have the same route and nearly the same price | Enforce diversity: each option must differ meaningfully (route order or city mix, hotel tier or area, pace). Each option says how it differs from the others |
| F5 | No explanation of why an option is good | Every option gets "Why this works for you", three points grounded in data |
| F6 | The output stops at three cards | The cards are the entry point to a full trip workspace (section 3) |
| F7 | "Read by mock" in the demo | The demo uses the real LLM (Gemini Flash through the existing provider), with the scripted mock as an automatic offline fallback |
| F8 | The Update button looks disabled while text is present | Fix the button states: disabled only when the input is empty or a request is running; show a spinner and progress text while working |
| F9 | Planning takes about 10 s with no feedback | Stream progress ("Checking 1,240 flight combinations… 3 valid trips found") and keep optimising toward the latency targets |

---

## 2. The product model: one trip, six stages

```
Discover → Shape → Compare → Plan day by day → Book → Travel
   (all stages share one Trip Workspace, which updates live as you talk)
```

**Layout of `/app`:**
- **Left (about 38%):** the conversation with Surely.
- **Right (about 62%):** the Trip Workspace, which updates live with every message.
- On mobile, the two become tabs.

**Workspace tabs:** Overview · Day by day · Map · Costs · Before you go · Bookings & documents · Live trip · Share.

**Two modes, toggled in the header:**
- **Traveller mode:** plain, warm language.
- **Agent mode:** adds markup, commission, client notes and branded quotes. TBO's real customers are travel agents, so this mode is how Surely sells to TBO.

---

## 3. Feature spec, by workspace area

### 3.1 Conversation (left pane)

- A **real conversational agent.** The LLM can call Surely tools: `plan_trip`, `refine_trip`, `explain_option`, `get_facts`, `estimate_costs`, `hold_trip`, `book_trip`, `propose_repair`, `get_booking`.
- **The LLM never states a number, time, price, rule or fact that didn't come from a tool result or the curated facts store.** If it lacks the information, it says so.
- **Follow-up questions:**
  - at most 2 at a time, only when the answer changes the trip;
  - each shows its effect ("Flexible by 2 days? Flights on 12 Jun are about ₹18,000 cheaper.");
  - quick-reply chips for the likely answers.
- **Understands edits in plain language,** for example:
  - "make day 4 lighter";
  - "add a cooking class in Florence";
  - "hotel near the station in Rome";
  - "we're vegetarian";
  - "one of us uses a wheelchair";
  - "can we see the Eiffel Tower at night".
  
  Each edit is a minimal-change re-solve. The reply shows a diff (what was kept, what changed, the cost difference) and asks for confirmation before applying.
- **Answers travel questions** from the facts store ("Do I need a visa?", "What's the weather in Rome on 14 June?", "Is the Vatican open on Sunday?"), with a source chip on every answer.
- **Remembers the trip:** the conversation and workspace are saved locally and restored on reload.

### 3.2 Discover (when the user doesn't know where to go)

- Input like "10 days in Europe in June, food and history, ₹4 lakh for two".
- Output: 3–5 **trip ideas** (city combinations), each with:
  - why it fits (interests, weather on those dates, events, travel time between cities);
  - an indicative price from the solver;
  - one photo per city.
- Uses W2 (city list with bending photo) and SL1 (arc slider) from the UI addendum.
- Picking an idea moves on to Shape.

### 3.3 Shape: the Trip Brief card

- Always visible at the top of Overview, as editable chips:
  - travellers (adults, children with ages);
  - from;
  - dates (fixed or flexible);
  - cities (must-visit vs optional);
  - budget (total or per person, with a currency toggle);
  - pace (relaxed, balanced, packed);
  - hotel style (stars, area: central, quiet, near transport);
  - interests;
  - food needs (vegetarian, Jain, halal, allergies);
  - accessibility;
  - must-do experiences.
- Editing a chip triggers a re-solve with a diff, exactly like a chat edit.
- **"I assumed"** stays, but is written as editable chips, not a passive list.

### 3.4 Compare: three real options

- Three diverse options (F4), shown as the D1 unfold from the UI addendum, plus a **side-by-side comparison table** covering:
  - total and per-person cost;
  - route;
  - nights per city;
  - hotel tier and area;
  - number of early flights;
  - total travel hours;
  - walking per day;
  - free-cancellation coverage and deadlines;
  - checks passed (12/12).
- **"Why this works for you":** three points grounded in data. For example: "4 food experiences match your interests"; "₹46,000 under budget"; "every hotel is free to cancel until 28 May".
- **"What you give up":** one honest line per option.

### 3.5 Day by day: the heart of the product

A **day-planner layer** sits on top of the solver output. It schedules each day:
- morning, afternoon and evening blocks;
- flights (with layovers and terminals), transfers, hotel check-in and check-out;
- activities with their opening hours, duration and whether booking is needed;
- meal suggestions near that part of the day (from the facts store, respecting food needs);
- free time.

Travel time between stops is estimated from coordinates: walking at 4.5 km/h, or transit with a factor, recorded in ASSUMPTIONS.md. The result must pass checker rule H4 (opening hours, no overlaps). It respects pace: relaxed means at most 2 activities a day plus a free afternoon.

**Each day shows:**
- a timeline;
- a mini map of that day's stops;
- the weather normal for that date and city;
- the day's cost;
- 1–2 practical tips (curated);
- "Booked" or "Book ahead" badges.

**Direct editing:**
- drag to reorder (re-validated live);
- swap an activity (with alternatives offered);
- lock an item;
- add a rest day.

Every change goes through the solver and checker. Invalid edits are refused with the reason ("The Uffizi is closed on Mondays").

### 3.6 Map

- A route map of the whole trip: flight arcs between cities, train lines, hotel pins, activity pins numbered by day.
- **Works offline:**
  - MapLibre GL (BSD) with a locally bundled base map built from Natural Earth (public domain) data for country outlines;
  - city detail layers built at build time from OpenStreetMap extracts for the demo cities (ODbL; attribute in the UI and LICENSES.md);
  - if city tiles are too heavy, fall back to a styled schematic map of the stops.

### 3.7 Costs and the money calendar

**Breakdown** (per item, per city, per person, per day):
- **exact** (from inventory): flights, hotels, transfers, activities;
- **estimated** (curated per city, labelled with source): food by style, local transport, visa fees, insurance, SIM or eSIM, tips.

Show the total against the budget. Currency toggle using cached reference rates, with the date shown.

**Money calendar:** a timeline of every free-cancellation deadline and payment due date ("Cancel Hotel Roma by 28 May to avoid losing ₹21,400"), plus a "maximum money at risk" line over time. This uses Surely's existing cancellation-deadline knowledge and is unique to us.

### 3.8 Before you go (the "no Googling" pack)

Per destination country, from a **curated facts store** (`facts/`, JSON):
- every entry has `source_url`, `source_name` and `last_checked`;
- **the LLM may rephrase these facts but never invent them.**

| Section | Contents |
|---|---|
| Entry and visa | For the traveller's passport (start with Indian passport holders: Schengen for France, Italy and Spain; UAE). Visa type, apply window, documents, fees, and a link to the official source. Clear note: "rules change; confirm on the official site" |
| Insurance | Requirements (for example, Schengen's travel medical insurance rule) |
| Weather and packing | Climate normals for the exact dates and cities, plus a packing list generated from weather, activities and dress codes (for example, covered shoulders at religious sites) |
| Money | Currency, card acceptance, ATMs, tipping norms |
| Connectivity and power | eSIM or SIM options, plug type and voltage |
| Getting around | Local transport passes and airport-to-centre options per city |
| Food | Vegetarian and Jain friendliness, local dishes to try, dietary phrases |
| Safety | Emergency numbers, common scams, areas to be careful in at night |
| Closures and events | Public holidays and events on the trip dates that change opening hours |
| Phrases | 10 useful phrases per language |

Data sources must be free and legally usable:
- climate normals from a free climate dataset;
- public holidays from an open holiday dataset;
- city guides from Wikivoyage (CC BY-SA, so attribute it);
- visa entries curated by hand from official government or embassy pages.

**Verify each source's licence before use and record it in LICENSES.md.** Cache everything at build time so the demo is offline.

### 3.9 Bookings and documents

- **Booking flow** (simulated, clearly labelled): review, then hold all items (a saga), then a payment step (mock), then confirm. Show the hold expiry time.
- **Wallet:** e-tickets, hotel vouchers, activity tickets, each as a downloadable PDF with a QR placeholder and booking reference.
- **Documents checklist:** passport validity (at least 3 months beyond departure from Schengen; curated fact with source), visa, insurance, bookings. Each item has a status.
- **Visa-support itinerary PDF:** a clean day-by-day itinerary with hotel and flight confirmations, formatted the way Schengen visa applications usually require. Labelled "supporting document; check your consulate's checklist". This is a high-value feature for Indian travellers.

### 3.10 Live trip (Trip Guardian)

- **Today view:** the next item, a countdown, the address with a map link, and the booking reference.
- **Alerts:** disruptions from the simulator, then a repair proposal with the diff, then approve, then the saga, then new vouchers. This is journey J3.
- **Ask about my booking:** answers grounded in the booking record (J5).
- Emergency contacts for the current city.

### 3.11 Share

- A read-only traveller trip page (local link).
- An itinerary PDF in the Surely design system.
- A calendar export (`.ics`) with every flight, check-in and activity.
- WhatsApp-ready message text.

**Agent mode adds:**
- markup (percentage or fixed) and service fee;
- a branded quote PDF with the agency's name and logo placeholder;
- a client approval link (simulated);
- commission visible only to the agent;
- client notes.

### 3.12 Evidence page, rebuilt for trust

**This trip's proof:** every check the trip passed, with real values, for example:
- "FCO→BCN lands 14:05; hotel check-in 15:00 ✓";
- "Budget ₹3,50,000; trip ₹2,62,810 ✓".

It also shows:
- price freshness ("re-validated 2 min ago");
- what is exact vs estimated;
- every source used, with links and last-checked dates.

**How Surely was tested,** in plain language plus downloadable reports:
- the breaking test (LLM-only vs Surely, with exact model names and honest caveats);
- the impact simulation (labelled simulated);
- measured latency;
- test counts.

**"Try to break it":** a box where a judge types an impossible request. Surely explains exactly why it can't be done and offers the smallest changes that would make it work.

---

## 4. Grounding rules (extend the honesty rules)

1. Bookable facts (prices, times, availability, cancellation rules) come only from the inventory and solver.
2. Real-world facts (visa, weather, tips, holidays) come only from `facts/`, with a source and last-checked date shown in the UI.
3. Estimates are always labelled "estimate" and state their basis.
4. The LLM writes prose only from tool results and facts. **Test it:** an automated test feeds the explainer a fact set and fails if the output contains a number or proper noun not present in the inputs.
5. Synthetic inventory and simulated bookings stay labelled as such.

---

## 5. Priorities and order of work

### P0: must exist for the demo video (target: 17 Nov, before the Round 1 deadline)

1. F1–F9 fixes.
2. The conversation plus Trip Workspace layout, with the real LLM and offline fallback.
3. The Trip Brief card.
4. Diverse options with the comparison table, "Why this works for you" and "What you give up".
5. Day by day with timelines, weather normals and tips.
6. Map (schematic is acceptable for P0).
7. Costs with exact and estimated items, plus the money calendar.
8. Before you go for France, Italy and Spain for Indian passport holders: visa, insurance, weather and packing, money, food, safety, closures.

### P1: target 10 Dec

1. Bookings flow, wallet, documents checklist, visa-support itinerary PDF.
2. Live trip view with the alert and repair flow wired into the workspace.
3. Share: PDF, `.ics`, WhatsApp text, traveller page.
4. Agent mode with markup and the quote PDF.
5. Evidence page rebuilt, including "Try to break it".
6. Discover mode.

### P2: if time allows

Real map tiles for cities, more countries in the facts store, a multi-currency budget, packing-list checkboxes.

**After each priority group:** run all tests, including J1–J5 and the new journeys below. Print the Phase Report and stop.

---

## 6. New demo journeys (automated end-to-end tests)

- **J6 Discover to plan:** "10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian" → 3 ideas → pick one → 3 options → open "Best experience" → day by day shows vegetarian meal suggestions and the Uffizi on an open day.
- **J7 Edit by chat:** "make day 4 lighter and add a cooking class in Florence" → diff → confirm → timeline updates → cost updates → checks still 12/12.
- **J8 No Googling:** "do we need a visa, and what should we pack?" → a sourced visa answer and a packing list from the facts store, each with a source chip.
- **J9 Agent quote:** switch to agent mode → add 8% markup → generate the branded quote PDF → the client view hides the commission.
- **J10 Money calendar:** the earliest cancellation deadline is shown correctly, and cancelling before it shows a penalty of ₹0.

---

## 7. Updated 3-minute demo script (for the video)

| Time | What to show |
|---|---|
| 0:00–0:15 | The `/story` hook: 97.9% → "Chatbots guess trips. Surely proves them." |
| 0:15–1:15 | Chat: the J6 request. The workspace fills live: brief, 3 options with "why", then open one, then day by day, map and costs |
| 1:15–1:45 | Edit by chat (J7): diff, confirm, still 12/12 checks |
| 1:45–2:05 | "Do we need a visa?" gets a sourced answer, then the packing list, then the visa-support PDF |
| 2:05–2:35 | Live trip: "Paris closed 15–17 Jun" alert, repair diff ("kept 3 non-refundable nights"), approve, new vouchers |
| 2:35–2:50 | Agent mode: markup and the branded quote PDF |
| 2:50–3:00 | Claude calling Surely through MCP, then the close |

---

## 8. Paste this into Claude Code to start

```
Read SURELY_ONE_STOP_SPEC.md completely, together with SURELY_PROMPT.md, SURELY_UI_ADDENDUM.md and CLAUDE.md.
This is Phase 7: turning the Copilot into a one-stop trip planning product. The verified core (solver, checker, proof cards, repair) stays the spine. Every new feature builds on it.

1. Summarise the plan back to me in 15 lines, list any conflicts with the existing code or spec, and propose the data sources for the facts store, with their licences.
2. Then do P0 only, in the order listed in section 5. Plan first, show me the plan, then build.
3. Show me after each P0 item, with how to view it, before moving to the next.
4. Keep every honesty and grounding rule. No invented facts, no hand-typed numbers.
5. Keep memory use low: run only one dev server at a time, and don't run the LLM baseline while building.
Stop after P0 with the Phase Report.
```
