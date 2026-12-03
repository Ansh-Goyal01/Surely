import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "../../api";
import { SourceChip, clock, dayMonth, inr, weekday } from "./Bits";
import type { Brief, Bundle } from "./types";
import type { Itinerary } from "../../api";
import { ws, type Shared } from "./wsApi";
import "./workspace.css";

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="ws-shell shared-page">
      <header className="topbar"><Link to="/story" className="brand">SURELY</Link><span className="code banner">{title} · SYNTHETIC INVENTORY · SIMULATED</span></header>
      <main className="shared-body">{children}</main>
    </div>
  );
}

function useShared(token: string | undefined) {
  const [data, setData] = useState<Shared | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!token) return;
    ws.shared(token).then(setData).catch((e: unknown) => setError(e instanceof ApiError ? e.message : "This link could not be opened."));
  }, [token]);
  return { data, setData, error };
}

/** Read-only traveller page: the day-by-day plan, the weather and the total. It never carries agent details. */
export function TripPage() {
  const { token } = useParams();
  const { data, error } = useShared(token);
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    if (!data) return;
    const p = data.payload as { brief: Brief; itinerary: Itinerary; today: string };
    ws.workspace(p.brief, p.itinerary, p.today).then(setBundle).catch((e: unknown) => setErr(e instanceof ApiError ? e.message : "Could not build the plan."));
  }, [data]);
  if (error || err) return <Shell title="TRAVELLER PAGE"><p role="alert" className="error">{error ?? err}</p></Shell>;
  if (!bundle) return <Shell title="TRAVELLER PAGE"><p className="plan-wait" role="status">Opening the trip…</p></Shell>;
  const route = bundle.map.cities.map((c) => c.name).join(" → ");
  return (
    <Shell title="TRAVELLER PAGE · READ ONLY">
      <h1>{route}</h1>
      <p className="code">{dayMonth(bundle.dayplan.days[0].date)} TO {dayMonth(bundle.dayplan.days[bundle.dayplan.days.length - 1].date)} · BOOKABLE TOTAL {inr(bundle.costs.exact_total)} · LIKELY WITH ESTIMATES {inr(bundle.costs.likely_total)}</p>
      {bundle.dayplan.days.map((d) => (
        <article key={d.date} className="day-card">
          <header className="day-head"><div><p className="code">{weekday(d.date).toUpperCase()} {dayMonth(d.date).toUpperCase()}</p><h3>{d.title}</h3></div>
            {d.weather && <span className="wx"><span className="code">USUALLY</span> {Math.round(d.weather.low_c)}–{Math.round(d.weather.high_c)}°C <SourceChip source={d.weather.source} label="NASA POWER" /></span>}</header>
          <ol className="timeline">{d.blocks.filter((b) => b.kind !== "free" && b.kind !== "travel").map((b) => (
            <li key={b.id} className={`tl-row tl-${b.kind}`}><span className="tl-time code">{clock(b.start)}</span><div className="tl-body"><p className="tl-title">{b.title}</p>{b.detail && <p className="tl-detail">{b.detail}</p>}</div></li>))}</ol>
        </article>))}
      <p className="code note">Prices and bookings are simulated. Rules for visas change: confirm on official sites.</p>
    </Shell>
  );
}

/** What a client sees: the quote, with prices that already include the agent's margin, and an Approve button. */
export function QuotePage() {
  const { token } = useParams();
  const { data, setData, error } = useShared(token);
  const [err, setErr] = useState<string | null>(null);
  if (error) return <Shell title="QUOTE"><p role="alert" className="error">{error}</p></Shell>;
  if (!data) return <Shell title="QUOTE"><p className="plan-wait" role="status">Opening the quote…</p></Shell>;
  const q = (data.payload as { quote: { quote_no: string; valid_until: string; agency_name: string; client_name: string; lines: { group: string; label: string; amount: number }[]; total: number; per_person: number; notes: string } }).quote;
  const approve = async () => { try { setData(await ws.approve(token as string)); } catch (e) { setErr(e instanceof ApiError ? e.message : "Could not record the approval."); } };
  return (
    <Shell title="QUOTE">
      <p className="code">{q.agency_name.toUpperCase()} · {q.quote_no} · VALID UNTIL {q.valid_until}</p>
      <h1>Quote for {q.client_name}</h1>
      <div className="table-wrap"><table className="cost-table"><tbody>
        {q.lines.map((l) => <tr key={l.group}><th scope="row">{l.label}</th><td className="num code">{inr(l.amount)}</td></tr>)}
        <tr className="group-row"><th scope="row">Total</th><td className="num code">{inr(q.total)}</td></tr></tbody></table></div>
      <p className="code">ABOUT {inr(q.per_person)} PER PERSON · FOOD, LOCAL TRANSPORT AND VISA FEES NOT INCLUDED</p>
      {q.notes && <p>{q.notes}</p>}
      {data.approved
        ? <p role="status" className="note-box">Approved (simulated) on {data.approved_at}. Nothing was booked or charged: this is a demonstration.</p>
        : <button type="button" className="btn" onClick={approve}>Approve this quote (simulated)</button>}
      {err && <p role="alert" className="error">{err}</p>}
    </Shell>
  );
}
