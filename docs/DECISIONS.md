# Decisions

Format: ID, decision, reason. Deviations from `SURELY_PROMPT.md` / `SURELY_UI_ADDENDUM.md` are marked **DEVIATION**.

## D-001 Architecture (from the master prompt)
Go gateway (REST, SSE, MCP, sagas, LLM client) -> Python solver service (OR-Tools CP-SAT, checker, repair) -> `InventoryProvider` (`SyntheticProvider` default, `TBOProvider` stub). React + TypeScript + Vite UI. The organisers recommend Go, so Go owns the gateway and MCP server.

## D-002 Solver language: Python
OR-Tools' Go wrapper needs cgo and native C++ libraries, which is fragile on Windows. The solver is a Python FastAPI service on `ortools` 9.15.x. The Go wrapper is tried only if boss asks, and abandoned if it does not build cleanly in one hour.

## D-003 Python 3.12 via uv
The machine has Python 3.12.10 (default) and 3.14.2 (`py`). The solver is pinned to `>=3.12,<3.13` so OR-Tools wheels are certain to exist. uv manages the venv and a workspace (`solver`, `inventory`).

## D-004 Ports
Gateway 8080, solver 8001, web 5173. The web dev server proxies `/api` to the gateway, so the browser never talks to the solver directly.

## D-005 Python package split (structural checker independence)
`solver/` contains three top-level packages: `surely_models` (shared data types only), `surely_solver` (planner, repair, FastAPI app) and `surely_checker` (H1-H12). The checker may import `surely_models` but never `surely_solver`. A Phase 1 test enforces this. Reason: honesty rule 4, "0 invalid plans" is meaningless if the checker shares constraint code with the solver.

## D-006 Gateway uses the standard library only in Phase 0
No Go dependencies until Phase 4. The MCP Go SDK (`modelcontextprotocol/go-sdk`, v1.8.0 at time of writing) reports licence `NOASSERTION` on GitHub. Its LICENSE file must be read and recorded here before it is adopted. Its API is read from the repo docs at that point, never guessed.

## D-007 Agent skills are not committed
`.agents/` and `.claude/skills/` are symlinks (they break on Windows clones without Developer Mode). `skills-lock.json` is committed as the manifest. Restore with `npx skills experimental_install`. The GSAP skills (greensock/gsap-skills, MIT) were installed with boss's agreement.

## D-008 DEVIATION: hardcoded evidence numbers
The addendum hardcodes `97.9` (preloader) and `0.6% -> 44.4% -> 97.9%` (`/story` evidence strip). That conflicts with honesty rule 1. Resolution:
- numbers that are ours (preloader counter, validity rate, GTV retained) are read from `eval/reports/*.json`, with a labelled placeholder until Phase 2 produces them;
- literature figures (0.6% GPT-4 on TravelPlanner, 44.4% ATLAS on the TravelPlanner validation set at ICLR 2026, 97.9% OpenSymbolicAI self-reported, 93.9% / 97.0% LLM + SMT solver; verified 8 Nov 2026) live in `docs/CITATIONS.md`, are shown as "published, not ours", and are never shown as Surely's own measurement.
The preloader caption is reworded to describe our measured result.

## D-009 DEVIATION: currency
The addendum's disruption scene shows `+EUR 109` while the rest of the UI is in rupees. One display currency per scenario, taken from the report that produced it.

## D-010 DEVIATION: schema freeze order
The prompt freezes TripSpec, Itinerary, ProofCard and RepairProposal after Phase 1, but RepairProposal is built in Phase 3. RepairProposal is drafted in Phase 1 and frozen after Phase 3. The other three freeze after Phase 1.

## D-011 DEVIATION: extra UI dependencies (Phase 5)
The addendum's stack table omits two libraries its builds need: `html2canvas` (MIT, R1 DOM-to-canvas snapshot) and `d3-contour` (ISC, BG static fallback). Both are commercial-use friendly; add them to LICENSES.md when installed.

