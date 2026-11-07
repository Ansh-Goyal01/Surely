import { useGSAP } from "@gsap/react";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { api, type Option } from "../api";
import { Board, type BoardRow } from "../app/Board";
import { type ImpactReport, useReport } from "../app/Metrics";

import { Options } from "../app/Options";
import { fullMotion, gsap } from "../motion/gsap";
import { ContourBg, Photo } from "./media";
import { Liquid } from "./hero";

const J1 = "4 cities in Europe, 10 nights, 2 adults, ₹4 lakh, love museums, flexible by 2 days";

/** D1: the three options unfold. The figures are the live solver's output for the J1 request, or a clear
 *  "not available" message when the services are not running. */
export function ThreeOptions() {
  const root = useRef<HTMLElement>(null);
  const [state, setState] = useState<"idle" | "loading" | "ready" | "unavailable">("idle");
  const [options, setOptions] = useState<Option[]>([]);
  const [names, setNames] = useState<Record<string, string>>({});

  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting) return;
      io.disconnect();
      setState("loading");
      Promise.all([api.cities(), api.intake(J1)]).then(async ([cities, draft]) => {
        if (!draft.spec) throw new Error("not ready");
        const plan = await api.plan(draft.spec);
        setNames(Object.fromEntries(cities.map((c) => [c.code, c.name])));
        setOptions(plan.status === "ok" ? plan.options : []);
        setState(plan.status === "ok" ? "ready" : "unavailable");
      }).catch(() => setState("unavailable"));
    }, { threshold: 0.3 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  return (
    <section ref={root} className="d1" aria-label="Three options">
      <h2>Proven options, from one request</h2>
      <p className="code">&ldquo;{J1}&rdquo; · synthetic inventory · computed live by the solver</p>
      {state === "ready" && <Options options={options} names={names} selected={null} onSelect={() => { window.location.assign("/app"); }} />}
      {state === "loading" && <p className="code" role="status">Solving…</p>}
      {state === "unavailable" && <p className="code" role="status">The planning service is not running, so no figures are shown. Start it with scripts\dev.ps1.</p>}
      <Link className="btn" to="/app">Open the Copilot</Link>
    </section>
  );
}

const ARC_CITIES = ["Rome", "Florence", "Barcelona", "Paris", "Amsterdam", "Kyoto", "Dubai"];
const STEP = 22; // degrees between cards

/** SL1: destination cards on an arc. Drag, arrow keys or the buttons rotate it; the centred card is largest. */
export function DestinationArc() {
  const [index, setIndex] = useState(0);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const drag = useRef<number | null>(null);

  useEffect(() => {
    api.recommend({ origin: "DEL", interests: ["museums"], month: 6, travellers: 2, budget: 400000, nights: 3, limit: 14 })
      .then((r) => setReasons(Object.fromEntries(r.map((x) => [x.city, x.reasons.join(", ")])))).catch(() => undefined);
  }, []);

  const go = (d: number) => setIndex((i) => Math.min(ARC_CITIES.length - 1, Math.max(0, i + d)));
  const city = ARC_CITIES[index];
  return (
    <section className="sl1" aria-label="Where do you want to go?" onKeyDown={(e) => { if (e.key === "ArrowRight") go(1); if (e.key === "ArrowLeft") go(-1); }}>
      <ContourBg />
      <h2>Where do you want to go?</h2>
      <div className="arc" tabIndex={0} aria-label="Destination carousel. Use the left and right arrow keys."
        onPointerDown={(e) => { drag.current = e.clientX; }}
        onPointerUp={(e) => { if (drag.current !== null) { const dx = e.clientX - drag.current; if (Math.abs(dx) > 40) go(dx < 0 ? 1 : -1); } drag.current = null; }}>
        {ARC_CITIES.map((c, i) => {
          const angle = (i - index) * STEP;
          return (
            <button key={c} type="button" className={`arc-card ${i === index ? "is-center" : ""}`} aria-label={c} aria-current={i === index}
              onClick={() => setIndex(i)}
              style={{ transform: `translate(-50%, 0) rotate(${angle}deg) translateY(calc(-1 * var(--arc-r))) scale(${i === index ? 1.4 : 1})`,
                zIndex: 100 - Math.abs(i - index) }}>
              <Photo label={c} />
            </button>);
        })}
      </div>
      <p className="arc-name">{city}</p>
      <p className="code">{reasons[city.slice(0, 3).toUpperCase()] ? `matches: ${reasons[city.slice(0, 3).toUpperCase()]}` : "Ranked by the solver's explainable recommender in the Copilot."}</p>
      <div className="actions"><button type="button" className="btn btn-ghost" onClick={() => go(-1)}>Previous</button>
        <button type="button" className="btn btn-ghost" onClick={() => go(1)}>Next</button></div>
    </section>
  );
}

