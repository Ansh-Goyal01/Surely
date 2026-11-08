import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api, ApiError, inr, type Booking, type Draft, type Option, type PlanOut, type SimOut } from "../api";
import { Chat } from "./Chat";
import { BookingPanel, DisruptionConsole, RepairDiff } from "./Console";
import { Metrics } from "./Metrics";
import { Options } from "./Options";
import { ProofCardView } from "./ProofCard";

type Tab = "copilot" | "evidence";

/** The Advisor Copilot: describe → three proven options → book → disrupt → repair. Light, airy, thin rules. */
export function AppPage() {
  const [tab, setTab] = useState<Tab>("copilot");
  const [names, setNames] = useState<Record<string, string>>({});
  const [today, setToday] = useState<string>("");
  const [offline, setOffline] = useState<string | null>(null);
  const [plan, setPlan] = useState<PlanOut | null>(null);
  const [, setDraft] = useState<Draft | null>(null);
  const [selected, setSelected] = useState<Option | null>(null);
  const [booking, setBooking] = useState<Booking | null>(null);
  const [sim, setSim] = useState<SimOut | null>(null);
  const [resetKey, setResetKey] = useState(0);

  useEffect(() => {
    api.cities().then((c) => setNames(Object.fromEntries(c.map((x) => [x.code, x.name])))).catch((e: unknown) =>
      setOffline(e instanceof ApiError ? e.message : "The gateway is not reachable."));
    api.meta().then((m) => setToday(m.today)).catch(() => undefined);
  }, []);

  const reset = useCallback(async () => {
    await api.reset().catch(() => undefined);
    setPlan(null); setDraft(null); setSelected(null); setBooking(null); setSim(null);
    setResetKey((k) => k + 1); // remounts Chat so its text and draft are cleared
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (e.shiftKey && e.key.toLowerCase() === "r" && tag !== "INPUT" && tag !== "TEXTAREA") void reset();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [reset]);

  async function choose(option: Option) {
    setSelected(option);
    setSim(null);
    try {
      setBooking(await api.trip(option.booking_id));
    } catch (e) {
      setOffline(e instanceof ApiError ? e.message : "Could not open the booking.");
    }
  }

  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/story" className="brand">SUTRA</Link>
        <nav aria-label="Sections" className="code">
          <button type="button" aria-current={tab === "copilot"} onClick={() => setTab("copilot")}>COPILOT</button>
          <button type="button" aria-current={tab === "evidence"} onClick={() => setTab("evidence")}>EVIDENCE</button>
          <Link to="/story">STORY</Link>
        </nav>
        <span className="code banner">SYNTHETIC INVENTORY · SIMULATED · TODAY <span className="today">{today}</span> · SHIFT+R RESETS</span>
      </header>

      {offline && <p role="alert" className="error banner-error">{offline}</p>}

      {tab === "evidence" ? <main className="stack"><Metrics /></main> : (
        <main className="stack">
          <Chat key={resetKey} onPlanned={(p, d) => { setPlan(p); setDraft(d); setSelected(null); setBooking(null); setSim(null); }} />

          {!plan && (
            <ol className="howto" aria-label="How SUTRA works">
              <li><span className="code">01 · READ</span><b>Describe it in your words</b>
                <p>The language model only reads your request. You confirm what it understood before anything is planned.</p></li>
              <li><span className="code">02 · PROVE</span><b>Get up to three proven options</b>
                <p>A constraint solver builds each plan and an independent checker proves all twelve hard rules on it.</p></li>
              <li><span className="code">03 · APPROVE</span><b>Book and repair with your approval</b>
                <p>Holds, bookings and repairs each need your one-time approval. If a disruption hits, SUTRA proposes a proven repair.</p></li>
            </ol>)}

          {plan && plan.status !== "ok" && (
            <section className="panel" role="status" aria-label="No valid trip">
              <header className="panel-head"><h2>No valid trip</h2><span className="code">PROVEN BY THE SOLVER</span></header>
              <p>{plan.note || "No trip satisfies every hard constraint."} Here are the closest fixes, each measured:</p>
              <ul>{(plan.relaxations ?? []).filter((r) => r.feasible).map((r) => (
                <li key={r.label}>{r.label}{r.min_cost ? ` — cheapest plan then ${inr(r.min_cost)}` : ""}</li>))}</ul>
            </section>)}

          {plan?.status === "ok" && (
            <section aria-label="Planned options">
              <h2 className="section-title">{plan.options.length} proven option{plan.options.length === 1 ? "" : "s"}</h2>
              <Options options={plan.options} names={names} selected={selected?.booking_id ?? null} onSelect={choose} />
              {selected && <ProofCardView proof={selected.itinerary.proof} title={`PROOF CARD · ${selected.label.toUpperCase().replace("_", " ")}`} />}
            </section>)}

          {booking && <BookingPanel booking={booking} names={names} onChange={setBooking} />}
          {booking && <DisruptionConsole booking={booking} names={names} onSim={setSim} />}
          {sim && booking && (
            <>
              {sim.alert && (
                <p role="status" className={`alert alert-${sim.alert.severity}`}>
                  <span className="code">GUARD · {sim.alert.severity.toUpperCase()}</span> {sim.alert.reasons.join(" ")}
                  {" "}Money at risk: {inr(sim.alert.money_at_risk)}. Departure in {sim.alert.days_to_departure} days.
                </p>)}
              <RepairDiff key={sim.proposal_id ?? "none"} sim={sim} booking={booking} names={names} onApplied={setBooking} />
            </>)}
        </main>)}
    </div>
  );
}