## D-012 DEVIATION: fidelity recordings stay local
`docs/media/fidelity/` embeds the Animmaster preview videos side by side with ours. Redistributing them in a public repo is not licensed, so that folder is gitignored.

## D-013 Fonts
Archivo's width axis (62-125) ships only in the `wdth` variant of `@fontsource-variable/archivo`; the default import is weight-only. Phase 0 installs the package and verifies the exact CSS path. OCR-B (`jaycee723/ocr-b`, OFL-1.1) is added in Phase 5 with a credit in LICENSES.md.

## D-014 Baseline LLM for the breaking test (open)
Phase 2 needs a real model API key for the LLM-only baseline. That is a paid service, so boss chooses the provider and model before Phase 2 starts. The `mock` provider is for the demo only and is never used as the baseline.

## D-015 DEVIATION: Windows only
Boss asked for a Windows-only build after a Linux install left his laptop unbootable. Every script is PowerShell (`scripts\*.ps1`); no bash scripts are added, no WSL, no Docker requirement. The spec's "Linux/macOS" done-criterion and "bash + PowerShell" rule are dropped. `scripts/dev.sh` from Phase 0 was removed on boss's instruction (2026-11-08), along with the `*.sh` line in `.gitattributes`. Nothing is installed system-wide: dependencies live in `.venv`, `web/node_modules` and the Go module cache.

## D-016 DEVIATION: repair assertion in the Phase 3 gate test
`test_paris_closed_keeps_every_non_refundable_stay_elsewhere` asserted that Surely changes no more items than a naive re-plan. The repair objective trades changes against penalties, cost and utility, and the naive baseline is a time-limited solve whose change count varies between runs (observed 4 to 6), so the assertion compared against noise. It now asserts what the objective minimises: penalties paid no higher than the naive re-plan's. Change counts are reported, not asserted.

## D-017 DEVIATION: impact-sim policies
"Manual rebook" is the naive from-scratch re-plan result (generous to the baseline: it assumes the advisor finds the optimal unconstrained plan and pays the penalties that implies) plus an assumed 45 minutes of handling (A-IMP-2). Retained value is capped at each trip's original booked value (A-IMP-3).

## D-018 DEVIATION: "a simulated quarter" is one month
The synthetic inventory covers June 2027 only (flights 1 to 30 June). The impact simulation therefore books 499 trips departing 6 to 16 June 2027 and detects the disruption on 10 June. A quarter-long simulation needs a larger inventory; that is a generator change, not done here. One of the 500 generated trips had no valid plan and is excluded (the report says 499).

## D-019 DEVIATION: journey J2 uses Florence, not Amsterdam
The spec's J2 ("swap Barcelona for Amsterdam and add a cooking class") has no valid trip in the synthetic inventory: cooking classes exist only in Barcelona, Bali, Florence and Kyoto. The solver proves this and returns ranked relaxations, which `eval/tests/test_journeys.py` asserts. The demo script uses "swap Barcelona for Florence". The inventory fixture was not edited: that would invalidate the seeded breaking-test report.

## D-020 DEVIATION: story page simplifications (superseded by D-023)
- **W1 liquid wordmark** uses the SVG-filter fallback (feTurbulence + feDisplacementMap driven by pointer speed), not the WebGL shader. W2 (list with bending image plane) is not built; `/app` has no destination list yet.
- **BG contours** are a 2D-canvas noise render, not a fragment shader.
- **H1 preloader** counts a number then resolves "Surely"; the tiny-image growth and the hand-off into H2 are replaced by a slide-up reveal.
- **R1** has no edge-warp shader (static fallback). **D1** in `/story` shows live solver output via the real `Options` component; **SL1** moves by drag, arrows or buttons (no ring-to-arc morph).
- **Photos** are labelled placeholders (`Photo` in `web/src/story/media.tsx`). Real Unsplash images need boss's go-ahead and a record of each source here.
- No side-by-side fidelity recordings (`docs/media/fidelity/`) and no Lighthouse run were produced; those acceptance checks are open.

