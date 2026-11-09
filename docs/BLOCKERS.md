# BLOCKERS and things boss must do by hand

Each entry: what, why, exact steps. Items are appended during the run; the final report repeats them in priority order.

## B-001: Claude Desktop / Claude Code MCP configuration (outside the project)
- What: SUTRA's MCP server has only been exercised with our own recorded client (`eval/mcp_session`), not from Claude Desktop or Claude Code.
- Why: editing the Claude Desktop config is outside this project folder, which this run must not touch.
- Steps: see `docs/MCP.md` (copy-paste `claude mcp add ...` and the `claude_desktop_config.json` block), then ask Claude to call `plan_trip`.

## B-002: /story Lighthouse performance is below the 85 target
- What: production build, desktop preset: performance 74 and 76 on two runs, 63 in ?demo=safe, and one cold first run reported no LCP at all (score 0). Accessibility 97 at first paint (100 once the lede words are lit by scrolling), best practices 100, SEO 100. Mobile was about 35 before this work and was not re-measured.
- Done: below-the-fold photos are lazy and the preloader waits only for the eager ones (desktop 54-64 -> 74-76).
- Why it remains: a single ~1.5 s main-thread task with almost no script in it, early in load (image decode, layout and paint of the large pinned scroll scenes), plus GSAP/ScrollTrigger setup. Not diagnosed to a single cause within this run.
- Next steps for boss or a later session: record a Chrome trace of /story, find that task, then (a) initialise scroll scenes lazily per section with IntersectionObserver, (b) serve the photos as AVIF/WebP at 960 px, (c) show the static sky on phones. (c) changes the approved design, so it needs your decision. Command: `cd web; npx vite build; npx vite preview` then `npx lighthouse@12 http://127.0.0.1:4173/story --preset=desktop`.
- /app scores 98 performance, 100 accessibility, 96 best practices, 100 SEO on desktop (one best-practices item not investigated).

## B-003: the LLM-only baseline is still 6 of 50 (free-tier quota)
- What: the baseline was resumed last and alone on gemini-flash-latest with the `.env` key. The free tier allows about 20 requests per model per day and was already used on 8 Nov, so the run stopped cleanly at once: still 6 of 50 answered (all tier 1, all valid), reported as partial and never compared with SUTRA. Pro models have no free quota on this key, so Pro was not used. The Groq key cannot run this baseline: its free limit is 8,000 tokens per minute and one baseline request is 65,000 to 106,000 tokens.
- Why it is yours: a full baseline needs either several more days of the free quota or a paid key (a paid service, which this run must not buy).
- Steps: once a day, run `scripts\baseline.ps1` (each run adds up to about 20 requests and stops cleanly). After each run the /story sentence "6 of 50" must match the report: run `cd web; npx vitest run` and update `web/src/story/StoryPage.tsx` and `story.test.ts` when it fails. With a paid Gemini key in `.env`, one run finishes all 50: `scripts\baseline.ps1`. The deck must not claim a SUTRA-versus-LLM comparison until the report shows 50 of 50.

## B-004: language-model keys in `.env`
- Gemini (`LLM_API_KEY`, free tier) and Groq (`GROQ_API_KEY`, one account) are in `.env`, which is git-ignored and was never committed. `scripts\demo.ps1` uses them for live reading of requests with automatic offline fallback. The Gemini quota is shared with the baseline, so for rehearsals set `$env:AGENT_LLM_ORDER='groq'` before `scripts\demo.ps1` to spend only Groq.

## B-005: not built in this run (stated, not hidden)
- Day plan: drag-to-reorder, swapping an activity from a list of alternatives, and locking an item are not built (only "lighter day" and "rest day" buttons, chat edits and chip edits).
- Map: schematic only (real city coordinates, illustrative pins, no country outlines or tiles); MapLibre with Natural Earth and OpenStreetMap extracts was P2 and was not started.
- P2 facts: only France, Italy and Spain have full notes (plus Schengen-wide visa and insurance rules for other Schengen countries); other countries say "not covered yet".
- Real-LLM rephrasing of replies is not used: all replies are templates from tool results, so the grounding guard (`product/grounding.py`) is tested but only needed if a rephrase step is added later.
- MCP from Claude Desktop or Claude Code is still untried (B-001).
- Commit `030cdc3` has an invisible byte-order mark at the start of its subject line (cosmetic; fixing it rewrites history, so it was left).
