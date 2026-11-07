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
| `three` 0.187.0, `@types/three` | MIT | installed for the WebGL pieces; not imported by any scene yet (D-020) |
| `simplex-noise` 4.0.3 | MIT | contour background |
| `react-router-dom` 7.18.5 | MIT | `/story` and `/app` routes |
| `httpx` | BSD-3-Clause | eval journeys and impact sim |

## Not adopted
`html2canvas` and `d3-contour` (D-011) were not needed: R1 has no warp shader and the contour fallback is drawn with `simplex-noise` on a canvas.

## Media
No third-party photographs are in the repository. `Photo` placeholders are generated gradients, labelled as placeholders. If Unsplash photos are added, record each source URL and photographer here first.

No code was copied from animmasterlib.dev or any paid library; `/design-refs/` is gitignored and unused.