const BEFORE: BoardRow[] = [
  { key: "a", date: "10 JUN", city: "ROME", nights: "3", status: "BOOKED" },
  { key: "b", date: "13 JUN", city: "PARIS", nights: "3", status: "BOOKED" },
  { key: "c", date: "16 JUN", city: "AMSTERDAM", nights: "2", status: "BOOKED" },
];
const AFTER: BoardRow[] = [
  { ...BEFORE[0], status: "KEPT ✓" },
  { key: "b", date: "13 JUN", city: "BARCELONA", nights: "3", status: "REROUTED" },
  { ...BEFORE[2], status: "KEPT ✓" },
];

/** The disruption scene: "Paris closed 15–17 Jun". The board flips; the numbers are the simulation's own. */
export function Disruption() {
  const root = useRef<HTMLElement>(null);
  const [flipped, setFlipped] = useState(false);
  const impact = useReport<ImpactReport>("impact_sim.json");
  useGSAP(() => {
    if (!fullMotion()) { setFlipped(true); return; }
    gsap.timeline({ scrollTrigger: { trigger: root.current, start: "top 55%", once: true } }).call(() => setFlipped(true), undefined, 0.8);
  }, { scope: root });
  const s = impact.state === "ready" ? impact.data : null;
  return (
    <section ref={root} className="dis" aria-label="A disruption, repaired">
      <h2>Paris closed 15–17 Jun.</h2>
      <Board rows={flipped ? AFTER : BEFORE} caption="Illustrative itinerary: Paris is rerouted, the other stays are kept" />
      <p className="code">Illustrative board. {s
        ? `Across ${s.trips_affected} simulated trips hit by this event, SUTRA repair kept ${s.policies.sutra_repair.pct_trips_retained}% of trips and ${s.policies.sutra_repair.pct_gtv_retained}% of booked value (eval/reports/impact_sim.json, synthetic).`
        : "Simulation figures are unavailable until eval/reports/impact_sim.json exists."}</p>
    </section>
  );
}

type McpSession = {
  transport: string; request: string; apply_repair_refused_without_token: boolean;
  steps: { tool: string; arguments: Record<string, unknown>; is_error: boolean; reply: string }[];
};

/** Headless: a REAL recorded MCP session (eval/mcp_session/record.py), replayed from eval/reports/mcp_session.json. */
export function Headless() {
  const session = useReport<McpSession>("mcp_session.json");
  const lines = session.state === "ready" ? session.data.steps.flatMap((s) => [
    `> ${s.tool}  ${s.tool === "tools/list" ? "" : JSON.stringify(s.arguments)}`,
    `${s.is_error ? "! refused " : "< ok      "} ${s.reply}`,
  ]) : [];
  return (
    <section className="hl" aria-label="Headless MCP tools">
      <h2>Any AI assistant can call it. None can approve it.</h2>
      {session.state === "ready" ? (
        <pre className="term code" aria-label="Recorded MCP session">{lines.join("\n")}</pre>
      ) : (
        <p className="code" role="status">{session.state === "loading" ? "Loading the recorded session…" : "No recorded MCP session yet: run scripts\\record-mcp.ps1."}</p>
      )}
      <p className="code">{session.state === "ready" ? `Recorded over ${session.data.transport} against synthetic inventory. ` : ""}Client configuration: docs/MCP.md.</p>
    </section>
  );
}

export function Close() {
  return (
    <section className="close" aria-label="Every trip, provably possible">
      <Liquid text="SUTRA" />
      <p className="close-line">Every trip, provably possible.</p>
      <div className="actions"><Link className="btn" to="/app">Open the Copilot</Link></div>
    </section>
  );
}
