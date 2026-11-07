import { useGSAP } from "@gsap/react";
import { useRef } from "react";

import { type BreakingReport, useReport } from "../app/Metrics";
import { fullMotion, gsap, ScrollTrigger } from "../motion/gsap";
import { measuredShare } from "./hero";
import { ContourBg, Photo } from "./media";

/** S1: fly through an aeroplane window. Pinned and scrubbed; the frame scales out of view. */
export function FlyThrough() {
  const root = useRef<HTMLElement>(null);
  useGSAP(() => {
    if (!fullMotion()) return;
    gsap.timeline({ scrollTrigger: { trigger: root.current, pin: true, scrub: 1, start: "top top", end: "+=200%" } })
      .to(".s1-frame", { scale: 9, transformOrigin: "50% 50%", ease: "none" }, 0)
      .to(".s1-sky", { scale: 1.15, ease: "none" }, 0)
      .to(".s1-cap", { opacity: 0, ease: "none", duration: 0.2 }, 0)
      .fromTo(".s1-final", { opacity: 0 }, { opacity: 1, ease: "none", duration: 0.25 }, 0.75);
  }, { scope: root });
  return (
    <section ref={root} className="s1" aria-label="From the request">
      <Photo label="Clouds" className="s1-sky" />
      <svg className="s1-frame" viewBox="0 0 400 300" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
        <defs><mask id="s1-hole"><rect width="400" height="300" fill="white" /><rect x="130" y="40" width="140" height="220" rx="70" fill="black" /></mask>
          <radialGradient id="s1-wall"><stop offset="0" stopColor="#722F37" /><stop offset="1" stopColor="#5A242B" /></radialGradient></defs>
        <rect width="400" height="300" fill="url(#s1-wall)" mask="url(#s1-hole)" />
        <rect x="122" y="32" width="156" height="236" rx="78" fill="none" stroke="#F8F4E7" strokeWidth="12" />
        <rect x="132" y="42" width="136" height="216" rx="68" fill="none" stroke="#D7A7B1" strokeWidth="3" />
      </svg>
      <p className="s1-cap s1-tl code">From the request</p>
      <p className="s1-cap s1-br">to a trip that can actually exist.</p>
      <p className="s1-final">Chatbots guess trips. SUTRA proves them.</p>
    </section>
  );
}

const LINES = ["CHATBOTS GUESS TRIPS.", "SUTRA PROVES THEM."];
const CHECKS = [
  "H2 a connection shorter than the airport's minimum connection time",
  "H5 a total price above the stated budget",
  "H4 an activity booked on a day the venue is closed",
];

/** T1: solid blocks retract line by line to reveal the headline; the checker's hard rules are struck and stamped. */
export function BlockWipe() {
  const root = useRef<HTMLElement>(null);
  const report = useReport<BreakingReport>("breaking_test.json");
  const share = report.state === "ready" ? measuredShare(report.data) : null;
  useGSAP(() => {
    if (!fullMotion()) return;
    const tl = gsap.timeline({ scrollTrigger: { trigger: root.current, start: "top 70%", once: true } });
    tl.set(".wipe-text", { opacity: 1 })
      .fromTo(".wipe-block", { scaleX: 1, transformOrigin: "right" }, { scaleX: 0, duration: 0.55, stagger: 0.12, ease: "power3.inOut" })
      .from(".viol", { opacity: 0, y: 12, stagger: 0.15, duration: 0.4, ease: "power3.out" })
      .from(".viol-strike", { drawSVG: "0%", stagger: 0.15, duration: 0.4 })
      .from(".viol .stamp", { scale: 2.2, opacity: 0, stagger: 0.15, duration: 0.35, ease: "back.out(1.4)" });
  }, { scope: root });
  return (
    <section ref={root} className="t1" aria-label="Chatbots guess trips. SUTRA proves them.">
      <h2 className="t1-head">{LINES.map((l) => (
        <span key={l} className="wipe-line"><span className="wipe-text">{l}</span><i className="wipe-block" aria-hidden="true" /></span>))}</h2>
      <Photo label="Departures" className="t1-photo" />
      <p className="code t1-lead">Rules an itinerary must satisfy. SUTRA's checker enforces all twelve (H1–H12) and refuses any plan that breaks one:</p>
      <ul className="viols">{CHECKS.map((c) => (
        <li key={c} className="viol code"><span>{c}</span>
          <svg viewBox="0 0 100 4" preserveAspectRatio="none" className="viol-strike" aria-hidden="true"><path d="M0 2 H100" stroke="#722F37" strokeWidth="3" fill="none" /></svg>
          <span className="stamp stamp-ink">REFUSED</span></li>))}</ul>
      <div className="evidence">
        <p className="ev"><b>0.6%</b><span className="code">GPT-4 alone, fully valid plans, TravelPlanner benchmark. Published, not ours.</span></p>
        <p className="ev"><b>44.4%</b><span className="code">Best multi-agent LLM system at ICLR 2026. Published, not ours.</span></p>
        <p className="ev ev-ours"><b>{share === null ? "—" : `${share}%`}</b>
          <span className="code">{share === null ? "Our breaking-test report is not available." :
            `SUTRA on ${report.state === "ready" ? report.data.requests : 50} hard synthetic requests (valid plan or proven infeasible). Measured by us, simulated inventory: eval/reports/breaking_test.json. The LLM-only baseline has not been run, so no like-for-like claim is made.`}</span></p>
      </div>
    </section>
  );
}

