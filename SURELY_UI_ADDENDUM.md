# Surely UI and Motion Addendum (for Claude Code)

> This file extends `SURELY_PROMPT.md` and is the authoritative spec for Phase 5 (UI) and the `/story` page. Read both files completely before writing any UI code.

---

## 0. The goal in one sentence

Recreate twelve specific animated components from animmasterlib.dev so they **look and move the same way the originals do**, but built entirely in our own code with free libraries, and recoloured and re-typed into Surely's design system.

**How these specs were written.** They come from frame-by-frame study of each component's public preview video. Every duration below is the preview's real length, and every step time is measured from the frames.

**Fidelity check.** Each spec links its preview video. Ansh will compare our version side by side with the preview and judge it on these points:
- composition: what sits where, and how big;
- sequence: what happens, in what order;
- rhythm: how long each step takes;
- interaction: what triggers it (load, scroll, hover, drag).

Pixel-identical code is neither possible nor wanted; the look and motion must match.

**Hard rule.** Never copy code from animmasterlib.dev or any paid library. Build from these specs.

---

## 1. Stack (all free, all commercial-use)

| Library | Licence | Used for |
|---|---|---|
| `gsap` with ScrollTrigger, SplitText, DrawSVG, MotionPath, Flip, Draggable, InertiaPlugin, ScrambleText, CustomEase | GreenSock standard licence: all plugins free, including commercial use | Every timeline, scroll scene, text and SVG effect |
| `@gsap/react` | Same as GSAP | `useGSAP` for cleanup |
| `three` | MIT | WebGL components W1, W2 and W3 |
| `lenis` | MIT | Smooth scroll on `/story` |
| `simplex-noise` | MIT | Noise for the contour background |

List all of these in `docs/LICENSES.md`.

**Optional, only if Ansh agrees:** GreenSock's official GSAP skills for Claude Code, installed with `npx skills add https://github.com/greensock/gsap-skills`.

**Global setup:**
- register all GSAP plugins once in `web/src/motion/gsap.ts`;
- Lenis drives the GSAP ticker (`lenis.on('scroll', ScrollTrigger.update)`, `gsap.ticker.add(t=>lenis.raf(t*1000))`, `gsap.ticker.lagSmoothing(0)`);
- one shared Three.js renderer in `web/src/motion/gl/` that the WebGL scenes mount into.

---

## 2. Global translation rules (applied to every component)

| In the original | In Surely |
|---|---|
| White, light grey or greige backgrounds | Cream `#F8F4E7` |
| Black text and black panels | Burgundy `#722F37` |
| Red, orange, yellow or blue accents | Burgundy for main accents; rose `#D7A7B1` for secondary accents. Two-colour sets use burgundy and rose. Three-colour sets use cream with a burgundy outline, rose, and burgundy |
| Dark-background components (W2, R3, BG) | Inverted to a cream background with burgundy elements, as Ansh asked for a light theme |
| Heavy condensed uppercase display type | Archivo at width 62–70, weight 800, uppercase |
| Wide or regular sans display type | Archivo at width 125, weight 800 |
| Serif display type | Archivo at width 100, weight 300–400 (we stay Swiss; this is the one deliberate deviation) |
| Small labels and numbers | OCR-B |
| Photos | Unsplash destination photos (free licence), stored locally in `web/public/media/`, all graded warm. Every source is recorded in `docs/LICENSES.md` |

**Easing vocabulary:**
- `power3.out` for entrances;
- `expo.inOut` for large transitions;
- `power2.inOut` for counters;
- `back.out(1.4)` for things that "land".

Never use linear easing except on looping marquees.

---

## 3. The twelve components: replica specs

Reference preview videos are at `https://space-lib.sfo3.digitaloceanspaces.com/<id>-650.webm`. They are for viewing only.

### H1. Preloader counter (reference `hero-9`, 8.3 s)

**Original, measured from frames:**

| Time | What happens |
|---|---|
| 0–3.7 s | Full-screen plain background. A single large thin number counts 0 → 100. It starts small near the lower left (~33 at 0.2 s) and grows and rises as it counts (89 at 1.2 s, 99 at 2.5 s, 100 at 3.7 s). At its peak it sits left of centre, about 10vw tall, light weight |
| 3.7–5.0 s | The number disappears. Empty screen |
| 5.0 s | A tiny image appears at dead centre (about 2% of the width) |
| 5.0–7.5 s | It grows smoothly (about 15% of the width at 6.2 s) to full-bleed |
| 7.5–8.1 s | A one-word title in large white sans resolves letter by letter at the bottom left (a scramble: "Cancr" → "Canon") |

