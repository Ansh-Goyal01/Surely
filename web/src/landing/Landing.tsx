/* The Surely landing page: a multi-city trip planner and after-booking desk for TBO travel agents.
   Built on tasteskill's software plan (one section per screen, the real product UI in every section, one effect,
   one dealt moment) with the travel-desk materials from theme.css. Every figure comes from FIG (landing.test.ts
   checks it against eval/reports). The hero's ground is React Bits' GradientWaves. */
import { type CSSProperties, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import GradientWaves from "../vendor/reactbits/GradientWaves";
import { CITE, LOG } from "../story/content";
import { FIG } from "./figures";
import "./landing.css";

const IMG = (name: string) => `/images/sutra/${name}.jpg`;

function useReducedMotion(): boolean {
  const [reduce, setReduce] = useState(() => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const on = () => setReduce(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return reduce;
}

/* ---------------------------------------------------------------------------------------------------------------
   Product UI, drawn as live HTML in the app's own materials (the same documents the planner and control tower use)
   --------------------------------------------------------------------------------------------------------------- */

function Seal({ children, small = false }: { children: React.ReactNode; small?: boolean }) {
  return <span className={`lp-seal ${small ? "lp-seal-sm" : ""}`} aria-label={`Proved: ${String(children)}`}>{children}</span>;
}

function Pass({ from, to, fromCity, toCity, dep, arr, day, note }: { from: string; to: string; fromCity: string; toCity: string; dep: string; arr: string; day: string; note: string }) {
  return (
    <div className="lp-pass">
      <div className="lp-pass-main">
        <div><b>{from}</b><span>{fromCity}</span><i>{dep}</i></div>
        <svg viewBox="0 0 64 16" aria-hidden="true"><path d="M2 12 Q32 -4 62 12" /><path d="M56 6 l6 6 -8 1" /></svg>
        <div><b>{to}</b><span>{toCity}</span><i>{arr}</i></div>
      </div>
      <div className="lp-pass-stub"><span>{day}</span><span>{note}</span><span className="lp-barcode" aria-hidden="true" /></div>
    </div>
  );
}

function PlannerWindow() {
  return (
    <div className="lp-window" aria-label="The Surely planner, showing day one of a Rome, Florence and Barcelona trip">
      <div className="lp-win-bar">
        <span className="lp-win-brand">Surely</span>
        <span className="lp-tabs"><span>Overview</span><span className="on">Day by day</span><span>Map</span><span>Costs</span><span>Bookings</span></span>
        <span className="lp-chip-ok">Checked just now</span>
      </div>
      <div className="lp-win-body">
        <div className="lp-day-head">
          <div className="lp-date"><b>10</b><span>June<br />Thursday</span></div>
          <div><h4>Delhi to Florence, via Istanbul</h4><p>Usually 14–25°C in Florence · day 1 of 11</p></div>
        </div>
        <Pass from="DEL" to="IST" fromCity="New Delhi" toCity="Istanbul" dep="13:50" arr="17:43" day="Thu 10 Jun" note="₹23,900 each" />
        <div className="lp-row lp-row-quiet">
          <span className="lp-time">17:43</span>
          <div><b>Connection in Istanbul</b><small>112 minutes; the airport's minimum is 75</small></div>
        </div>
        <div className="lp-row">
          <span className="lp-time">19:35</span>
          <div className="lp-ticket"><b>Istanbul to Florence</b><small>Lands 21:16 · ₹7,900 each · private car to the hotel, 55 min</small></div>
        </div>
        <div className="lp-row">
          <span className="lp-time">22:11</span>
          <div className="lp-voucher"><span className="lp-crest">G</span><div><b>Hotel Grand Florence</b><small>4★, quiet · 5 nights · check-in opens 15:00</small></div></div>
        </div>
      </div>
    </div>
  );
}

const CHECKS = ["Istanbul connection: 112 minutes, the minimum is 75", "Florence check-in at 22:11, after landing and the transfer", "Total ₹3,34,940, inside the ₹4,00,000 budget"];

/** The hero's small card: finished first, then its three checks arrive 0.7 s apart and it holds again. */
function ProofCard() {
  const reduce = useReducedMotion();
  const [shown, setShown] = useState(CHECKS.length);
  const [paused, setPaused] = useState(false);
  const [run, setRun] = useState(0);
  useEffect(() => {
    if (reduce || paused) { setShown(CHECKS.length); return; }
    let step = CHECKS.length;
    let t = window.setTimeout(function tick() {
      step = step >= CHECKS.length ? 0 : step + 1;
      setShown(step);
      t = window.setTimeout(tick, step >= CHECKS.length ? 1800 : 700);
    }, 1800);
    return () => window.clearTimeout(t);
  }, [reduce, paused, run]);
  return (
    <div className="lp-proof-card" onPointerEnter={() => setRun((r) => r + 1)}>
      <div className="lp-proof-head"><span>Checked before you see it</span><Seal small>14/14</Seal></div>
      <ul>
        {CHECKS.map((c, i) => <li key={c} className={i < shown ? "on" : ""}><span aria-hidden="true">✓</span>{c}</li>)}
      </ul>
      {!reduce && (
        <button type="button" className="lp-pause" aria-pressed={paused} aria-label={paused ? "Play the checks" : "Pause the checks"} onClick={() => setPaused((p) => !p)}>
          {paused ? <svg viewBox="0 0 10 10"><path d="M3 2 L8 5 L3 8 Z" /></svg> : <svg viewBox="0 0 10 10"><path d="M3 2 h1.4 v6 H3z M5.6 2 H7 v6 H5.6z" /></svg>}
        </button>
      )}
    </div>
  );
}

const OPTIONS = [
  { tone: "a", name: "Cheapest", price: "₹2,68,230", per: "₹1,34,115 each", route: "Florence 5 · Barcelona 2 · Rome 3", photos: ["florence", "barcelona", "rome"], note: "3★ hotels, 5 activities" },
  { tone: "b", name: "Best experience", price: "₹3,34,940", per: "₹1,67,470 each", route: "Florence 5 · Barcelona 2 · Rome 3", photos: ["florence", "rome", "barcelona"], note: "4★ hotels, Uffizi and Borghese booked" },
  { tone: "c", name: "Most flexible", price: "₹2,74,700", per: "₹1,37,350 each", route: "Rome 3 · Florence 3 · Barcelona 4", photos: ["rome", "florence", "barcelona"], note: "5 bookings free to cancel" },
];

function OptionsWindow() {
  return (
    <div className="lp-window lp-window-wide" aria-label="The planner's three trip options for one request">
      <div className="lp-win-bar">
        <span className="lp-win-brand">Surely</span>
        <span className="lp-request">“Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food”</span>
        <span className="lp-chip-ok">3 valid trips in 1.3 s</span>
      </div>
      <div className="lp-options">
        {OPTIONS.map((o) => (
          <article key={o.name} className={`lp-option lp-option-${o.tone}`}>
            <div className="lp-option-photos">{o.photos.map((p) => <img key={p} src={IMG(p)} alt="" width={320} height={240} loading="lazy" decoding="async" />)}</div>
            <div className="lp-option-body">
              <div className="lp-option-top"><h4>{o.name}</h4><Seal small>14/14</Seal></div>
              <p className="lp-price">{o.price}<small>{o.per}</small></p>
              <p className="lp-route">{o.route}</p>
              <p className="lp-note">{o.note}</p>
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}

const RULES: [id: string, rule: string, detail: string][] = [
  ["H1", "A booked hotel for every night", "10 of 10 nights"],
  ["H2", "Connections meet the airport minimum", "Istanbul: 112 min, minimum 75"],
  ["H3", "Check-in after landing and transfer", "Florence: ready 22:11, opens 15:00"],
  ["H4", "Activities open, inside the stay, no overlaps", "10 activities"],
  ["H5", "Total inside the budget", "₹3,34,940 of ₹4,00,000"],
  ["H8", "Home by the last day", "Back in Delhi 20 June"],
  ["H12", "Every price equals the inventory", "Total re-added: ₹3,34,940"],
];

function ProofSheet() {
  return (
    <div className="lp-sheet" aria-label="The proof sheet attached to a trip">
      <div className="lp-sheet-head"><div><span className="lp-kicker">Proof sheet</span><h4>Best experience, Rome · Florence · Barcelona</h4></div><Seal>14/14</Seal></div>
      <ol>
        {RULES.map(([id, rule, detail]) => (
          <li key={id}><span className="lp-rule-id">{id}</span><b>{rule}</b><span>{detail}</span><i aria-label="passed">✓</i></li>
        ))}
      </ol>
      <p className="lp-sheet-foot">7 of 14 shown: twelve booking rules and two of the customer’s own (hotel stars, required activities).</p>
    </div>
  );
}

const STRIP: [city: string, nights: string, state: "kept" | "gone" | "new"][] = [
  ["Delhi → Rome", "flight", "kept"], ["Rome", "3 nights", "kept"], ["Rome → Paris", "train", "gone"], ["Paris", "2 nights", "gone"],
  ["Rome → Florence", "train", "new"], ["Florence", "2 nights", "new"], ["Florence → Amsterdam", "flight", "new"], ["Amsterdam", "2 nights", "kept"],
];

function RepairStrip() {
  return (
    <div className="lp-repair" aria-label="A repaired itinerary: Paris replaced by Florence, the rest kept">
      <p className="lp-telegram"><span>Alert, 10 June 2027</span>Paris closed 15 to 17 June. 2 bookings on this trip are affected.</p>
      <ol className="lp-strip">
        {STRIP.map(([c, n, s]) => <li key={c + n} className={`lp-seg lp-seg-${s}`}><b>{c}</b><span>{n}</span></li>)}
      </ol>
      <div className="lp-repair-foot"><span><i className="dot kept" /> kept as booked</span><span><i className="dot gone" /> released</span><span><i className="dot new" /> rebooked</span><Seal small>14/14</Seal></div>
    </div>
  );
}

const BOOK: [risk: number, id: string, name: string, route: string, departs: string, why: string][] = [
  [43, "T-0014", "Pillai family", "BCN", "T−70", "1 open fix · 2 same-day connections"],
  [35, "T-0001", "Mehra family", "FLR · BCN · PAR", "T−70", "1 open fix · 1 same-day connection"],
  [35, "T-0019", "Agarwal family", "ROM · BCN", "T−67", "1 open fix · 1 same-day connection"],
  [28, "T-0010", "Joshi family", "BCN", "T−63", "67% non-refundable"],
];

function TowerWindow() {
  return (
    <div className="lp-window lp-window-dark" aria-label="The control tower: trips ranked by risk and the next decision">
      <div className="lp-win-bar">
        <span className="lp-win-brand">Surely</span>
        <span className="lp-tabs"><span>Planner</span><span className="on">Control tower</span><span>Traveller app</span></span>
        <span className="lp-flaps" aria-label="2 April 2027">{"02 APR 2027".split("").map((c, i) => <i key={i}>{c}</i>)}</span>
      </div>
      <div className="lp-tower">
        <dl className="lp-kpis">
          <div><dt>Trips under watch</dt><dd>19</dd></div>
          <div><dt>Need an agent</dt><dd>3</dd></div>
          <div><dt>Handled with no one</dt><dd>41</dd></div>
          <div><dt>Found in price drops</dt><dd>₹86,820</dd></div>
        </dl>
        <div className="lp-tower-grid">
          <table className="lp-book">
            <thead><tr><th>Risk</th><th>Trip</th><th>Route</th><th>Departs</th><th>Why</th></tr></thead>
            <tbody>{BOOK.map(([r, id, n, route, d, why]) => (
              <tr key={id}><td><span className="lp-risk"><span style={{ width: `${r}%` } as CSSProperties} /></span></td><td><b>{id}</b> {n}</td><td>{route}</td><td>{d}</td><td>{why}</td></tr>))}
            </tbody>
          </table>
          <article className="lp-issue">
            <p className="lp-issue-kind">Connection broken · T−70</p>
            <h5>Airline moved Delhi → Dubai to 14:58</h5>
            <p>65 min at Dubai, the minimum is 90. The airline changed the time, so rebooking is free.</p>
            <p className="lp-fix"><span className="was">DEL → DXB 14:58</span> → <b>DEL → DXB 07:30</b>, fare difference ₹8,540</p>
            <div className="lp-issue-foot"><span>Penalties ₹0 · cancel and refund ₹92,990</span><Seal small>14/14</Seal><span className="lp-btn-mini">Apply fix</span></div>
          </article>
        </div>
      </div>
    </div>
  );
}

function PhoneApp() {
  return (
    <div className="lp-phone" aria-label="The traveller app on a phone">
      <div className="lp-phone-screen">
        <p className="lp-ph-top"><b>Surely</b><span>Your trip</span></p>
        <p className="lp-ph-kicker">Mehra family · 2 travellers · agent Riya</p>
        <h4>Florence · Barcelona · Paris</h4>
        <p className="lp-ph-status">70 days to go</p>
        <div className="lp-ph-next"><span>Next up · Fri 11 Jun</span><b>Fly Delhi → Dubai</b><small>14:58 → 17:00 · PNR S000011 · new time</small></div>
        <div className="lp-ph-offer">
          <span>Upgrade on offer · 4★ → 5★</span>
          <b>Hotel Regent Paris</b>
          <small>Usually <s>₹92,290</s>, now ₹42,080 for your nights</small>
          <p>₹11,426 more</p>
          <span className="lp-ph-btns"><i>Upgrade</i><i className="ghost">No thanks</i></span>
        </div>
        <div className="lp-ph-wallet"><div><b>₹9,714</b><span>back to you from price drops</span></div><div><b>4</b><span>changes handled for you</span></div></div>
      </div>
    </div>
  );
}

/* --------------------------------------------------------------------------------------------------------------- */

export function Landing() {
  const reduce = useReducedMotion();
  const tower = useRef<HTMLElement>(null);
  // the dealt moment: a soft brass light follows the pointer across the dark control-tower band
  useEffect(() => {
    const el = tower.current;
    if (!el || reduce) return;
    const move = (e: PointerEvent) => {
      const r = el.getBoundingClientRect();
      el.style.setProperty("--mx", `${e.clientX - r.left}px`);
      el.style.setProperty("--my", `${e.clientY - r.top}px`);
    };
    el.addEventListener("pointermove", move);
    return () => el.removeEventListener("pointermove", move);
  }, [reduce]);
  useEffect(() => { document.title = "Surely: multi-city trip planner for TBO travel agents"; }, []);
  const w = FIG.watch;

  return (
    <div className="lp">
      <a className="lp-skip" href="#main">Skip to content</a>
      <header className="lp-nav">
        <div className="lp-wrap lp-nav-in">
          <Link to="/" className="lp-mark" aria-label="Surely, home">Surely</Link>
          <nav aria-label="Sections">
            <a href="#planner">Planner</a>
            <a href="#proof">Checks</a>
            <a href="#tower">After booking</a>
            <a href="#traveller">Traveller app</a>
            <a href="#results">Results</a>
          </nav>
          <Link className="btn lp-nav-cta" to="/app">Plan a trip</Link>
        </div>
      </header>

      <main id="main">
        {/* ---------------- hero ---------------- */}
        <section className="lp-hero" data-enter>
          <div className="lp-wrap lp-hero-grid">
            <div className="lp-hero-text">
              <h1>Multi-city trip planner for TBO travel agents</h1>
              <p className="lp-lead">Surely builds a complete trip from TBO inventory, checks it against twelve booking rules before
                anyone sees it, then watches every flight and hotel until the traveller is home.</p>
              <div className="lp-actions">
                <Link className="btn" to="/app">Plan a trip</Link>
                <Link className="btn btn-ghost" to="/watch">See the control tower</Link>
              </div>
              <p className="lp-proofline"><i aria-hidden="true" />In a {w.trips}-trip simulation, {w.caught} of {w.events} supplier changes were caught before the travel day.</p>
            </div>
            <div className="lp-art">
              <div className="lp-waves" aria-hidden="true">
                <GradientWaves horizonColor="#d9b46a" waveColor="#1f3a31" crestColor="#f2e6c9" backgroundColor="#12241e"
                  speed={0.25} amplitude={2.2} swell={30} turbulence={16} tilt={62} height={5} fogDepth={16} grain={0.12}
                  quality="medium" mouseInteraction={!reduce} swellOnClick={false} paused={reduce} intro={!reduce} />
              </div>
              <PlannerWindow />
              <ProofCard />
            </div>
          </div>
        </section>

        {/* ---------------- options ---------------- */}
        <section id="planner" className="lp-sec">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2>Three different trips for one request</h2>
              <p>An agent types the request the way the customer said it. Surely reads it, searches every flight, hotel and
                activity in the inventory, and returns three trips that differ in a way the customer can feel: the
                cheapest, the richest, the easiest to change.</p>
            </div>
            <OptionsWindow />
          </div>
        </section>

        {/* ---------------- proof ---------------- */}
        <section id="proof" className="lp-sec lp-sec-split">
          <div className="lp-wrap lp-split">
            <div className="lp-head">
              <h2>Twelve booking rules, checked on every plan</h2>
              <p>A language model only reads the request. The trip itself comes from a solver, and a separate checker re-reads
                every flight time, opening hour and price before the agent sees an option. A plan that fails one rule is never shown.</p>
              <p className="lp-small">For contrast, GPT-4 alone met every constraint in 0.6% of plans on TravelPlanner, a
                published benchmark with its own data (<a href={CITE.travelPlanner} target="_blank" rel="noreferrer">published, not ours</a>).</p>
            </div>
            <ProofSheet />
          </div>
        </section>

        {/* ---------------- repair ---------------- */}
        <section className="lp-sec lp-sec-surface">
          <div className="lp-wrap lp-split lp-split-rev">
            <RepairStrip />
            <div className="lp-head">
              <h2>Repairs that keep what is already booked</h2>
              <p>When a city closes, Surely changes only what broke and keeps the rest of each booking. In a simulated Paris
                closure, it kept all {FIG.impact.affected} affected trips and {FIG.impact.keptPct}% of their booked value.</p>
              <dl className="lp-pair">
                <div><dt>Penalties with Surely</dt><dd>₹{FIG.impact.surelyLakh} lakh</dd></div>
                <div><dt>With cancel and refund</dt><dd>₹{FIG.impact.cancelCrore} crore</dd></div>
              </dl>
            </div>
          </div>
        </section>

        {/* ---------------- control tower (dark band, the dealt moment) ---------------- */}
        <section id="tower" className="lp-sec lp-dark" ref={tower}>
          <div className="lp-wrap">
            <div className="lp-head lp-head-wide">
              <h2>A control tower for every booked trip</h2>
              <p>Trips are booked months ahead, and most of the work comes after. TBO's APIs do not push changes, so Surely
                checks each booking on a schedule set by its risk, and turns every airline retime, failed hotel reconfirmation
                or price drop into a fix that is already priced and checked.</p>
            </div>
            <TowerWindow />
          </div>
        </section>

        {/* ---------------- traveller ---------------- */}
        <section id="traveller" className="lp-sec">
          <div className="lp-wrap lp-traveller">
            <figure className="lp-photo"><img src={IMG("paris")} alt="Paris rooftops at dusk" width={900} height={1100} loading="lazy" decoding="async" /></figure>
            <div className="lp-traveller-copy">
              <div className="lp-head">
                <h2>An app for the traveller, with the agent kept in</h2>
                <p>The family sees their live plan, the flight times that changed, money returned from price drops and the
                  decisions that are theirs to make. Premium rooms on deal are offered to them before anyone else. Questions about
                  a booking are answered from the booking itself; everything else goes to their agent.</p>
              </div>
              <PhoneApp />
            </div>
          </div>
        </section>

        {/* ---------------- results ---------------- */}
        <section id="results" className="lp-sec lp-sec-surface">
          <div className="lp-wrap">
            <div className="lp-head">
              <h2>Results from {w.trips} simulated trips</h2>
              <p>Trips booked four to seven months ahead through a mock of TBO's APIs, with airline retimes, hotel failures and
                moving prices seeded in, watched until every traveller was home.</p>
            </div>
            <dl className="lp-figures">
              <div><dt>Supplier changes caught before the travel day</dt><dd>{w.caught}/{w.events}</dd></div>
              <div><dt>Penalties avoided against cancel and refund</dt><dd>₹{w.avoidedLakh}L</dd></div>
              <div><dt>Found in hotel price drops</dt><dd>₹{w.savedLakh}L</dd></div>
              <div><dt>Fewer paid API calls than checking daily</dt><dd>{w.fewerCallsPct}%</dd></div>
            </dl>
            <p className="lp-small">All figures are simulated on synthetic inventory. The reports and the code that produced them are in the repository.</p>
          </div>
        </section>

        {/* ---------------- MCP ---------------- */}
        <section className="lp-sec">
          <div className="lp-wrap lp-split">
            <div className="lp-head">
              <h2>Open to AI assistants, closed to unapproved bookings</h2>
              <p>Every step is an MCP tool, so Claude, ChatGPT or an agency's own assistant can plan a trip and propose a repair.
                Booking or changing anything needs a one-time approval that only a person can issue.</p>
            </div>
            <div className="lp-telex" aria-label="A recorded MCP session">
              <p className="lp-telex-head">Recorded session · surely mcp</p>
              <pre>{LOG.map(([cls, prefix, text]) => <span key={prefix + text} className={`t-${cls}`}>{prefix}{text}{"\n"}</span>)}</pre>
            </div>
          </div>
        </section>

        {/* ---------------- close ---------------- */}
        <section className="lp-close">
          <div className="lp-close-photos" aria-hidden="true">
            {["rome", "florence", "barcelona", "amsterdam", "istanbul"].map((p) => <img key={p} src={IMG(p)} alt="" width={400} height={520} loading="lazy" decoding="async" />)}
          </div>
          <div className="lp-wrap lp-close-in">
            <h2>Plan the next complex trip with Surely</h2>
            <div className="lp-actions">
              <Link className="btn" to="/app">Plan a trip</Link>
              <Link className="btn btn-ghost" to="/watch">See the control tower</Link>
            </div>
          </div>
        </section>
      </main>

      <footer className="lp-foot">
        <div className="lp-wrap lp-foot-in">
          <div><span className="lp-mark">Surely</span><p>Built for TBO VoyageHack 4.0 by Team Low Cortisol.</p></div>
          <nav aria-label="Product">
            <Link to="/app">Planner</Link><Link to="/watch">Control tower</Link><Link to="/story-film">The film version</Link>
            <a href="https://github.com/Ansh-Goyal01/Surely" target="_blank" rel="noreferrer">Source on GitHub</a>
          </nav>
          <p className="lp-foot-note">Synthetic inventory, a simulated clock and a mock of TBO's APIs; no real bookings. City images made by the team. Hero waves: React Bits.</p>
        </div>
      </footer>
    </div>
  );
}

export default Landing;