const WALL = [
  ["PARIS", "ROME", "FLORENCE", "BARCELONA"], ["AMSTERDAM", "PRAGUE", "VIENNA", "ISTANBUL"], ["DUBAI", "BALI", "KYOTO", "SINGAPORE"],
  ["BARCELONA", "PARIS", "KYOTO", "ROME"], ["VIENNA", "FLORENCE", "BALI", "AMSTERDAM"], ["ISTANBUL", "SINGAPORE", "PRAGUE", "DUBAI"],
];
const STYLES = ["wall-solid", "wall-outline", "wall-mid"];

/** R1: giant city names scroll as alternating marquees; scroll speed makes them run faster. (No edge warp: static fallback.) */
export function CityWall() {
  const root = useRef<HTMLElement>(null);
  useGSAP(() => {
    if (!fullMotion()) return;
    const tweens = gsap.utils.toArray<HTMLElement>(".wall-strip", root.current).map((el, i) =>
      gsap.fromTo(el, { xPercent: i % 2 ? -50 : 0 }, { xPercent: i % 2 ? 0 : -50, duration: 28 + i * 3, ease: "none", repeat: -1 }));
    ScrollTrigger.create({ trigger: root.current, start: "top bottom", end: "bottom top", onUpdate: (self) => {
      const boost = 1 + Math.min(4, Math.abs(self.getVelocity()) / 400);
      tweens.forEach((t) => { gsap.to(t, { timeScale: boost, duration: 0.3, overwrite: true }); gsap.to(t, { timeScale: 1, duration: 1, delay: 0.3 }); });
    } });
  }, { scope: root });
  return (
    <section ref={root} className="wall" aria-label="Cities SUTRA can plan">
      {WALL.map((row, i) => (
        <div key={i} className="wall-row" aria-hidden="true">
          <div className={`wall-strip ${STYLES[i % 3]}`}>{[...row, ...row, ...row, ...row].map((c, j) => <span key={j}>{c}</span>)}</div>
        </div>))}
      <p className="wall-cap code">Complex, multi-city trips are where advisors win.</p>
    </section>
  );
}

const STAGES = [
  ["01", "Compile", "A request in plain words becomes a typed TripSpec you confirm."],
  ["02", "Solve", "CP-SAT builds only itineraries that satisfy every hard constraint."],
  ["03", "Guard", "Disruptions are matched to bookings by severity and money at risk."],
  ["04", "Repair", "Booked items are locked and the cheapest valid fix is solved."],
  ["05", "Headless", "Every step is an MCP tool; actions need an approval token."],
];
const SNAKE = "M50 0 C90 30 90 60 50 80 S10 130 50 160 S90 210 50 240 S10 290 50 320 S90 370 50 400";

