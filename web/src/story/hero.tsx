import { useGSAP } from "@gsap/react";
import { useEffect, useRef, useState } from "react";

import { type BreakingReport, useReport } from "../app/Metrics";
import { fullMotion, gsap, prefersReducedMotion } from "../motion/gsap";
import { Photo } from "./media";

const SEEN = "sutra-preloader-seen";
const FLICKER = ["Rome", "Florence", "Barcelona", "Paris", "Amsterdam", "Kyoto", "Dubai"];

/** The share of the breaking-test requests SUTRA answered correctly (valid plan or proven-infeasible), from the report. */
export function measuredShare(r: BreakingReport): number | null {
  const c = r.systems.sutra?.counts;
  return c && r.requests ? Math.round(((c.valid + c.correct_infeasible) / r.requests) * 1000) / 10 : null;
}

/** H1: a number counts up to the measured share, then "SUTRA" resolves. Skippable; skipped after the first visit. */
export function Preloader({ onDone }: { onDone: () => void }) {
  const report = useReport<BreakingReport>("breaking_test.json");
  const root = useRef<HTMLDivElement>(null);
  const num = useRef<HTMLSpanElement>(null);
  const title = useRef<HTMLSpanElement>(null);
  const [hidden, setHidden] = useState(() => {
    try { return sessionStorage.getItem(SEEN) === "1"; } catch { return false; }
  });

  const finish = () => {
    try { sessionStorage.setItem(SEEN, "1"); } catch { /* storage may be blocked: the preloader simply replays */ }
    setHidden(true);
    onDone();
  };

  useEffect(() => { if (hidden) onDone(); }, [hidden, onDone]);
  useEffect(() => { if (report.state === "missing") finish(); }, [report.state]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const skip = () => finish();
    window.addEventListener("keydown", skip);
    return () => window.removeEventListener("keydown", skip);
  }); // eslint-disable-line react-hooks/exhaustive-deps

  useGSAP(() => {
    if (hidden || report.state !== "ready") return;
    const target = measuredShare(report.data);
    if (target === null || prefersReducedMotion()) { finish(); return; }
    const state = { v: 0 };
    const tl = gsap.timeline({ onComplete: finish });
    tl.fromTo(num.current, { fontSize: "4vw", y: "30vh" }, { fontSize: "10vw", y: 0, duration: 3.7, ease: "power2.inOut" }, 0)
      .to(state, { v: target, duration: 3.7, ease: "power2.inOut", onUpdate: () => { if (num.current) num.current.textContent = state.v.toFixed(1); } }, 0)
      .to(".pre-caption", { opacity: 1, duration: 0.5 }, 3.2)
      .to(num.current, { opacity: 0, duration: 0.4 }, 4.1)
      .to(title.current, { duration: 1.2, scrambleText: { text: "SUTRA", chars: "SUTRA0123456789", speed: 0.6 } }, 4.5)
      .to(root.current, { yPercent: -100, duration: 0.9, ease: "expo.inOut" }, 6.2);
  }, { scope: root, dependencies: [report.state, hidden] });

  if (hidden) return null;
  return (
    <div ref={root} className="pre" role="status" aria-label="Loading SUTRA. Press any key to skip.">
      <span ref={num} className="pre-num code" aria-hidden="true">0.0</span>
      <span ref={title} className="pre-title" aria-hidden="true" />
      <p className="pre-caption code">of 50 hard synthetic requests answered correctly by SUTRA · simulated · eval/reports</p>
      <button type="button" className="pre-skip code" onClick={finish}>SKIP</button>
    </div>
  );
}