## D-021 Probe and Q&A fixes found by the journeys
- `relax.probe` reported every relaxation as infeasible because it gave each solve 0.5 s with presolve on, and treated "nothing found in time" as "infeasible". It now uses the planner's fast settings, runs variants concurrently (about 9 s for a 4-city request) and reports only found or proven-infeasible variants. Savings are indicative: the time-limited "cheapest" is not proven optimal, so a relaxed variant can cost more than the base.
- `qa.Ask` routed any question containing "hotel" to the hotel list, so "what is the wifi password at the hotel?" got a true but irrelevant answer. Details a booking never stores now answer "not in the booking record".
- The UI shows "N proven options" from the data: the planner offers up to 3 diverse options and merges modes that converge on one itinerary.

## D-022 MCP verification
The MCP server is verified by `eval/mcp_session/record.py`, a minimal client over stdio that records a real session (plan, repair, and apply_repair refused without a token) into `eval/reports/mcp_session.json`, which `/story` replays. It has not been exercised from Claude Desktop or Claude Code themselves; `docs/MCP.md` has the configuration to try.

## D-023 `/story` is the approved handoff design (replaces D-020)
Boss approved a redesign, delivered as `handoff/surely-story/` (`story.html`, `sky.js`, `HANDOFF.md`, photos; the folder is gitignored). `/story` is now a port of it; the old scenes (`hero.tsx`, `scenes*.tsx`, `media.tsx`) and the `three` and `simplex-noise` dependencies are gone.
- **Design system.** `/story` uses the handoff's palette (night, wine, marigold, haze) and Archivo + Newsreader, not the cream/burgundy/rose + OCR-B of CLAUDE.md. `/app` keeps the original system unchanged. All story styles are scoped under `.story` (or classes set only while `/story` is mounted), with a small reset for `/app` classes that share a name (`.btn`, `.board`, `.flap`, `.proof`, `.stamp`, ...); `/app` was checked pixel-identical before and after visiting `/story`.
- **Figures are fixed copy, guarded by a test.** The handoff requires the copy word for word, so the Surely figures (96%, 100%, 99% and 59 trips at handoff; 98%, 100%, 98.5% and 58 trips since D-025) are text, not fetched. `web/src/story/story.test.ts` reads `eval/reports/*.json` and fails if any of them, the "baseline has not been run" sentence, or any line of the replayed MCP console drifts from the reports. This keeps rule 1 (and D-008) enforced without runtime fetching.
- **Library versions.** The handoff pins `gsap@3.13.0` and `lenis@1.3.26`; the repo keeps 3.15.1 and 1.3.27 because `/app` already uses GSAP (Flip) and must not change. Every API the page uses exists in both.
- **Fonts** come from `@fontsource-variable/archivo/wdth.css` (width 62-125) and `@fontsource-variable/newsreader` (opsz, italic), bundled locally so the demo works offline instead of loading Google Fonts.
- **Kept from the reference on purpose:** the faint clipped-shadow box behind "Every trip," at the end of the hero, "Rome, 3 nights" / "Amsterdam, 2 nights" running into the date column of their tickets at 1440 px, and the board's Status column needing a sideways swipe at 390 px.
- **Fixed relative to the reference:** on phones the reference widens the layout viewport to 442 px after its loader (GSAP's scaled "Refused" stamps overflow and `body{overflow-x:hidden}` alone does not stop it); the port clips with `overflow-x: clip` on `html` and `body`, so the page stays at device width (`scrollWidth === innerWidth`). `viewport-fit=cover` is set only while `/story` is mounted.
- **Additions:** `?demo=safe` takes the reduced-motion path and uses the static sky images instead of WebGL. The sky's `destroy()` releases the GL context only once the canvas has left the page (React StrictMode remounts in development would otherwise kill the context).
- **Links:** every `data-copilot` button is a router link to `/app`; the destination cards keep the reference's `#copilot` target, which scrolls to the finale.
- **Verified** against screenshots of `story.html` at 1440x900 and 390x844 at matching scroll positions: identical section offsets and page height, and pixel differences only where the live sky, the drifting cloud shade, grain or the random ticket tilts animate.

## D-024 Plan and repair latency work (profiled first)
Profiled with `eval/perf` (stage timings from `surely_solver.profiling`; report `eval/reports/perf.md`, before and after on the same 50 plan requests and 24 fixed repair bookings). What the profile showed and what changed:
- **Repair spent its time on a structurally impossible first step.** With every penalised item locked, the lock-first solve was proven infeasible in about 0.03 s for every city closure, because the booked flight *out of* the closed city was locked though nobody can board it; every repair then fell to the slowest step (whole trip, nothing locked, 3x time limit). Items tied to an affected stay (its arrival and departure flights and its activities) are no longer locked. Then, smallest problem first: re-solve only the affected window (the affected dates plus a day each side; every other day keeps its booking, with variables created only for booked items and fixed in the model's domains), then the whole trip. The booking is passed as a complete solution hint. Result: time to proposal median 3.63 s to 0.78 s, with fewer changed items and lower penalties on the same bookings.
- **Plan tail came from escalations.** The cheapest attempts now run first on a pruned candidate set (top-K: the 2 cheapest flights per route and day, 3 hotels per city, 4 activities per city, required ones always kept), then on the full set. A pruned model is a subset of the full one, so its plans are real (and every plan still passes the independent checker), but "no valid trip" is only ever concluded from the full model. Escalations fell from 12 to 7 of 50; median 2.08 s to 1.79 s, p95 14.5 s to 9.3 s. Two of the hardest requests got about 3 s slower (the extra pruned step before the full escalation).
- **Workers** use every logical CPU for the anchor solve and half each for the two alternatives running side by side; a repair takes all but two, which go to the naive re-plan used only for the comparison (its time limit is unchanged so that baseline is not weakened). CP-SAT returns the best plan found when the time limit ends.
- **Inventory**: loading and indexing take about 0.2 s once per process and nothing per request; a repair's disrupted inventory is now cached per disruption and reuses the parent's time-zone conversions (0.15 s to about 0).
- **Warm service**: the solver now loads the engine and runs one small solve at startup (`SOLVER_WARMUP=0` turns it off). Measured gain on the first request is small (about 0.1 s): most of a cold start is Python imports before the port opens.
- **Measurement corrections:** a fresh Python HTTP client costs about 0.8 s per call on this machine, so the profiler uses one kept-alive client (the Go gateway already reuses connections). Measured that way, mock-LLM intake is about 5 ms. With the free-tier Gemini key, intake failed 3 of 3 at the gateway's 60 s timeout (Google returned 503 overloads and 14 to 150 s latencies in direct tests); a real deployment needs a paid key or a faster model, and probably a retry on 503.
- **Re-run afterwards:** the breaking-test and impact-sim reports were re-run on this code in D-025.

## D-025 Reports re-run after D-024; the Gemini baseline is partial
- **Breaking test.** The saved report gives Surely 41 valid plans, 8 correct "no valid trip" answers, 0 invalid, 1 no answer (98%); latency median 1.86 s, p95 17.53 s. The same code gave 50 of 50 in the two other complete runs today (logs in `.run/`, not saved as reports). The difference is R34 (tier T3): 18.5 s and valid in one run, out of time at 26.5 s in the saved one, on a run where every T3 request took about twice as long. The saved run is reported, not the best one; CP-SAT is time-limited, so a request near the limit can return no answer when the machine is busy. `/story` shows 98%.
- **Gemini baseline stopped by quota.** The free-tier key allows 20 `gemini-flash-latest` requests per day per model (Google's 429 says so; Pro models have 0). Earlier attempts used them up after 6 of 50 requests, and the rest need at least 44 more calls, up to 176 with self-corrections. The runner now re-scores saved transcripts offline (`--surely-only` with `LLM_MODEL` set) and reports them as `llm_partial`: 6 of 50, all tier T1 (the easiest), all valid. They are kept out of the systems table and chart, and no comparison is claimed. A full run needs a paid key or several days of free quota: `$env:LLM_PROVIDER='openai'; $env:LLM_MODEL='gemini-flash-latest'; uv run --package surely-eval python -m breaking_test.run --resume` (resume re-scores the saved answers without calling the model again).
- **Impact simulation.** 58 of 499 trips affected (59 before: the book is planned with time-limited solves, so a few trips change). Surely kept 58 of 58 and 98.5% of booked value; the assumed manual re-plan rose from 88.1% / 83.1% to 96.6% / 95.4%, most likely because it uses the faster planner from D-024 within the same time limit. The baseline doing better is reported as is (rule 7). Repair proposal on this book: median 1.08 s, p95 1.80 s, so the 1 s target is narrowly missed here, while `perf.md` measured 0.78 s median on its 24 fixed bookings. The two measure different bookings, and the gap has not been profiled.
- **Gateway LLM retry.** The gateway's LLM client now retries 429 and 5xx twice (1 s, then 2 s backoff, same request body, stops when the caller's context ends). It does not retry other 4xx. It helps with 503 overloads; it cannot help with an exhausted daily quota.
- **`/story` copy** follows the reports: 98%, 100%, 98.5%, 58 trips, and "has not been run in full (6 of 50 requests before a free-tier limit)". The guard test compares exact values, not rounded ones, because `Math.round(98.5)` would have shown 99%. The Evidence panel in `/app` now derives "target met / met at the median / not met" from the report instead of fixed text.

## D-026 Lighthouse, polish, and a baseline that advances one free-tier day at a time
- **How measured.** Production build (`vite build` + `vite preview` on 4173, the gateway and solver live). Accessibility, best practices and SEO come from the Lighthouse audit in Chrome DevTools. Performance comes from the Lighthouse 12 CLI (`npx lighthouse@12`, Apache-2.0, run with npx and not added to the project), median of 3 runs, before (commit 33b6610 built separately) and after. Single runs on this laptop swing by up to 25 points, so only medians are quoted. The reports are in `.run/lighthouse/` (gitignored, not product figures).
- **Accessibility, best practices, SEO: 100 / 100 / 100** on `/app`, and on `/story` once scrolled. At first paint `/story` scores 97 on accessibility. The lede's words start at 16% opacity and are lit by scrolling (they are fully opaque with reduced motion, and screen readers ignore opacity). That is the approved design, so it is left as is. Fixed: the scrollable destination strip got `role="region"` and the MCP console `role="log"` (an `aria-label` was not allowed on them without a role); the brand link's accessible name now contains its visible text; added a meta description, `robots.txt`, `llms.txt` (lists only the MCP tools that exist) and a favicon. `ai-catalog.json` is not added: its schema is an agent-discovery spec we have not verified, so it is not guessed.
- **Performance, median of 3 (before -> after).** `/story` desktop 54 -> 64 (LCP 1.9 -> 0.7 s, speed index 3.5 -> 2.3 s); `/story` mobile 39 -> 35, within noise (about 3 to 4 s of blocking time under Lighthouse's 4x CPU throttle); `/app` desktop 99 -> 99; `/app` mobile 79 -> 69, also noise (its code did not change; runs 60/79/80 against 65/77/69). Changes: the photos are re-encoded from the handoff originals at 1400 px, JPEG quality 78 (`scripts\optimize-images.ps1`; 4.0 MB -> 1.8 MB; on screen they are at most about 700 CSS px wide). The WebGL sky now takes its size from its `ResizeObserver` instead of `getBoundingClientRect()`, which removes a 0.2 s forced layout at start. What remains on mobile `/story` is the design's own main-thread work: the live WebGL sky, three pinned GSAP scenes and a large DOM. A static sky on phones (the `?demo=safe` path) is the biggest lever left; it changes how the approved design looks on mobile, so it is left for boss to decide.
- **`/app` polish (found by screenshots at 1440 and 390 px).** The departure board drew letters over thin empty boxes; the tiles are now proper split-flaps. It also said BOOKED for a quote: it now shows the booking's status (QUOTED, HELD, BOOKED), with a test. On a phone the board stretched the page to 518 px (a grid item's `min-width: auto`); it now scrolls inside its own box and the page stays at device width. Item labels read `DEL → ROM · 10 Jun, 12:35` instead of the API's ISO strings (display only; the API is unchanged). On phones, cancellation terms take a full row instead of squeezing the label. The nav's STORY link sits on the same baseline as the tab buttons, and those buttons got their keyboard focus ring back (`all: unset` had removed it). Example requests are shown in full. A short three-step guide fills the empty state. A saving is no longer printed twice in a question. The Evidence table shows a shared "not run" reason once. The header reserves the demo date's slot: a 390 px trace at 4x CPU shows CLS 0.00.
- **Free-tier baseline, one day at a time.** The Python LLM client now recognises a daily quota (`PerDay` in Google's 429, or a requested wait over 5 minutes) and raises `QuotaExhausted` instead of sleeping for hours. The runner then keeps every finished answer and writes the partial report. `--baseline-only` reuses Surely's saved results, so a daily run does not re-run Surely and change its saved figure. `scripts\baseline.ps1` wraps this; checked end to end today: it re-scored the 6 saved answers, hit the quota on R07, stopped in 5 s, and left Surely's results byte-identical. The `/story` sentence "6 of 50 requests" is guarded by its test, so it must be updated as the count grows.

## D-027: Phase 7 product layer sits beside the verified core (2026-11-09)
Frozen schemas (TripSpec, Itinerary, ProofCard, RepairProposal) and `planner.py` are unchanged, so the saved breaking-test and impact-sim reports still describe exactly the code that produced them. New concepts (Brief, DayPlan, costs, comparison, facts) live in `solver/surely_solver/product/`; diverse options reuse the planner's model builder with extra constraints (route no-good cuts, activity floor, per-day caps). Real attraction names are a DISPLAY layer over synthetic activity slots, used only when the real closing days fit inside the slot's synthetic closing days.

## D-028: Facts store built by evidence (2026-11-09)
`facts/build_facts.py` keeps a curated fact only if its evidence quote occurs in the downloaded source page. Climate (NASA POWER daily data 2015-2024), holidays (Nager.Date), rates (ECB) are computed, not typed. Where a source could not be read (France-Visas, Spain portal returned 403/404) the entry is a link only and says so. The EUR 30,000 minimum insurance cover is marked as not stated on the page read.

## D-029: The language model only translates (2026-11-09)
The gateway agent asks a model for an Intent JSON, validates it against the same schema the offline rules use, retries once, and falls back to the rules on any failure. A provider that returns 429 is paused for 15 minutes. `LLM_PROVIDER=mock` keeps everything offline even when keys exist. During development the Gemini free quota was not used, so the baseline can have it (AGENT_LLM_ORDER=groq).

## D-030: Quote privacy (2026-11-09)
The agent's markup is spread across the client's lines, and the client view, the client PDF and the shared JSON are built from a model that has no commission fields. Tests assert the words commission, markup and the net cost never appear in the client's JSON or PDF bytes.

## D-031: Day-plan edits are brief edits (2026-11-09)
Lock, swap and move one activity are not new solver features: each changes the Brief (a locked or swapped-in activity becomes a must-do, a swapped-out one goes to `avoid_activities` and is removed from the catalog the plan is solved against, a moved one is pinned to its day in `pin_days`) and goes through the same minimal-change re-solve, checker proof, diff and confirmation as every other edit. Frozen schemas are untouched. Day edits search unpruned with a ₹60,000 change penalty: with pruning, the solver dropped the current hotel as "dominated", so a one-activity swap quietly swapped a hotel too (found in the browser, fixed, covered by `test_a_swap_leaves_flights_and_hotels_alone`). Moving within a day (reordering) is not offered: the solver chooses the time slot, so a "move" always means another day. Dragging an activity onto another day card is the same move; the server refuses days it cannot take, in plain words.

## D-032: Map outlines from Natural Earth (2026-11-09)
The trip map draws country outlines from an unmodified copy of `world-atlas` 50m (Natural Earth, public domain; packaging ISC) in `web/public/data/`, decoded by a small tested function and fetched lazily from the app's own files, so it works offline. If the file cannot load the map falls back to the graticule. Not done: tiles, labels for countries, MapLibre (P2 stretch).

## D-033: Hosted on Vercel as one Python function (2026-12-10)
For a public link, the backend runs as one FastAPI app (`hosted/surely_hosted`): the solver app and the mock TBO platform are mounted in-process, and the Go gateway's booking layer (approvals, sagas, idempotency, vouchers, grounded answers) is ported to Python with the same routes and errors. One process keeps Trip Watch and the mock TBO platform on the same instance, which separate functions could not guarantee. Vercel Services route `/api/*` to it and everything else to the Vite build. The `api` service deploys from its own folder, so `api/_src` carries a copy of the packages, refreshed by `scripts/build_vercel_api.py` and checked by a test. Trade-offs: state is per instance and lost on a cold start; the MCP server and the Go gateway stay local-only. Docker was not used: the target is a free link anyone can open.

## D-034: Break a live booking, value calculator, TBO contract (2026-12-10)
Live trips lets a visitor inject a supplier failure (cancelled flight, connection-breaking retime, failed reconfirmation, hotel overbooking) into a real booking at the mock TBO platform; the engine then runs its normal status check on that item, so detection, repair, proof and platform rules are the unmodified path. The value calculator on How it works scales the 60-trip simulation's per-trip rates linearly by trip volume and average value; agent minutes per change is labelled as the visitor's estimate. `docs/TBO_INTEGRATION.md` and `contract.py` list each TBO method's sent and read fields, and a recording test fails on any field outside that list.

## D-035: World cities added after the original 13 (2026-12-10)
The inventory gains 15 world cities: the most visited cities of 2025 by international arrivals (Euromonitor: Bangkok, Hong Kong, London, Macau, Antalya, Kuala Lumpur; Istanbul, Dubai and Paris were already in) and cities Indian travellers book most (Tokyo, Seoul, Phuket, Maldives, New York, Sydney, Cape Town, Zurich, Santorini). They are generated from their own seeded stream after the original 13 and none is a hub, so every original flight, hotel, price and plan, and every reported figure, is unchanged; a test regenerates without them and compares. Every flight still lands the same local day, so New York, Sydney, Cape Town, Kyoto and Antalya are offered with the city they are usually combined with. Named attractions carry real positions for the map only; travel times between stops keep their earlier positions, so plans and proofs did not move. Climate facts for the new cities are not in the facts store (NASA POWER needs a rebuild with network), and the Before-you-go tab says so. Explore and Live trips use them: 37 Explore requests and six more Live trips demos, each covered by a test.

## D-036: A real map (2026-12-10)
The Map tab draws the trip with Leaflet on keyless street tiles (Esri World Street Map, falling back to OpenStreetMap's own; CARTO's now require a key) over the Natural Earth outlines already in the app. The outlines sit under the tiles, so the map still shows coastlines and borders offline. Hotels stay at approximate positions, marked as such, because the inventory is synthetic.

## D-037: Infeasible changes explain themselves and offer one-tap fixes (2026-12-10)
Changing dates, cities or travellers could end in "That change cannot be made without breaking a rule" with no way forward. Three fixes. A city may now hold more than five nights when the trip needs it (one city for seven nights used to be impossible). When no trip fits, `product/diagnose.py` names the reason from the inventory: dates past the 1 to 30 June 2027 window, a city with no same-day flight home or no same-day flight in, or cities with no flight between them. It returns fixes as Trip Brief patches ("Leave on 24 Jun", "Add London on the way home", "Raise the budget 25%"), shown as buttons; a fix is re-solved and proved like any other change. The chat also understands date ranges ("18 to 24 June"), "add a night", "one night less", "3 travellers", "cheaper", and says why a date outside June cannot be used.