/** R2: a thick thread draws down the page as you scroll; five stage cards land in its bays. */
export function ThreadSnake() {
  const root = useRef<HTMLElement>(null);
  useGSAP(() => {
    if (!fullMotion()) return;
    const path = root.current!.querySelector<SVGPathElement>(".snake-path")!;
    gsap.fromTo(path, { drawSVG: "0%" }, { drawSVG: "100%", ease: "none",
      scrollTrigger: { trigger: ".snake-body", start: "top 60%", end: "bottom 60%", scrub: 0.8 } });
    gsap.to(".snake-dot", { ease: "none", motionPath: { path, align: path, alignOrigin: [0.5, 0.5] },
      scrollTrigger: { trigger: ".snake-body", start: "top 60%", end: "bottom 60%", scrub: 0.8 } });
    gsap.utils.toArray<HTMLElement>(".snake-card", root.current).forEach((card) =>
      gsap.from(card, { opacity: 0, y: 40, duration: 0.6, ease: "power3.out", scrollTrigger: { trigger: card, start: "top 80%" } }));
  }, { scope: root });
  return (
    <section ref={root} className="snake" aria-label="Five steps, one thread">
      <div className="panel-dark"><p>Five steps. One thread.</p></div>
      <div className="snake-body">
        <ContourBg />
        <svg className="snake-svg" viewBox="0 0 100 400" preserveAspectRatio="xMidYMin slice" aria-hidden="true">
          <path className="snake-path" d={SNAKE} fill="none" stroke="#722F37" strokeWidth="8" strokeLinecap="round" />
          <path d={SNAKE} fill="none" stroke="#D7A7B1" strokeWidth="0.4" strokeLinecap="round" />
        </svg>
        <i className="snake-dot" aria-hidden="true" />
        {STAGES.map(([n, title, text], i) => (
          <article key={n} className={`snake-card ${i % 2 ? "right" : "left"}`} style={{ top: `${6 + i * 19}%` }}>
            <span className="code">{n}</span><h3>{title}</h3><p>{text}</p>
          </article>))}
      </div>
      <div className="panel-dark"><p>Every trip, provably possible.</p></div>
    </section>
  );
}

const TICKETS: [string, string, string][] = [
  ["FLIGHT", "DEL → FCO", "outline"], ["HOTEL", "Rome · 3 nights", "rose"], ["TRANSFER", "FCO → hotel", "outline"],
  ["ACTIVITY", "Museum tour · Tuesday", "rose"],
];

/** R3: example tickets fall onto a stack, then the proof card lands last. (Illustrative example, synthetic.) */
export function TicketsFall() {
  const root = useRef<HTMLElement>(null);
  useGSAP(() => {
    if (!fullMotion()) return;
    const tl = gsap.timeline({ scrollTrigger: { trigger: root.current, pin: true, scrub: 1, start: "top top", end: "+=300%" } });
    gsap.utils.toArray<HTMLElement>(".tk", root.current).forEach((el, i) =>
      tl.fromTo(el, { y: "-120vh", rotation: gsap.utils.random(-14, 14) }, { y: 0, rotation: [-8, 6, -12, 4, 0][i], ease: "back.out(1.4)", duration: 1 }, i * 0.9));
    tl.from(".tk-end", { yPercent: 100, duration: 1 }, ">");
  }, { scope: root });
  return (
    <section ref={root} className="tk-wrap" aria-label="Watch the trip fall into place">
      <h2 className="tk-head">WATCH THE TRIP FALL INTO PLACE</h2>
      <div className="tk-stack">
        {TICKETS.map(([k, t, tone]) => <div key={k} className={`tk tk-${tone}`}><span className="code">{k}</span><b>{t}</b></div>)}
        <div className="tk tk-proof">
          <span className="code">PROOF CARD</span>
          <ul className="code">{["H1 continuity", "H2 connections", "H3 check-in", "H5 budget", "H12 prices"].map((c) => <li key={c}>✓ {c}</li>)}</ul>
          <span className="stamp stamp-rose">CHECKED</span>
        </div>
      </div>
      <p className="tk-end">Every piece checked against live inventory before you see it. Example itinerary, synthetic.</p>
    </section>
  );
}