**Surely version:**
- background cream, number burgundy;
- OCR-B digits, counting **0.0 → 97.9** with one decimal place (the number comes from `eval/reports`);
- a small OCR-B caption fades in under the number at the end: "of trip plans valid when a solver checks the LLM";
- the tiny centre image is the aeroplane-window loop from H2;
- the title resolves as **"Surely"** with ScrambleText, using characters from `SURELY0123456789`;
- **hand-off:** at the moment the image goes full-bleed, cut straight into H2 at its 4.3 s state, or play H2 from the start, whichever looks smoother in testing. Record the choice in DECISIONS.md.

**Build:**
- number: `gsap.to(state,{v:97.9,duration:3.7,ease:"power2.inOut"})`, with font-size and y tweened together (`fontSize: 4vw → 10vw`, `y: 30vh → 0`);
- image growth: a div with `clip-path: inset(...)`, or a scale on a full-bleed container, `expo.inOut`, 2.5 s;
- skippable with any key or click; skipped automatically after the first visit (sessionStorage).

### H2. Word that opens a window (reference `hero-1`, 5.8 s)

**Original:**

| Time | What happens |
|---|---|
| 0–0.9 s | On a flat light-grey page, one word in clean regular-weight sans (about 3.5vw, centred) fades and rises into place |
| 1.7 s | The word splits after its third letter ("Aur | ela"). The two halves slide apart and a small image window opens in the gap, exactly cap-height tall and about 1.2× as wide as it is tall |
| 1.7–4.3 s | Images **flicker through rapidly**, about one every 0.35 s (dark interior, landscape, sky, then beach), while the window widens to about 3× its height. The letters keep sliding outward to make room |
| 4.3–5.2 s | The window expands to full-bleed |
| End state | The final photo fills the screen, the word reappears **large and white at the bottom left**, and a thin navigation fades in at the top |

**Surely version:**
- word **"Surely"** split as "SU | TRA", in Archivo width 125, weight 800, burgundy, about 7vw;
- the flicker shows 6–8 destination photos (Rome, Florence, Barcelona, Paris, Amsterdam, Kyoto, Dubai), ending on an aeroplane-window view over clouds;
- end state: the full-bleed clouds, "Surely" in cream at the bottom left, and the tagline "Complex trips, compiled and kept alive." under it in Archivo 400;
- top navigation: "Story · Copilot · Evidence · GitHub", OCR-B, cream.

**Build:**
- the halves are inline-block spans;
- the window is an `overflow:hidden` box whose width animates;
- inside it, stacked `<img>`s with opacity swaps on a 0.35 s stepped timeline;
- the full-bleed expansion uses GSAP Flip from the inline box to a fixed full-screen box (`expo.inOut`, 0.9 s).

### W1. Liquid wordmark (reference `webgl-14`, 3.4 s)

**Original:**
- a heavy, geometric wide sans wordmark (5 letters) spans about 85% of the width, black on white, centred;
- as the cursor passes, the letters within a horizontal band around the cursor **warp like liquid rubber**: strokes stretch and wave horizontally, with an amplitude of about 4–6% of the letter height and a band radius of about 1.5 letter-widths;
- they spring back elastically within about 0.6 s;
- the warp follows the cursor direction (letters smear along the motion).

**Surely version:**
- "Surely" in Archivo width 125, weight 800, burgundy on cream;
- used in two places: the H2 end state (if legible over the photo), and the closing screen;
- when the mouse is idle, there is no motion at all.

**Build:**
- render the word to an offscreen 2D canvas at twice the device pixel ratio, and use it as a `CanvasTexture` on a full-width plane;
- the fragment shader applies a displacement driven by a velocity-weighted mouse trail;
- keep the last 20 mouse positions in a ring buffer; each adds `dir * strength * exp(-dist²/r²) * sin(dist*k - t*w)`, and its strength decays at 0.92 per frame;
- fallback: an SVG `<text>` with a CSS `feTurbulence` hover.

### S1. Fly through the window (reference `scroll-34`, 7.0 s)

