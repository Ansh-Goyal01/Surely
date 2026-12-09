/* How it works: the engine, shown rather than told. A pipeline you can step through (each stage opens a live preview
   of what it produced for the demo request), the three options as a deck you can deal, the fourteen checks as a
   list that arrives, a repair you can flip through, the after-booking results counting up, the recorded MCP
   session, and the evidence the team tested against. Every figure reads FIG or the planner's real output. */
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";

import { Metrics } from "../app/Metrics";
import { Evidence } from "../app/workspace/Evidence";
import "../app/workspace/workspace.css";
import { FIG } from "../landing/figures";
import { IMG, OPTIONS, RepairStrip, Seal, Telex, TowerWindow, useReducedMotion } from "../landing/parts";
import { CITE } from "../story/content";
import AnimatedList from "../vendor/reactbits/AnimatedList";
import BlurText from "../vendor/reactbits/BlurText";
import CardSwap, { Card } from "../vendor/reactbits/CardSwap";
import CountUp from "../vendor/reactbits/CountUp";
import Grainient from "../vendor/reactbits/Grainient";
import SplitText from "../vendor/reactbits/SplitText";
import Stack from "../vendor/reactbits/Stack";
import { ValueCalculator } from "./ValueCalculator";
import "./views.css";

/* ---------------- the pipeline ---------------- */

const STAGES: { id: string; name: string; line: string; preview: () => ReactNode }[] = [
  { id: "read", name: "Read", line: "A language model reads the request, and only reads it.", preview: () => (
    <div className="hw-prev">
      <p className="hw-quote">“Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food”</p>
      <ul className="hw-chips">
        {[["Travellers", "2 adults"], ["From", "Delhi", true], ["Dates", "10 Jun 2027 · 10 nights", true], ["Cities", "Rome · Florence · Barcelona"],
          ["Budget", "₹4,00,000"], ["Interests", "food, museums"], ["Hotels", "3★ or better", true]].map(([k, v, assumed]) => (
          <li key={k as string} className={assumed ? "assumed" : ""}><span>{k}</span><b>{v}</b>{assumed && <i>assumed</i>}</li>))}
      </ul>
    </div>) },
  { id: "search", name: "Search", line: "Every flight, hotel and activity that could fit is pulled from the TBO inventory.", preview: () => (
    <div className="hw-prev hw-counts">
      <div><CountUp to={1262} separator="," duration={1.2} /><span>flights</span></div>
      <div><CountUp to={12} duration={1} /><span>hotels</span></div>
      <div><CountUp to={24} duration={1} /><span>activities</span></div>
    </div>) },
  { id: "solve", name: "Solve", line: "A constraint solver (OR-Tools CP-SAT) builds three trips that differ in a way people feel.", preview: () => (
    <div className="hw-prev">
      <ul className="hw-opts">{OPTIONS.map((o) => <li key={o.name}><b>{o.name}</b><span>{o.price}</span><small>{o.route}</small></li>)}</ul>
      <p className="hw-note">3 valid trips in 1.3 s on a laptop.</p>
    </div>) },
  { id: "check", name: "Check", line: "A separate checker re-reads every time and price before anyone sees a plan.", preview: () => (
    <div className="hw-prev hw-checkrow">
      <Seal>14/14</Seal>
      <ul>{["Istanbul connection 112 min, minimum 75", "Florence check-in 22:11, opens 15:00", "₹3,34,940 of ₹4,00,000", "Home in Delhi on 20 June"].map((c, i) => (
        <motion.li key={c} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.12 * i }}><i aria-hidden="true">✓</i>{c}</motion.li>))}</ul>
    </div>) },
  { id: "book", name: "Book", line: "An approved trip is booked through TBO's APIs; booking needs a person's approval.", preview: () => (
    <div className="hw-prev">
      <ul className="hw-docs">
        {[["Flight", "DEL → DXB", "PNR S000011"], ["Flight", "DXB → FLR", "PNR S000022"], ["Hotel", "Hotel Grand Florence", "HC000035"], ["Hotel", "Hotel Meridian Barcelona", "HC000002"], ["Hotel", "Hotel Grand Paris", "HC000044"]].map(([k, v, r]) => (
          <li key={r}><span>{k}</span><b>{v}</b><small>{r}</small></li>))}
      </ul>
      <p className="hw-note">The Mehra family’s trip, booked 15 December 2026 on the mock TBO platform.</p>
    </div>) },
  { id: "watch", name: "Watch", line: "Until the traveller is home, each booking is checked on a schedule set by its risk.", preview: () => (
    <div className="hw-prev">
      <table className="hw-cadence"><tbody>
        {[["More than 120 days away", "every 14 days"], ["46 to 120 days", "weekly"], ["15 to 45 days", "every 3 days"], ["14 days or fewer", "daily"]].map(([a, b]) => <tr key={a}><th>{a}</th><td>{b}</td></tr>)}
      </tbody></table>
      <p className="hw-note">Same-day connections are checked twice as often. {FIG.watch.fewerCallsPct}% fewer paid calls than checking daily.</p>
    </div>) },
];

