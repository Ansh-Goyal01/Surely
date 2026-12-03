# BLOCKERS and things boss must do by hand

Each entry: what, why, exact steps. Items are appended during the run; the final report repeats them in priority order.

## B-001: Claude Desktop / Claude Code MCP configuration (outside the project)
- What: Surely's MCP server has only been exercised with our own recorded client (`eval/mcp_session`), not from Claude Desktop or Claude Code.
- Why: editing the Claude Desktop config is outside this project folder, which this run must not touch.
- Steps: see `docs/MCP.md` (copy-paste `claude mcp add ...` and the `claude_desktop_config.json` block), then ask Claude to call `plan_trip`.

## B-002: /story Lighthouse performance is below the 85 target (diagnosed, not fixed: needs your design decision)
- What: production build, desktop preset: performance 62 to 77 across runs (median about 70), mostly Total Blocking Time (700 to 1,000 ms); LCP 0.7 s, CLS 0.012. Accessibility, best practices and SEO are 100 (accessibility 97 at first paint).
- Measured cause (2026-11-09, 3 to 4 Lighthouse runs per variant, software-rendered headless Chrome): the two page-wide decorative overlays, `.grain` (fixed, 200% x 200%, multiply) and `.cloudshade` (fixed, two blurred drifting ellipses, multiply). Hiding BOTH gives performance 94, 95, 94 (TBT 130 to 150 ms). Hiding either one alone does not help (about 64 to 77), and neither does removing the blend, the blur, the drift animation, or adding `contain: strict; will-change: opacity` to the overlays. So the cost is having two full-viewport translucent layers over the page, not one property of them. The grain is black noise, so its multiply is pixel-identical to a normal blend; that alone did not help.
- Also measured: `initStory` itself runs about 375 ms (skies 130, flap board and Lenis 140, scroll scenes 110), one first-frame task of about 340 ms, and the loader's `ScrollTrigger.refresh()` about 140 ms. These were not changed.
- Decision for boss (the overlays are part of the approved /story design, D-023, so nothing was changed): (a) keep the look and accept about 70; (b) drop `.cloudshade` and `.grain` on this page for about 94; (c) merge them into one cheaper layer and re-check the look. Real GPUs may well score higher than this software-rendered lab run.
- Earlier work kept: below-the-fold photos are lazy (desktop 54-64 to 74-76 before this session's measurement). Command: `cd web; npx vite build; npx vite preview` then `npx lighthouse@12 http://127.0.0.1:4173/story --preset=desktop`.
- /app scores 98 performance, 100 accessibility, 96 best practices, 100 SEO on desktop (one best-practices item not investigated).

## B-003: the LLM-only baseline is still 6 of 50 (free-tier quota)
- What: the baseline was resumed last and alone on gemini-flash-latest with the `.env` key. The free tier allows about 20 requests per model per day and was already used on 8 Nov, so the run stopped cleanly at once: still 6 of 50 answered (all tier 1, all valid), reported as partial and never compared with Surely. Pro models have no free quota on this key, so Pro was not used. The Groq key cannot run this baseline: its free limit is 8,000 tokens per minute and one baseline request is 65,000 to 106,000 tokens.
- Why it is yours: a full baseline needs either several more days of the free quota or a paid key (a paid service, which this run must not buy).
- Steps: once a day, run `scripts\baseline.ps1` (each run adds up to about 20 requests and stops cleanly). After each run the /story sentence "6 of 50" must match the report: run `cd web; npx vitest run` and update `web/src/story/StoryPage.tsx` and `story.test.ts` when it fails. With a paid Gemini key in `.env`, one run finishes all 50: `scripts\baseline.ps1`. The deck must not claim a Surely-versus-LLM comparison until the report shows 50 of 50.

## B-004: language-model keys in `.env`
- Gemini (`LLM_API_KEY`, free tier) and Groq (`GROQ_API_KEY`, one account) are in `.env`, which is git-ignored and was never committed. `scripts\demo.ps1` uses them for live reading of requests with automatic offline fallback. The Gemini quota is shared with the baseline, so for rehearsals set `$env:AGENT_LLM_ORDER='groq'` before `scripts\demo.ps1` to spend only Groq.

## B-005: what is still not built (stated, not hidden)
- Day plan: lock, swap and move (to another day, by button or by dragging onto a day card) ARE built (D-031). Not built: reordering inside one day (the solver picks the slot) and free-text time edits.
- Map: country outlines from Natural Earth are drawn (D-032); no tiles, no MapLibre, and positions inside a city are still illustrative.
- P2 facts: only France, Italy and Spain have full notes (plus Schengen-wide visa and insurance rules for other Schengen countries); other countries say "not covered yet". Adding countries needs sourced facts per country, which was not invented.
- Real-LLM rephrasing of replies is not used: all replies are templates from tool results, so the grounding guard (`product/grounding.py`) is tested but only needed if a rephrase step is added later.
- MCP from Claude Desktop or Claude Code is still untried (B-001).
- Commit `030cdc3` has an invisible byte-order mark at the start of its subject line (cosmetic; fixing it rewrites history, so it was left).