**Original:**
- Background: a dark grey radial gradient like an aircraft cabin wall.
- Centre: an aeroplane window, a rounded oval about 25% of the width and 55% of the height. It has a thick white plastic frame, an inner bevel with a soft inner shadow, and blue sky with clouds inside.
- Small two-line sans caption at the top left.
- Two-line serif statement at the bottom right ("Where distance becomes a presence").
- Tiny paragraph at the bottom left.
- On scroll (pinned), the window scales up smoothly (about 3× by mid-scroll) and the frame passes out of view.
- The scene ends full-screen in clouds, with a centred multi-line paragraph fading in over them.

**Surely version:**
- the cabin wall becomes a burgundy radial gradient, `#722F37` at the centre to `#5A242B` at the edges;
- the window frame stays cream, with a rose inner bevel;
- top-left caption: "From the request". Bottom-right statement: "to a trip that can actually exist.";
- the final paragraph over the clouds, in cream on a slight burgundy veil: "Chatbots guess trips. Surely proves them." This hands off to T1.

**Build:**
- the window is a single SVG: outer rounded rectangle plus two inner rounded rectangles for the bevel, with a `<mask>` that cuts the glass area;
- the sky photo sits behind the mask;
- ScrollTrigger: `pin:true`, `scrub:1`, `end:"+=200%"`;
- timeline: frame scale 1 → 9 with the origin at the glass centre; sky scale 1 → 1.15; captions fade out by 20%; final paragraph fades in from 75%.

### T1. Block-wipe text reveal (reference `text-15`, 4.9 s)

**Original:**

| Time | What happens |
|---|---|
| 0–0.4 s | On a light grey page, **solid colour blocks** sit where three centred lines of heavy condensed uppercase text will be |
| 0.4–1.4 s | The blocks retract sideways line by line (staggered), revealing text in the **same colour** as the blocks (red) |
| about 2.3 s | A full-bleed photo slides up and covers the screen |
| 2.9 s | A light panel slides back over it, leaving a photo strip at the top |
| 3.6 s | Black blocks now cover the lines of a small uppercase paragraph |
| 4.2–4.9 s | The blocks wipe away left to right, revealing black text |

**Surely version:**
- burgundy blocks and burgundy text on cream;
- headline lines: "CHATBOTS GUESS TRIPS." / "Surely PROVES THEM." in Archivo width 66, weight 800, uppercase, about 7vw;
- the photo interlude is a full-bleed photo of a busy departures board;
- the paragraph lines are the three LLM-plan violations in OCR-B. After the reveal, each gets a DrawSVG strike-through and a "REFUSED" stamp drops on with `back.out`;
- reused in `/app` for section titles only, in a short 0.5 s version.

**Build:**
- `SplitText.create(el,{type:"lines",mask:"lines",autoSplit:true,onSplit})`;
- each line gets an absolutely positioned block child;
- block `scaleX: 1 → 0` with `transformOrigin:"right"` (first section) or `"left"` (paragraph), duration 0.55 s, stagger 0.12 s, `power3.inOut`;
- text opacity is set to 1 at the moment each block starts moving.

### R1. City-name wall (reference `scroll-26`, 2.9 s loop)

**Original:**
- Full-screen. About 7 stacked rows of giant city names, edge to edge with no gaps, in white on black.
- Each row mixes styles: bold condensed serif, thin outlined letters, and heavy sans. Examples: "TOKYO HOSHEN", "BARCELONA", "BUDAPEST", "BERLIN", "NEW YORK".
- Rows scroll horizontally like marquees, alternating direction.
- The **top and bottom rows are warped by a wavy ripple** that is strongest at the screen edges, like a lens bulge. The middle rows stay crisp.

**Surely version:**
- inverted: burgundy letters on cream;
- the style mix uses Archivo only: width 125 weight 900 solid; width 62 weight 300 outlined (`-webkit-text-stroke: 2px #722F37; color: transparent`); width 100 weight 600;
- cities: PARIS, ROME, FLORENCE, BARCELONA, AMSTERDAM, PRAGUE, VIENNA, ISTANBUL, DUBAI, BALI, KYOTO, SINGAPORE;
- overlay caption in a cream box with burgundy OCR-B: "Complex, multi-city trips are where advisors win."