function Pipeline() {
  const reduce = useReducedMotion();
  const [at, setAt] = useState(0);
  const [held, setHeld] = useState(false);
  useEffect(() => {
    if (reduce || held) return;
    const t = window.setTimeout(() => setAt((i) => (i + 1) % STAGES.length), 4600);
    return () => window.clearTimeout(t);
  }, [at, held, reduce]);
  const s = STAGES[at];
  return (
    <div className="hw-pipe" onPointerEnter={() => setHeld(true)} onPointerLeave={() => setHeld(false)} onFocus={() => setHeld(true)}>
      <div className="hw-rail" role="tablist" aria-label="Stages">
        <svg className="hw-rail-line" viewBox="0 0 1000 8" preserveAspectRatio="none" aria-hidden="true">
          <line x1="0" y1="4" x2="1000" y2="4" className="bg" />
          <motion.line x1="0" y1="4" x2="1000" y2="4" className="fg" initial={false} animate={{ pathLength: (at + 0.5) / STAGES.length }} transition={{ duration: 0.7, ease: [0.2, 0.7, 0.2, 1] }} />
        </svg>
        {STAGES.map((st, i) => (
          <button key={st.id} type="button" role="tab" aria-selected={i === at} className={`hw-node ${i <= at ? "done" : ""} ${i === at ? "on" : ""}`}
            onClick={() => { setAt(i); setHeld(true); }}>
            <span className="hw-dot">{i + 1}</span><span className="hw-name">{st.name}</span>
          </button>))}
      </div>
      <AnimatePresence mode="wait">
        <motion.div key={s.id} className="hw-stage" role="tabpanel" aria-label={s.name}
          initial={reduce ? false : { opacity: 0, y: 14, filter: "blur(6px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          exit={reduce ? undefined : { opacity: 0, y: -10, filter: "blur(4px)" }} transition={{ duration: 0.35 }}>
          <div className="hw-stage-copy"><h3>{s.name}</h3><p>{s.line}</p></div>
          {s.preview()}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

/* ---------------- the three options as a deck ---------------- */

function OptionCard({ o }: { o: (typeof OPTIONS)[number] }) {
  return (
    <article className={`hw-card hw-card-${o.tone}`}>
      <img src={IMG(o.photos[0])} alt="" draggable={false} />
      <div className="hw-card-body">
        <div className="hw-card-top"><h4>{o.name}</h4><Seal small>14/14</Seal></div>
        <p className="hw-card-price">{o.price}<small>{o.per}</small></p>
        <p className="hw-card-route">{o.route}</p>
        <p className="hw-card-note">{o.note}</p>
      </div>
    </article>
  );
}

/* ---------------- the fourteen checks ---------------- */

const CHECKS: [string, string, string][] = [
  ["H1", "A booked hotel for every night", "10 nights, each in the city of a booked hotel"],
  ["H2", "Connections meet the airport minimum", "Istanbul: 112 minutes, minimum 75"],
  ["H3", "Check-in after landing and the transfer", "Florence: ready 22:11, check-in opens 15:00"],
  ["H4", "Activities open, inside the stay, no overlaps", "10 activities"],
  ["H5", "Total inside the budget", "₹3,34,940 of ₹4,00,000"],
  ["H6", "Rooms fit the travellers", "Every room sleeps 2"],
  ["H7", "Seats and rooms available when quoted", "Available"],
  ["H8", "Home by the last day", "Leaves 10 June, home 20 June"],
  ["H9", "Nights per city within bounds", "Florence 5, Barcelona 2, Rome 3"],
  ["H10", "Every must-visit city included", "Rome, Florence, Barcelona"],
  ["H11", "Times add up across time zones", "Re-computed in each local zone"],
  ["H12", "Every price equals the inventory", "Total re-added: ₹3,34,940"],
  ["X1", "Hotel stars meet the minimum", "Every hotel 3★ or better"],
  ["X2", "Required activities are scheduled", "Scheduled"],
];

export default function HowItWorks() {
  const reduce = useReducedMotion();
  const w = FIG.watch;
  const deck = OPTIONS.map((o) => <OptionCard key={o.name} o={o} />);

  return (
    <div className="lp hw view">
      <header className="view-head view-head-dark">
        <div className="view-bg" aria-hidden="true">
          <Grainient colors={["#0d1d18", "#1f3a31", "#6b5124", "#12241e"]} type="radial" speed={0.25} grainAmount={0.08} contrast={1.05} interactive={!reduce} intro={!reduce} />
        </div>
        <div className="lp-wrap view-head-in">
          <SplitText text="How Surely works" tag="h1" className="view-title" textAlign="left" splitType="chars" effect="rise" trigger="load" delay={28} duration={0.9} />
          <p className="view-lead">From a sentence typed by an agent to a trip that is booked, proved and watched until the traveller is home.
            Step through it below; every value is what the engine produced for one real request.</p>
          <dl className="view-facts">
            <div><dt>Checks on every plan</dt><dd><CountUp to={14} duration={1.2} /></dd></div>
            <div><dt>Three trips, laptop time</dt><dd><CountUp to={1.3} decimals={1} duration={1.2} suffix=" s" /></dd></div>
            <div><dt>Changes caught in time</dt><dd><CountUp to={w.caught} duration={1.4} />/{w.events}</dd></div>
            <div><dt>Fewer paid API calls</dt><dd><CountUp to={w.fewerCallsPct} duration={1.4} suffix="%" /></dd></div>
          </dl>
        </div>
      </header>

      <section className="view-sec">
        <div className="lp-wrap">
          <div className="lp-head"><BlurText text="From request to watched trip" className="view-h2" animateBy="words" delay={80} /><p>Six stages. Only the first uses a language model.</p></div>
          <Pipeline />
        </div>
      </section>

      <section className="view-sec view-sec-surface">
        <div className="lp-wrap lp-split">
          <div className="lp-head">
            <BlurText text="Three trips, not one" className="view-h2" animateBy="words" delay={80} />
            <p>The solver is asked for the cheapest trip, the richest one and the easiest to change, then made to keep them
              genuinely different: another route, other hotels, other bookings. Drag the top card away to deal the next.</p>
            <Link className="btn" to="/planner" state={{ request: "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food" }}>Plan this request</Link>
          </div>
          <div className="hw-deck"><Stack cards={deck} layout="deck" visible={3} spread={18} tilt={3} radius={22} frame={0} sendToBackOnClick autoplay={!reduce} autoplayDelay={3800} pauseOnHover /></div>
        </div>
      </section>

      <section className="view-sec">
        <div className="lp-wrap lp-split">
          <div className="lp-head">
            <BlurText text="Fourteen checks before anyone sees it" className="view-h2" animateBy="words" delay={80} />
            <p>The checker shares no constraint code with the solver. A plan that fails one rule is never shown; it is
              re-solved. Twelve rules hold for every trip, two are the customer’s own.</p>
            <p className="lp-small">For contrast, GPT-4 alone met every constraint in 0.6% of plans on TravelPlanner, a published benchmark
              with its own data (<a href={CITE.travelPlanner} target="_blank" rel="noreferrer">published, not ours</a>).</p>
          </div>
          <AnimatedList theme="light" accentColor="#9c7633" width="100%" maxHeight={460} animation="slide" stagger={0.04} selectOnHover
            items={CHECKS.map(([id, rule, detail]) => ({ id, icon: <span className="hw-id">{id}</span>, title: rule, description: detail, meta: <span className="hw-tick">✓</span> }))} />
        </div>
      </section>

      <section className="view-sec view-sec-surface">
        <div className="lp-wrap lp-split lp-split-rev">
          <div className="hw-swap">
            <CardSwap width={460} height={330} cardDistance={46} verticalDistance={52} delay={4200} autoplay={!reduce} pauseOnHover theme="light" skewAmount={4}>
              <Card customClass="hw-swap-card"><p className="hw-swap-kicker">1 · Booked months ahead</p><h4>Rome · Paris · Amsterdam</h4>
                <ol className="hw-mini">{[["Delhi → Rome", "flight"], ["Rome", "3 nights"], ["Rome → Paris", "train"], ["Paris", "2 nights"], ["Amsterdam", "2 nights"]].map(([a, b]) => <li key={a}><b>{a}</b><span>{b}</span></li>)}</ol></Card>
              <Card customClass="hw-swap-card hw-swap-alert"><p className="hw-swap-kicker">2 · Alert, 10 June 2027</p><h4>Paris closed 15 to 17 June</h4>
                <p className="lp-telegram">The Rome → Paris train and both nights in Paris are affected. Everything else on the trip still works.</p></Card>
              <Card customClass="hw-swap-card hw-swap-fix"><p className="hw-swap-kicker">3 · Repaired: Paris swapped for Florence</p><RepairStrip /></Card>
            </CardSwap>
          </div>
          <div className="lp-head">
            <BlurText text="Repairs that keep what is booked" className="view-h2" animateBy="words" delay={80} />
            <p>When a city closes, booked items are locked and only what broke is re-solved, with every penalty priced. In a
              simulated Paris closure, all {FIG.impact.affected} affected trips were kept, with {FIG.impact.keptPct}% of their value.</p>
            <dl className="lp-pair">
              <div><dt>Penalties with Surely</dt><dd>₹{FIG.impact.surelyLakh} lakh</dd></div>
              <div><dt>With cancel and refund</dt><dd>₹{FIG.impact.cancelCrore} crore</dd></div>
            </dl>
          </div>
        </div>
      </section>

      <section className="view-sec lp-dark">
        <div className="lp-wrap">
          <div className="lp-head lp-head-wide">
            <BlurText text="After the booking" className="view-h2" animateBy="words" delay={80} />
            <p>TBO’s APIs do not push changes, so Surely checks each booking on a schedule set by its risk and turns every retime,
              failed reconfirmation or price drop into a fix that is already priced and checked. Results from {w.trips} simulated trips:</p>
          </div>
          <dl className="lp-figures hw-figures">
            <div><dt>Supplier changes caught before the travel day</dt><dd><CountUp to={w.caught} duration={1.6} />/{w.events}</dd></div>
            <div><dt>Penalties avoided against cancel and refund</dt><dd>₹<CountUp to={w.avoidedLakh} decimals={1} duration={1.6} />L</dd></div>
            <div><dt>Found in hotel price drops</dt><dd>₹<CountUp to={w.savedLakh} decimals={1} duration={1.6} />L</dd></div>
            <div><dt>Fewer paid API calls than checking daily</dt><dd><CountUp to={w.fewerCallsPct} duration={1.6} />%</dd></div>
          </dl>
          <div className="hw-tower"><TowerWindow /></div>
          <p className="hw-cta"><Link className="btn hw-btn-light" to="/watch">Open the live trips</Link><span>All figures are simulated on synthetic inventory.</span></p>
        </div>
      </section>

      <section className="view-sec vc-sec">
        <div className="lp-wrap">
          <div className="lp-head lp-head-wide">
            <BlurText text="What it is worth to TBO" className="view-h2" animateBy="words" delay={80} />
            <p>Choose the size of a book of complex trips. Every rate comes from the simulation above; only the minutes an
              agent spends on a change by hand are your own estimate.</p>
          </div>
          <ValueCalculator />
        </div>
      </section>

      <section className="view-sec">
        <div className="lp-wrap lp-split">
          <div className="lp-head">
            <BlurText text="Open to AI assistants, closed to unapproved bookings" className="view-h2" animateBy="words" delay={60} />
            <p>Every step is an MCP tool, so Claude, ChatGPT or an agency’s own assistant can plan a trip and propose a repair.
              Booking or changing anything needs a one-time approval that only a person can issue.</p>
          </div>
          <Telex />
        </div>
      </section>

      <section className="view-sec view-sec-surface hw-evidence">
        <div className="lp-wrap">
          <div className="lp-head lp-head-wide">
            <BlurText text="Test it yourself" className="view-h2" animateBy="words" delay={80} />
            <p>Type something impossible and watch the solver prove it, then read how every number on this platform was produced.</p>
          </div>
          <div className="ws-shell hw-ev"><Evidence /><Metrics /></div>
        </div>
      </section>
    </div>
  );
}