/** H2: "SU | TRA" splits, a window opens, destinations flicker through it, then it fills the screen. */
export function Hero({ go }: { go: boolean }) {
  const root = useRef<HTMLElement>(null);
  const [step, setStep] = useState(FLICKER.length); // index of the photo shown in the window

  useGSAP(() => {
    if (!go) return;
    const win = root.current?.querySelector<HTMLElement>(".hero-win");
    const full = root.current?.querySelector<HTMLElement>(".hero-full");
    if (!win || !full || !root.current) return;
    if (!fullMotion()) {
      gsap.set(".hero-word", { opacity: 0 });
      gsap.set(full, { clipPath: "inset(0px)" });
      gsap.set(".hero-end", { opacity: 1 });
      setStep(FLICKER.length);
      return;
    }
    const tl = gsap.timeline();
    tl.fromTo(".hero-word", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.9, ease: "power3.out" })
      .to(win, { width: "0.86em", duration: 0.5, ease: "power3.out" }, 1.7)
      .to(win, { width: "2.6em", duration: 2.6, ease: "power2.inOut" }, 1.9);
    FLICKER.forEach((_, i) => tl.call(() => setStep(i), undefined, 1.7 + i * 0.35));
    tl.call(() => setStep(FLICKER.length), undefined, 4.3);
    tl.add(() => {
      const s = root.current!.getBoundingClientRect(), r = win.getBoundingClientRect();
      gsap.fromTo(full, { clipPath: `inset(${r.top - s.top}px ${s.right - r.right}px ${s.bottom - r.bottom}px ${r.left - s.left}px)` },
        { clipPath: "inset(0px)", duration: 0.9, ease: "expo.inOut" });
      gsap.to(".hero-word", { opacity: 0, duration: 0.3 });
      gsap.to(".hero-end", { opacity: 1, y: 0, duration: 0.7, delay: 0.7, ease: "power3.out" });
    }, 4.3);
  }, { scope: root, dependencies: [go] });

  return (
    <section ref={root} className="hero" aria-label="SUTRA">
      <h1 className="hero-word">
        <span>SU</span>
        <span className="hero-win" aria-hidden="true"><Photo label={FLICKER[step] ?? "Clouds"} className="hero-win-photo" /></span>
        <span>TRA</span>
      </h1>
      <div className="hero-full"><Photo label="Clouds" className="hero-full-photo" /></div>
      <div className="hero-end">
        <p className="hero-title">SUTRA</p>
        <p className="hero-tag">Complex trips, compiled and kept alive.</p>
      </div>
    </section>
  );
}

/** W1 (SVG-filter fallback form): the wordmark warps like liquid rubber around the pointer and springs back.
 *  Idle means no motion. Disabled in safe mode and for reduced motion. */
export function Liquid({ text }: { text: string }) {
  const svg = useRef<SVGSVGElement>(null);
  const disp = useRef<SVGFEDisplacementMapElement>(null);

  useEffect(() => {
    if (!fullMotion() || !svg.current || !disp.current) return;
    const el = svg.current, map = disp.current;
    let last = { x: 0, y: 0, t: 0 };
    const move = (e: PointerEvent) => {
      const dt = Math.max(1, e.timeStamp - last.t);
      const speed = Math.min(60, (Math.hypot(e.clientX - last.x, e.clientY - last.y) / dt) * 40);
      last = { x: e.clientX, y: e.clientY, t: e.timeStamp };
      gsap.killTweensOf(map);
      gsap.to(map, { attr: { scale: speed }, duration: 0.15, onComplete: () => { gsap.to(map, { attr: { scale: 0 }, duration: 0.6, ease: "elastic.out(1, 0.4)" }); } });
    };
    el.addEventListener("pointermove", move);
    return () => el.removeEventListener("pointermove", move);
  }, []);

  return (
    <svg ref={svg} className="liquid" viewBox="0 0 1000 220" role="img" aria-label={text}>
      <defs>
        <filter id="liquid-f" x="-5%" y="-20%" width="110%" height="140%">
          <feTurbulence type="fractalNoise" baseFrequency="0.012 0.04" numOctaves="2" result="n" />
          <feDisplacementMap ref={disp} in="SourceGraphic" in2="n" scale="0" xChannelSelector="R" yChannelSelector="G" />
        </filter>
      </defs>
      <text x="500" y="170" textAnchor="middle" filter="url(#liquid-f)" className="liquid-text">{text}</text>
    </svg>
  );
}