**Build:**
- each row is a duplicated content strip with a seamless `xPercent` loop (linear);
- scroll velocity speeds the loop up (`ScrollTrigger.getVelocity()`, clamped);
- edge warp: render the wall into a WebGL plane, sampling a DOM-to-canvas snapshot of each row and updating only on resize, with a fragment shader `uv.x += sin(uv.y*20.0 + t)*0.01*smoothstep(0.35,0.5,abs(uv.y-0.5))`;
- fallback: no warp.

### R2. The thread snake (reference `scroll-33`, 5.2 s)

**Original:**
- It opens on a **full-bleed flat grey panel** with a centred two-line sentence.
- On scroll, the page becomes cream. A quirky illustration rises from the bottom.
- An **extremely thick ribbon** (stroke about 8% of the viewport width) sweeps across the page in large S-curves, running top to bottom as you scroll down.
- Small grey rounded info cards (title plus two lines) and illustrations sit in the bays of the curves.
- The camera follows the ribbon down.
- It ends on another full-bleed grey panel with a centred two-line sentence.

**Surely version:**
- the panels become burgundy, with cream text: opening "Five steps. One thread."; closing "Every trip, provably possible.";
- the ribbon is burgundy, with a 4 px rose centre line (the "thread");
- the five bays hold the stage cards **01 Compile, 02 Solve, 03 Guard, 04 Repair, 05 Headless** (cream cards with a 2 px burgundy border, Archivo expanded title, two-line description, OCR-B stage number);
- the illustrations become small line-art stamps drawn in burgundy SVG: a speech bubble, a grid of checkmarks, a radar sweep, a swap arrow, a plug.

**Build:**
- one tall section (about 400vh) containing a single SVG path with the S-curves, `stroke-width: 8vw`, `stroke-linecap: round`;
- DrawSVG goes 0 → 100% scrubbed over the section;
- for each card, compute its anchor with `path.getPointAtLength(L*k)` and trigger its entrance (fade and `y: 40 → 0`) when the drawn length passes `k`;
- a rose dot rides the drawing tip via MotionPath;
- mobile: the stroke narrows to 14vw-relative and the cards stack.

### R3. Tickets fall into place (reference `scroll-38`, 9.6 s)

**Original:**

| Time | What happens |
|---|---|
| Start | On a white or cream page, a 2-line heavy condensed uppercase headline at top centre: "SCROLL DOWN AND WATCH EVERYTHING FALL INTO PLACE" |
| 1.4 s | A portrait card (about 16% of the width, 3:4 ratio, solid orange, title at the top, a circular icon in the middle, small text at the bottom) rises from below the fold to the centre |
| 2.9–7.2 s | **More cards drop in from above, one at a time**, each landing on the stack at a different rotation (roughly −8°, +6°, −12°, +4°). Colours: yellow, then blue, then the final orange card |
| About 8.7 s | The stack clears |
| End | A grey band rises with a centred uppercase paragraph |

**Surely version:**
- headline: "WATCH THE TRIP FALL INTO PLACE";
- the cards are the trip's real tickets, one per itinerary item, drawn as boarding-pass-style cards:
  1. Flight DEL → FCO (cream with burgundy outline);
  2. Hotel Rome, 3 nights (rose);
  3. Transfer FCO → hotel (cream);
  4. Uffizi tour, Tuesday (rose);
  5. final card: the burgundy **Proof card** with ✓ rows, which lands last and gets a stamp;
- the end band, burgundy with cream text: "Every piece checked against live inventory before you see it."

**Build:**
- pinned section, `end:"+=300%"`, scrubbed timeline;
- each card: `y: -120vh → 0` with `rotation: random → final`, `ease:"back.out(1.4)"`;
- **in `/app`:** a non-scroll 600 ms version plays when the solver returns (stagger 0.08 s, smaller rotations).

### D1. Three options unfold (reference `3d-22`, 16.4 s)

**Original:**

| Time | What happens |
|---|---|
| Start | On a cream page, three small pastel portrait cards (lavender, pink, peach; each about 8% of the width) sit side by side at the centre, with a small cursor |
| On click | A **solid black panel wipes up** across the screen as a transition |
| 4.9 s | The cards appear **stacked in 3D perspective**, tilted and fanned like overlapping sheets of paper, with a small title above |
| 7.4 s | They **unfold into three tall white columns** side by side (each about 20% of the width), each with a heading and a list of rows separated by thin rules |
| 9.8 s | Another black wipe, then back to the columns |
| End | They fold back into the small stack |

