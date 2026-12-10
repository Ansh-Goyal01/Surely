// The /story page script, ported from handoff/surely-story/story.html. initStory() runs once after mount and
// returns a cleanup that reverts every GSAP tween and pin, destroys Lenis, stops both skies, disconnects the
// observers, clears every timer and removes the page-level classes, so leaving for /app leaves nothing behind.
import Lenis from "lenis";

import { gsap, isSafeMode, ScrollTrigger } from "../motion/gsap";
import { IMG, type ImgKey, LOG } from "./content";
import { Sky } from "./sky";

const CH = "ABCDEFGHIJKLMNOPRSTUVWXYZ0123456789";
const LEN = { city: 9, st: 8 };

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

export function initStory(root: HTMLElement): () => void {
  const $ = <T extends Element = HTMLElement>(s: string, r: ParentNode = root) => r.querySelector<T>(s)!;
  const $$ = <T extends Element = HTMLElement>(s: string, r: ParentNode = root) => [...r.querySelectorAll<T>(s)];
  const html = document.documentElement;
  const safe = isSafeMode();
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches || safe;
  let alive = true;

  /* timers and listeners are tracked so cleanup can clear them all */
  const timeouts = new Set<number>();
  const intervals = new Set<number>();
  const later = (fn: () => void, ms: number) => {
    const id = window.setTimeout(() => { timeouts.delete(id); if (alive) fn(); }, ms);
    timeouts.add(id);
  };
  const every = (fn: () => void, ms: number) => { const id = window.setInterval(fn, ms); intervals.add(id); return id; };
  const stopEvery = (id: number) => { clearInterval(id); intervals.delete(id); };
  const sleep = (ms: number) => new Promise<void>((r) => later(r, ms));
  const listeners = new AbortController();
  const on = { signal: listeners.signal };
  const observers: IntersectionObserver[] = [];

  /* page-level state the reference keeps on <html> and <body> (viewport-fit=cover makes its safe-area insets apply) */
  const viewport = document.querySelector<HTMLMetaElement>('meta[name="viewport"]');
  const viewportBefore = viewport?.content ?? "";
  viewport?.setAttribute("content", "width=device-width, initial-scale=1, viewport-fit=cover");
  html.classList.add("story-on");
  document.body.classList.add("story-body");
  window.scrollTo(0, 0);
  resetDom();

  /* clocks */
  const fmt: Record<string, Intl.DateTimeFormat> = {};
  const tick = () => $$("[data-tz]").forEach((el) => {
    const tz = el.dataset.tz!;
    fmt[tz] = fmt[tz] || new Intl.DateTimeFormat("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: tz });
    el.textContent = fmt[tz].format(new Date());
  });
  tick(); every(tick, 15000);

  /* skies (?demo=safe shows the static fallback images instead of WebGL) */
  const makeSky = (sel: string, opts: ConstructorParameters<typeof Sky>[1]) => (safe ? null : new Sky($<HTMLCanvasElement>(sel), opts));
  const skyHero = makeSky("#sky-hero", { scale: .5, time: 8 });
  const skyFinal = makeSky("#sky-final", { scale: .45, time: 14, dusk: .85, speed: .7 });
  if (!skyHero || skyHero.failed) $(".hero").classList.add("no-webgl"); else skyHero.draw();
  if (!skyFinal || skyFinal.failed) $(".finale").classList.add("no-webgl"); else { skyFinal.depth = .5; skyFinal.draw(); }
  const watch = (el: Element, sky: Sky | null) => {
    if (!sky || sky.failed || reduce) return;
    const io = new IntersectionObserver((es) => es.forEach((e) => (e.isIntersecting ? sky.start() : sky.stop())));
    io.observe(el); observers.push(io);
  };
  watch($(".hero"), skyHero); watch($(".finale"), skyFinal);

  /* console */
  const con = $("#console");
  const fullLog = () => { con.innerHTML = LOG.map(([c, p, t]) => `<span class="${c}">${esc(p)}</span>${esc(t)}`).join("\n"); };
  function typeLog() {
    let li = 0, ci = 0, out = "";
    const step = () => {
      if (li >= LOG.length) { con.innerHTML = out + '\n<span class="cur"></span>'; return; }
      const [c, p, t] = LOG[li];
      if (ci === 0) out += (li ? "\n" : "") + `<span class="${c}">${esc(p)}</span>`;
      const n = c === "p" ? 2 : 6;
      out += esc(t.slice(ci, ci + n)); ci += n;
      if (ci >= t.length) { li++; ci = 0; con.innerHTML = out + '<span class="cur"></span>'; later(step, c === "p" ? 380 : 220); }
      else { con.innerHTML = out + '<span class="cur"></span>'; later(step, c === "p" ? 22 : 8); }
    };
    step();
  }

  /* flap board */
  function setFlap(el: HTMLElement, v: string, len: number) {
    el.innerHTML = v.padEnd(len, " ").split("").map((ch) => `<i>${ch === " " ? "&nbsp;" : ch}</i>`).join("");
    el.setAttribute("aria-label", v);
  }
  $$(".frow:not(.h)").forEach((r) => $$(".flap", r).forEach((f) => setFlap(f, f.dataset.v!,
    f.classList.contains("c-city") ? LEN.city : f.classList.contains("c-st") ? LEN.st : (+(f.dataset.len ?? 0) || f.dataset.v!.length))));
  function flipTo(el: HTMLElement, target: string, len: number, delay: number) {
    return new Promise<void>((res) => later(() => {
      const cells = $$("i", el); const tgt = target.padEnd(len, " ");
      let frames = 0;
      const iv = every(() => {
        frames++;
        cells.forEach((c, i) => { const done = frames > 6 + i * 2; c.innerHTML = done ? (tgt[i] === " " ? "&nbsp;" : tgt[i]) : CH[(Math.random() * CH.length) | 0]; });
        if (frames > 6 + cells.length * 2) { stopEvery(iv); el.setAttribute("aria-label", target); res(); }
      }, 45);
    }, delay));
  }
  let boardDone = false;
  async function runBoard() {
    if (boardDone) return; boardDone = true;
    const rows = $$(".frow:not(.h)");
    const paris = rows[1];
    paris.classList.add("closed");
    $(".alert").style.opacity = "1";
    await sleep(reduce ? 0 : 900);
    paris.classList.remove("closed");
    await Promise.all(rows.map((r, k) => {
      const jobs: Promise<void>[] = [];
      const city = $(".c-city", r), st = $(".c-st", r);
      if (city.dataset.to) jobs.push(flipTo(city, city.dataset.to, LEN.city, 0));
      jobs.push(flipTo(st, st.dataset.to!, LEN.st, reduce ? 0 : 300 + k * 260).then(() => r.classList.add(r.dataset.final!)));
      return Promise.all(jobs);
    }));
  }

  /* drag-to-scroll strip (mouse only; touch keeps native scrolling) */
  {
    const s = $(".strip"); let down = false, sx = 0, sl = 0, moved = false;
    s.addEventListener("pointerdown", (e) => { if (e.pointerType !== "mouse") return; down = true; moved = false; sx = e.clientX; sl = s.scrollLeft; s.classList.add("drag"); }, on);
    window.addEventListener("pointerup", () => { down = false; s.classList.remove("drag"); }, on);
    s.addEventListener("pointermove", (e) => { if (!down) return; const dx = e.clientX - sx; if (Math.abs(dx) > 4) moved = true; s.scrollLeft = sl - dx; }, on);
    s.addEventListener("click", (e) => { if (moved) { e.preventDefault(); e.stopPropagation(); } }, { ...on, capture: true });
    s.addEventListener("dragstart", (e) => e.preventDefault(), on);
  }

  /* numbers */
  function countUp(el: HTMLElement, dur = 1.6) {
    const to = parseFloat(el.dataset.count!), dec = +(el.dataset.dec ?? 0) || 0;
    const pre = el.dataset.pre ?? "", suf = el.dataset.suf ?? "%";
    if (reduce) { el.textContent = pre + to.toFixed(dec) + suf; return; }
    const o = { v: 0 };
    gsap.to(o, { v: to, duration: dur, ease: "power3.out", onUpdate: () => { el.textContent = pre + o.v.toFixed(dec) + suf; } });
  }

  function cleanup() {
    alive = false;
    listeners.abort();
    observers.forEach((io) => io.disconnect());
    timeouts.forEach((id) => clearTimeout(id)); timeouts.clear();
    intervals.forEach((id) => clearInterval(id)); intervals.clear();
    skyHero?.destroy(); skyFinal?.destroy();
    html.classList.remove("story-on", "is-loading");
    viewport?.setAttribute("content", viewportBefore);
    document.body.classList.remove("story-body");
    root.classList.remove("no-anim");
    window.scrollTo(0, 0);
  }

  /* ================= fallback: reduced motion or ?demo=safe ================= */
  if (reduce) {
    root.classList.add("no-anim");
    fullLog(); $(".hero-final").style.display = "none";
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { void runBoard(); io.disconnect(); } }), { threshold: .4 });
    io.observe($(".fboard")); observers.push(io);
    return cleanup;
  }

  /* ================= motion ================= */
  html.classList.add("is-loading");
  const lenis = new Lenis({ lerp: .085, wheelMultiplier: 1 });
  lenis.on("scroll", ScrollTrigger.update);
  const raf = (t: number) => lenis.raf(t * 1000);
  gsap.ticker.add(raf);
  gsap.ticker.lagSmoothing(0);
  lenis.stop();
  $$<HTMLAnchorElement>('a[href^="#"]').forEach((a) => a.addEventListener("click", (e) => {
    const id = a.getAttribute("href")!; const t = id === "#top" ? 0 : root.querySelector<HTMLElement>(id);
    if (t === null) return; e.preventDefault();
    lenis.scrollTo(t, { duration: 1.6 });
  }, on));

  const mm = gsap.matchMedia(root);
  const ctx = gsap.context(() => {
    /* ---- loader ---- */
    gsap.set(".hero-copy .ln>span, .hero-final .ln>span", { yPercent: 110 });
    gsap.set(".hc-fade", { autoAlpha: 0, y: 16 });
    gsap.set(".nav", { autoAlpha: 0, y: -20 });
    const imgs = $$<HTMLImageElement>("img[data-img]:not([loading=lazy])").filter((i) => i.src);
    let loaded = 0; const total = imgs.length + 1;
    const prog = { v: 0 }; const countEl = $("#count");
    const showCount = () => { countEl.textContent = String(Math.round(prog.v)).padStart(2, "0"); };
    const bump = () => { if (!alive) return; loaded++; gsap.to(prog, { v: loaded / total * 100, duration: .6, ease: "power2.out", overwrite: true, onUpdate: showCount }); };
    const waits = imgs.map((i) => (i.decode ? i.decode() : Promise.resolve()).catch(() => {}).then(bump));
    waits.push((document.fonts ? document.fonts.ready : Promise.resolve()).then(bump));
    const minTime = sleep(1700);
    void Promise.race([Promise.all([Promise.all(waits), minTime]), sleep(6000)]).then(() => {
      if (!alive) return;
      ctx.add(() => {
        gsap.timeline({ onComplete: () => { html.classList.remove("is-loading"); lenis.start(); ScrollTrigger.refresh(); } })
          .to(prog, { v: 100, duration: .45, ease: "power1.out", onUpdate: showCount })
          .to(".counter", { autoAlpha: 0, y: -30, duration: .5, ease: "power2.in" }, "+=.15")
          .to(".shade i", { yPercent: -101, duration: 1.5, ease: "power3.inOut" }, "-=.2")
          .to(".hero-copy .ln>span", { yPercent: 0, duration: 1.1, stagger: .09, ease: "power4.out" }, "-=.9")
          .to(".hc-fade", { autoAlpha: 1, y: 0, duration: .8, stagger: .08, ease: "power3.out" }, "-=.7")
          .to(".nav", { autoAlpha: 1, y: 0, duration: .8, ease: "power3.out" }, "<");
      });
    });

    /* ---- hero: fly through the window ---- */
    const coverScale = () => {
      const w = $(".window").getBoundingClientRect();
      const cx = w.left + w.width / 2, cy = w.top + w.height / 2;
      const sx = 2 * Math.max(cx, innerWidth - cx) / w.width;
      const sy = 2 * Math.max(cy, innerHeight - cy) / w.height;
      return Math.max(sx, sy) * 1.45;
    };
    const heroTl = gsap.timeline({ scrollTrigger: { trigger: ".hero", start: "top top", end: "+=150%", pin: true, scrub: 1, invalidateOnRefresh: true } })
      .to(".window", { scale: () => coverScale(), ease: "power2.in", duration: 1 }, 0)
      .to(".hero-copy, .clocks, .scrollhint", { autoAlpha: 0, x: -60, duration: .35, ease: "power1.in" }, 0)
      .to(".wall-shade", { autoAlpha: 0, duration: .5 }, .2);
    if (skyHero && !skyHero.failed) {
      heroTl.to(skyHero, { depth: 1, duration: 1, ease: "none", onUpdate: () => { if (!skyHero.running) skyHero.draw(); } }, 0);
    }
    heroTl.to(".hero-final .ln>span", { yPercent: 0, duration: .35, stagger: .08, ease: "power3.out" }, .7)
      .to({}, { duration: .25 });

    /* ---- statement ---- */
    gsap.to(".lede .w", { opacity: 1, stagger: .05, ease: "none", scrollTrigger: { trigger: ".lede", start: "top 78%", end: "bottom 50%", scrub: true } });
    gsap.fromTo("[data-stretch]", { "--w": 62 }, { "--w": 125, ease: "none", scrollTrigger: { trigger: "[data-stretch]", start: "top 92%", end: "top 45%", scrub: true } });
    gsap.fromTo("[data-par]", { yPercent: -9 }, { yPercent: 0, ease: "none", scrollTrigger: { trigger: ".proof figure", start: "top bottom", end: "bottom top", scrub: true } });
    gsap.from(".proof figure", { clipPath: "inset(18% 12% 18% 12%)", duration: 1.4, ease: "power3.out", scrollTrigger: { trigger: ".proof figure", start: "top 80%" } });
    $$(".rule").forEach((r, i) => {
      gsap.set(r, { "--strike": 0 }); gsap.set($(".stamp", r), { autoAlpha: 0, scale: 2.4 });
      gsap.timeline({ scrollTrigger: { trigger: r, start: "top 85%" }, delay: i * .12 })
        .to(r, { "--strike": 1, duration: .6, ease: "power2.inOut" })
        .to($(".stamp", r), { autoAlpha: 1, scale: 1, duration: .35, ease: "back.out(3)" }, "-=.05");
    });
    ScrollTrigger.create({ trigger: "#stats", start: "top 82%", once: true, onEnter: () => $$("#stats [data-count]").forEach((el, i) => later(() => countUp(el), i * 180)) });

    /* ---- city wall + peek ---- */
    $$(".wall-row").forEach((r) => {
      const d = +r.dataset.dir!;
      gsap.fromTo(r, { xPercent: d > 0 ? -28 : 0 }, { xPercent: d > 0 ? 0 : -28, ease: "none", scrollTrigger: { trigger: ".cities", start: "top bottom", end: "bottom top", scrub: .6 } });
    });
    const peek = $(".peek"), pImg = $<HTMLImageElement>("img", peek), pCap = $("figcaption", peek);
    const qx = gsap.quickTo(peek, "x", { duration: .5, ease: "power3" }), qy = gsap.quickTo(peek, "y", { duration: .5, ease: "power3" });
    let peekOn = false;
    $(".wall").addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;
      const t = (e.target as Element).closest<HTMLElement>("[data-img]");
      qx(e.clientX + 24); qy(e.clientY - peek.offsetHeight / 2);
      if (t) {
        const k = t.dataset.img as ImgKey;
        if (pImg.dataset.k !== k) { pImg.src = IMG[k]; pImg.dataset.k = k; pCap.textContent = t.textContent; }
        if (!peekOn) { peekOn = true; gsap.to(peek, { clipPath: "inset(0% 0% 0% 0%)", duration: .5, ease: "power3.out" }); }
      } else if (peekOn) { peekOn = false; gsap.to(peek, { clipPath: "inset(50% 50% 50% 50%)", duration: .4, ease: "power3.in" }); }
    }, on);
    $(".wall").addEventListener("pointerleave", () => { peekOn = false; gsap.to(peek, { clipPath: "inset(50% 50% 50% 50%)", duration: .4 }); }, on);

    /* ---- disruption ---- */
    ScrollTrigger.create({ trigger: ".fboard", start: "top 70%", once: true, onEnter: () => void runBoard() });
    ScrollTrigger.create({ trigger: ".dstats", start: "top 85%", once: true, onEnter: () => $$(".dstats [data-count]").forEach((el, i) => later(() => countUp(el, 1.8), i * 200)) });
    gsap.from(".disrupt h2", { "--w": 62, autoAlpha: 0, y: 40, duration: 1.2, ease: "power3.out", scrollTrigger: { trigger: ".disrupt", start: "top 70%" } });

    /* ---- after the booking ---- */
    ScrollTrigger.create({ trigger: ".astats", start: "top 85%", once: true, onEnter: () => $$(".astats [data-count]").forEach((el, i) => later(() => countUp(el, 1.8), i * 200)) });
    gsap.from(".after h2", { autoAlpha: 0, y: 40, duration: 1.2, ease: "power3.out", scrollTrigger: { trigger: ".after", start: "top 70%" } });

    /* ---- places: cards rise in sequence ---- */
    gsap.from(".card", { y: 90, autoAlpha: 0, duration: 1.1, stagger: .08, ease: "power3.out", scrollTrigger: { trigger: ".strip", start: "top 85%" } });

    /* ---- console ---- */
    ScrollTrigger.create({ trigger: ".console", start: "top 75%", once: true, onEnter: typeLog });

    /* ---- finale ---- */
    const mp = $<SVGPathElement>(".mark path"); const ml = mp.getTotalLength(); mp.style.strokeDasharray = String(ml); mp.style.strokeDashoffset = String(ml);
    gsap.timeline({ scrollTrigger: { trigger: ".finale", start: "top 60%" } })
      .from(".mark > span[aria-hidden]", { yPercent: 40, autoAlpha: 0, duration: 1.2, ease: "power4.out" })
      .to(mp, { strokeDashoffset: 0, duration: 1.6, ease: "power2.inOut" }, "-=.6")
      .from(".finale .tag, .finale .btn", { autoAlpha: 0, y: 20, stagger: .12, duration: .8, ease: "power3.out" }, "-=1.1");
  }, root);

  /* ---- steps: horizontal journey with a thread ---- */
  mm.add("(min-width: 900px)", () => {
    const track = $(".steps-track");
    const dist = () => track.scrollWidth - innerWidth;
    const svg = $<SVGSVGElement>(".thread"), base = $<SVGPathElement>(".thread .base"), live = $<SVGPathElement>(".thread .live"), plane = $<SVGGElement>(".thread .plane");
    let len = 1;
    function buildThread() {
      const W = track.scrollWidth, H = track.offsetHeight;
      svg.setAttribute("width", String(W)); svg.setAttribute("height", String(H)); svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
      const tr = track.getBoundingClientRect();
      const st = $$(".station").map((s) => { const b = s.getBoundingClientRect(); return [b.left - tr.left + b.width / 2, b.top - tr.top + b.height / 2]; });
      const y0 = st[0][1];
      let d = `M 0 ${y0 + 40} C ${st[0][0] * .5} ${y0 + 40} ${st[0][0] * .6} ${y0} ${st[0][0]} ${y0}`;
      for (let i = 1; i < st.length; i++) { const [xa] = st[i - 1], [xb] = st[i]; const dx = xb - xa; d += ` C ${xa + dx * .3} ${y0 - H * .075} ${xb - dx * .3} ${y0 - H * .075} ${xb} ${y0}`; }
      const last = st[st.length - 1][0]; d += ` C ${last + 200} ${y0} ${W - 200} ${y0 + 60} ${W} ${y0 + 60}`;
      base.setAttribute("d", d); live.setAttribute("d", d);
      len = live.getTotalLength();
      live.style.strokeDasharray = String(len);
    }
    buildThread();
    const scrollTween = gsap.to(track, { x: () => -dist(), ease: "none", scrollTrigger: {
      trigger: ".steps", start: "top top", end: () => "+=" + dist(), pin: true, scrub: 1, invalidateOnRefresh: true,
      onRefresh: buildThread,
      onUpdate: (self) => {
        const L = len * (.04 + self.progress * .92);
        live.style.strokeDashoffset = String(len - L);
        const p = live.getPointAtLength(L), q = live.getPointAtLength(Math.min(len, L + 2));
        plane.setAttribute("transform", `translate(${p.x} ${p.y}) rotate(${Math.atan2(q.y - p.y, q.x - p.x) * 180 / Math.PI})`);
      },
    } });
    live.style.strokeDashoffset = String(len);
    $$(".step").forEach((step) => {
      const img = $("figure img", step);
      gsap.fromTo(img, { xPercent: -6 }, { xPercent: 6, ease: "none", scrollTrigger: { trigger: step, containerAnimation: scrollTween, start: "left right", end: "right left", scrub: true } });
      gsap.from($(".ui", step), { y: 70, autoAlpha: 0, duration: .9, ease: "power3.out", scrollTrigger: { trigger: step, containerAnimation: scrollTween, start: "left 60%", toggleActions: "play none none reverse" } });
      gsap.from($("h3", step), { "--w": 62, yPercent: 30, autoAlpha: 0, duration: .9, ease: "power3.out", scrollTrigger: { trigger: step, containerAnimation: scrollTween, start: "left 70%", toggleActions: "play none none reverse" } });
    });
    return () => { live.style.strokeDashoffset = "0"; plane.removeAttribute("transform"); };
  });

  /* ---- fall into place ---- */
  mm.add("(min-width: 900px)", () => {
    const tks = $$(".tk");
    const tl = gsap.timeline({ scrollTrigger: { trigger: ".fall", start: "top top", end: "+=170%", pin: true, scrub: 1 } });
    tks.forEach((t, i) => tl.fromTo(t, { y: () => -innerHeight * 1.15, rotation: gsap.utils.random(-28, 28, 1), autoAlpha: 1 }, { y: 0, rotation: i % 2 ? .8 : -.8, ease: "power3.out", duration: 1 }, i * .45));
    tl.fromTo(".verdict", { xPercent: -50, yPercent: -50, autoAlpha: 0, scale: 2.2, rotation: -14 }, { xPercent: -50, yPercent: -50, autoAlpha: 1, scale: 1, rotation: -5, ease: "back.out(2.2)", duration: .7 }, "+=.1")
      .from(".verdict li", { autoAlpha: 0, x: 14, stagger: .12, duration: .3 }, "-=.3")
      .to({}, { duration: .4 });
  });
  mm.add("(max-width: 899px)", () => {
    $$(".tk, .verdict").forEach((t) => gsap.from(t, { y: 40, autoAlpha: 0, duration: .7, ease: "power3.out", scrollTrigger: { trigger: t, start: "top 90%" } }));
  });

  window.addEventListener("load", () => ScrollTrigger.refresh(), on);
  void document.fonts?.ready.then(() => { if (alive) ScrollTrigger.refresh(); });

  return () => {
    mm.revert();
    ctx.revert();
    gsap.ticker.remove(raf);
    gsap.ticker.lagSmoothing(500, 33);
    lenis.destroy();
    cleanup();
  };

  /** Puts the DOM the script mutates back to its first-render state (StrictMode mounts twice in dev). */
  function resetDom() {
    root.classList.remove("no-anim");
    $(".hero").classList.remove("no-webgl"); $(".finale").classList.remove("no-webgl");
    $(".hero-final").style.display = "";
    $(".alert").style.opacity = "";
    $$(".frow:not(.h)").forEach((r) => r.classList.remove("closed", "kept", "re"));
    $("#console").innerHTML = "";
    $("#count").textContent = "00";
  }
}
