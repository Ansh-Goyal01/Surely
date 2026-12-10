# Licences

Commercial-use-friendly licences only. Add a row whenever a dependency, font or media asset is added.

| Component | Licence | Used for | Phase |
|---|---|---|---|
| Go standard library | BSD-3-Clause | gateway | 0 |
| FastAPI | MIT | solver HTTP app | 0 |
| uvicorn | BSD-3-Clause | ASGI server | 0 |
| Google OR-Tools | Apache-2.0 | CP-SAT solver | 0 |
| pytest | MIT | tests | 0 |
| Hypothesis | MPL-2.0 | property tests | 0 |
| React, React DOM | MIT | web UI | 0 |
| Vite | MIT | web build | 0 |
| TypeScript | Apache-2.0 | web | 0 |
| Archivo (`@fontsource-variable/archivo`) | OFL-1.1 | UI type | 0 |

## Added in Phases 4 and 5
| Component | Licence | Used for |
|---|---|---|
| `modelcontextprotocol/go-sdk` v1.8.0 | MIT, transitioning to Apache-2.0 (its LICENSE file says new code is Apache-2.0, older contributions remain MIT; documentation CC-BY-4.0) | MCP server (both commercial-use friendly) |
| OCR-B (`jaycee723/ocr-b`, copyright 2019 Raisty, Reserved Font Name "OCR-B") | OFL-1.1; the licence text ships at `web/public/fonts/OCR-B-LICENSE.md` | codes and proof cards |
| `gsap` 3.15.1, `@gsap/react` 2.1.2 (ScrollTrigger, SplitText, DrawSVG, MotionPath, Flip, Draggable, Inertia, ScrambleText, CustomEase) | GreenSock "Standard no charge" licence: free including commercial use; not an OSI open-source licence | every timeline and scroll scene |
| `lenis` 1.3.27 | MIT | smooth scroll on `/story` |
| `react-router-dom` 7.18.5 | MIT | `/story` and `/app` routes |
| Newsreader (`@fontsource-variable/newsreader` 5.3.0, Production Type) | OFL-1.1 | `/story` body text (D-023) |
| EB Garamond (`@fontsource-variable/eb-garamond` 5.3.1, Georg Duffner and Octavio Pardo) | OFL-1.1 | display type: names, dates and money (travel-desk design) |
| Jost (`@fontsource-variable/jost` 5.3.1, indestructible type*) | OFL-1.1 | UI and reading type (travel-desk design) |
| Courier Prime (`@fontsource/courier-prime` 5.3.1, Quote-Unquote Apps) | OFL-1.1 | the recorded MCP session on the landing page |
| React Bits components (DavidHDev/react-bits, copied into `web/src/vendor/reactbits/`): GooeyNav, SplitText, BlurText, ShinyText, CountUp, Grainient, Aurora, GradientWaves, Stack, AnimatedList, ElectricBorder, PixelCard, FlowingMenu, CardSwap | MIT with Commons Clause (licence text in `web/src/vendor/reactbits/LICENSE.md`): free to use in a product, not to resell the components themselves. Their sample images and the Hugeicons icon dependency were removed | the shell nav, view headers (Live trips uses GradientWaves), How it works, Explore and the planner's option deck |
| `motion` 12.43.0 (formerly Framer Motion) | MIT | tab transitions, the How it works pipeline, React Bits components |
| `@gsap/react` 2.1.2 | MIT (GSAP and its SplitText plugin: GSAP's free standard licence) | React Bits SplitText |

`three` and `simplex-noise` were removed with the old story scenes (D-023). The `/story` sky is our own WebGL1 shader (`web/src/story/sky.ts`, from the team's handoff), not a library.
| `httpx` | BSD-3-Clause | eval journeys and impact sim |

## Not adopted
`html2canvas` and `d3-contour` (D-011) were never needed; the scenes that would have used them were replaced by the approved story design (D-023).

## Media
No third-party photographs are in the repository. The `/story` images in `web/public/images/surely/` (Amsterdam, Barcelona, Dubai, Florence, Istanbul, Kyoto, Paris, Rome, clouds at night, golden sky) were generated with Google Gemini by the team and are owned by the team; they came with the approved handoff (D-023). They are illustrations, not photographs of real bookings. If third-party photos are ever added, record each source URL and author here first.

No code was copied from animmasterlib.dev or any paid library; `/design-refs/` is gitignored and unused.

## Phase 7 additions
| Item | Licence | Use |
|---|---|---|
| ReportLab 5.1.0 | BSD-3-Clause | PDFs (itinerary, visa-support itinerary, wallet, quote) |
| Pillow 13, charset-normalizer | HPND, MIT | ReportLab dependencies |
| NASA POWER daily data | NASA data, public domain (cite NASA POWER) | climate in facts/climate.json |
| Nager.Date API | MIT (software), open data | public holidays in facts/holidays.json |
| ECB euro reference rates | reuse permitted with attribution | facts/fx.json (display only) |
| Wikivoyage text (en.wikivoyage.org) | CC BY-SA 4.0 | practical advice reworded in facts/guides.json, each with a link; phrases and dishes checked against it |
| EU Home Affairs pages | EU institutional content, reuse with attribution | Schengen visa rules |
| Museum closing days | facts only, official pages checked 2026-11-09 | facts/attractions.json |
| Natural Earth country outlines (public domain), packaged by world-atlas 2.0.2 (ISC) | public domain data, ISC packaging | web/public/data/countries-50m.topo.json, the map tab outlines; unmodified copy, licence beside it |
Rebuild with `scripts\build-facts.ps1`. The Groq and Gemini free-tier keys are used under their own terms; one Groq account only.

## World cities and the real map (2026-12-10)
| Item | Licence | Use |
|---|---|---|
| Leaflet 1.9.4 | BSD-2-Clause | the Map tab (web/src/app/workspace/MapTab.tsx) |
| Esri World Street Map tiles (server.arcgisonline.com), then OpenStreetMap standard tiles as a fallback | Esri terms of use (attribution); ODbL data and the OSMF tile usage policy | street map under the trip, credited on the map; no API key. Loaded by the browser, not stored here. CARTO tiles were dropped when they began requiring an API key |
| Wikipedia lead images (Explore city cards for cities without a team image, and Mecca) | each image's own licence, mostly CC BY-SA or public domain | loaded in the browser from Wikipedia's REST API, not stored here; the Explore page links every article, where the author and licence of each photo are given |
| Attraction names and positions for the world cities | facts, from Wikivoyage city guides (CC BY-SA 4.0) | facts/attractions.json, facts/attractions_world.py |
| Euromonitor International, Top 100 City Destinations Index 2025 (press release) | facts, cited with a link | the "most visited cities of 2025" ranking on Explore |