**Surely version:**
- the three cards are **Cheapest** (cream with burgundy outline), **Best experience** (rose) and **Most flexible** (burgundy with cream text);
- the transition wipe is burgundy, not black;
- unfolded columns list: total price, cities in order, nights, cancellation flexibility (number of free-cancellation items), and constraints checked (12/12 ✓), all from solver output;
- in `/app` this is the main results view after planning, and clicking a column opens the departure board.

**Build:**
- CSS 3D: container `perspective: 1400px`; cards use `transform-style: preserve-3d`;
- stacked state: `rotateY(-28deg) rotateX(8deg)` with `translateZ` offsets of 0, −60 and −120 px and x offsets of 0, 24 and 48 px;
- unfolding uses GSAP Flip from the stacked layout to a 3-column grid (`expo.inOut`, 1.1 s), then the list rows stagger in;
- the wipe is a full-screen burgundy div, `yPercent: 100 → 0 → -100`, 0.9 s.

### SL1. Ring to arc slider (reference `sliders-23`, 6.7 s)

**Original:**
- Flat greige background, small corner labels.
- About 28 small portrait thumbnails form a **closed ring** at the centre (radius about 22% of the height), slowly rotating.
- On interaction, the ring **scales up and morphs into the upper arc of a much larger circle** whose centre is below the screen. The cards grow, and the card at the top centre is the largest and upright, with a caption (name) under it.
- Dragging rotates the arc like a carousel.
- At the end it collapses back into the small ring.

**Surely version:**
- background cream; cards are destination photos with a 2 px cream border and a soft burgundy shadow;
- centre caption: city name in Archivo expanded 800, with OCR-B under it ("3 nights · from ₹38,400 · 12/12 checks"), from data;
- used in `/app` to browse recommended destinations and in `/story` as the "where do you want to go?" moment;
- the arc echoes the semicircle dial on the deck's cover.

**Build:**
- card `i` sits at angle `θi = θ0 + i·Δθ`, position `(cx + R·sinθ, cy − R·cosθ)`, rotation θ;
- ring state: small R with the centre on screen. Arc state: R about 1.2× the viewport width with the centre about 0.9 viewport heights below;
- tween R, the centre and the card scale together for the morph (`expo.inOut`, 1.2 s);
- Draggable on a proxy, with inertia and snapping to `Δθ`, drives θ0;
- the centred card gets `scale 1.4` and `zIndex` top;
- keyboard: left and right arrows step through cards.

### W2. City list with bending image (reference `webgl-4`, 6.6 s)

**Original:**
- A dark page with a vertical list of city names in large sans: "Barcelona, Málaga, Pamplona, Bilbao".
- The **active name is solid bold white**; the others are faint or outlined ghosts.
- An image plane (about 45% of the width, 35% of the height) sits behind or beside the active name.
- Scrolling or switching **moves the list like a vertical wheel**, and the image plane **bulges and bends** (barrel distortion, curved edges) in proportion to the motion speed, then settles flat.
- Clicking expands the image to a large card with the name over it.

**Surely version:**
- inverted: cream background, active name solid burgundy, others outlined burgundy at 35% opacity;
- the list is Surely's **recommended destinations** for the traveller's request, ranked;
- under the active name, an OCR-B line explains the ranking ("matches: museums, mild weather, fits budget");
- clicking adds the city to the trip spec.

**Build:**
- the DOM list stays accessible: `role="listbox"`, arrow-key navigation;
- one Three.js plane (32×32 segments) is positioned behind the active item;
- vertex shader: `pos.z += sin(uv.y*PI)*uVel*0.6; pos.x *= 1.0 + uVel*0.08*sin(uv.y*PI)`;
- `uVel` comes from eased list-scroll velocity;
- texture swap: cross-fade between two uniforms over 0.4 s;
- expand on click: GSAP Flip of a DOM overlay card, which hides the plane during the expansion.

### BG. Contour background (reference `bg-5`, 3.3 s loop)

**Original:**
- About 60+ thin, dense topographic contour lines cover the whole screen and slowly morph.
- A soft radial glow sits at the centre, with small centred text on top.

**Surely version:**
- rose lines on cream at about 14% opacity, with a very faint warm glow at the centre (`#FFFFFF` at 30%);
- `/story` only, behind sections R2 and SL1.

