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