**Build:**
- full-screen fragment shader: `n = snoise(vec3(uv*2.2, t*0.025)); line = 1.0 - smoothstep(0.0, fwidth(n*30.0)*1.2, abs(fract(n*30.0)-0.5));`;
- multiply by the opacity and the glow mask;
- pause when off-screen;
- fallback: a static SVG generated once at build time with `d3-contour` (ISC licence).

### Custom: the split-flap departure board (not in the library)

- Itinerary rows in `/app`, and in the `/story` disruption scene: date, city, nights and status.
- Each character is a two-half flap. A change flips through up to 6 intermediate characters at 70 ms per flip (`rotateX` 0 → −90° on the top half, 90° → 0 on the bottom half).
- Archivo width 70, weight 600, uppercase, burgundy on cream; the status column uses a rose "REROUTED" plate.
- Disruption demo: the PARIS row flips to BARCELONA, the dates shift, and "KEPT ✓" appears beside the three Rome nights.

---

## 4. The `/story` page order (one continuous scroll)

1. **H1** preloader: 0.0 → 97.9.
2. **H2** "SU | TRA" window with the photo flicker, then full-bleed with the title bottom left. **W1** liquid wordmark if legible.
3. **S1** fly through the aeroplane window.
4. **T1** "CHATBOTS GUESS TRIPS. / Surely PROVES THEM." Photo interlude. Violations struck and stamped. Then the evidence strip: 0.6% → 44.4% → 97.9%, with sources, from reports.
5. **R1** city-name wall.
6. **R2** the thread snake through the five stages (with **BG** behind).
7. **R3** tickets fall into place, then the proof card.
8. **D1** the three options unfold.
9. **SL1** the destination arc (with **BG** behind).
10. **Disruption:** "Paris closed 15–17 Jun". The split-flap board flips. "Kept all 3 non-refundable nights, +€109" (from reports).
11. **Headless:** an OCR-B terminal panel replays a real recorded MCP session: `plan_trip` → `propose_repair` → `apply_repair` refused without a token.
12. **Close:** **W1** liquid "Surely", the line "Every trip, provably possible.", and buttons "Open the Copilot" and "Watch the demo".

---

## 5. What goes in `/app` (restrained versions only)

| Moment | Component | Duration |
|---|---|---|
| Section titles | T1 short version | 0.5 s |
| Solver returns | R3 drop-in, then the proof stamp | 0.6 s |
| Results | D1 unfold into three columns | 1.1 s, once per plan |
| Destinations | W2 list (or SL1 arc on wide screens) | Interactive |
| Itinerary and repair | Split-flap board | 70 ms per flip |

No pinned scroll scenes, smooth scroll, background shaders or preloader in `/app`.

---

## 6. Performance, accessibility and demo safety (non-negotiable)

**Performance budgets:**
- 60 fps on the demo laptop;
- `/story` Largest Contentful Paint under 2.5 s;
- `/app` interactions respond within 100 ms;
- WebGL scenes lazy-mount per section and pause off-screen;
- one renderer;
- textures under 400 KB each (WebP or AVIF).

**Fallbacks:**
- every WebGL piece (W1, W2, R1 warp, BG) has a static fallback, used when WebGL is unavailable, when frame time stays above 22 ms for 1 s, or when `?demo=safe` is in the URL;
- `prefers-reduced-motion` turns every scrubbed scene into short fades and turns off the warp, flicker and ribbon drawing.

**Accessibility:**
- all text is real DOM text (SplitText aria `auto`);
- body text contrast at least 4.5:1, which means rose is never used for text;
- keyboard paths for SL1, W2 and D1.

**Demo safety:**
- all media is local;
- everything works offline with `LLM_PROVIDER=mock`;
- `Shift+R` resets the seeded demo state.

---

## 7. Acceptance checks for Phase 5

- [ ] All twelve components and the split-flap board are implemented from these specs in our own code, with no code copied from any paid library.
- [ ] For each component, a 10-second side-by-side screen recording of ours next to the preview is saved in `docs/media/fidelity/`. Composition, sequence, rhythm and interaction match the spec tables.
- [ ] `/story` plays end to end at 60 fps, offline, and also works with `?demo=safe` and with reduced motion.
- [ ] Every number on `/story` and in `/app` is read from `eval/reports/*.json`.
- [ ] Lighthouse on `/story`: Performance at least 85, Accessibility at least 95.
- [ ] Recordings of `/story` and of journeys J1–J5 are saved to `docs/media/` for the explainer video.
