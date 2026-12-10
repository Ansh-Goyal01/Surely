import { Fragment, useState } from "react";

import { Empty, SourceChip, Spinner, dayMonth, inr } from "./Bits";
import type { CostBreakdown, MoneyCalendar } from "./types";
import { useWorkspace } from "./useWorkspace";

const GROUPS: Record<string, string> = {
  flights: "Flights", hotels: "Hotels", transfers: "Airport transfers", activities: "Activities", food: "Food", local_transport: "Local transport",
  visa: "Visa fees", insurance: "Travel insurance", sim: "SIM card",
};

type Cur = "INR" | "EUR" | "USD";
const SYMBOL: Record<Cur, string> = { INR: "₹", EUR: "€", USD: "$" };

function money(n: number, cur: Cur, fx: Record<string, number>) {
  if (cur === "INR") return inr(n);
  const rate = fx.INR / (fx[cur] ?? 1); // INR per unit of the target currency
  return SYMBOL[cur] + Math.round(n / rate).toLocaleString("en-US");
}

function Bar({ value, max, label, text }: { value: number; max: number; label: string; text: string }) {
  return (
    <li className="bar-row"><span className="bar-label">{label}</span>
      <span className="bar-track" aria-hidden="true"><span className="bar-fill" style={{ width: `${Math.max(2, (value / Math.max(1, max)) * 100)}%` }} /></span>
      <span className="code bar-val">{text}</span></li>
  );
}

function RiskChart({ cal }: { cal: MoneyCalendar }) {
  const pts = cal.risk;
  if (pts.length < 2) return null;
  const W = 640, H = 150, P = 28;
  const t0 = Date.parse(pts[0].date), t1 = Date.parse(pts[pts.length - 1].date), max = Math.max(...pts.map((p) => p.at_risk), 1);
  const x = (d: string) => P + ((Date.parse(d) - t0) / Math.max(1, t1 - t0)) * (W - 2 * P);
  const y = (v: number) => H - P - (v / max) * (H - 2 * P);
  let path = `M ${x(pts[0].date)} ${y(pts[0].at_risk)}`;
  for (let i = 1; i < pts.length; i++) path += ` H ${x(pts[i].date)} V ${y(pts[i].at_risk)}`;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" className="risk-chart" aria-label={`Money at risk rises from ${inr(pts[0].at_risk)} to ${inr(cal.max_at_risk)} at departure`}>
      <path d={path} className="risk-line" fill="none" />
      {pts.map((p) => <g key={p.date}><circle cx={x(p.date)} cy={y(p.at_risk)} r={4} className="risk-dot" />
        <text x={x(p.date)} y={y(p.at_risk) - 9} textAnchor="middle" className="code risk-text">{inr(p.at_risk)}</text>
        <text x={x(p.date)} y={H - 8} textAnchor="middle" className="code risk-text">{dayMonth(p.date)}</text></g>)}
    </svg>
  );
}

function Lines({ costs, cur }: { costs: CostBreakdown; cur: Cur }) {
  const groups = Object.keys(GROUPS).filter((g) => costs.lines.some((l) => l.group === g));
  return (
    <div className="table-wrap"><table className="cost-table">
      <thead><tr><th scope="col">Item</th><th scope="col">Kind</th><th scope="col" className="num">Amount</th></tr></thead>
      <tbody>{groups.map((g) => (
        <Fragment key={g}>
          <tr className="group-row"><th colSpan={2} scope="rowgroup">{GROUPS[g]}</th><td className="num code">{money(costs.by_group[g] ?? 0, cur, costs.fx)}</td></tr>
          {costs.lines.filter((l) => l.group === g).map((l) => (
            <tr key={l.id + l.label}>
              <td>{l.label}<br /><small className="basis">{l.basis}</small>{l.source && <SourceChip source={l.source} />}</td>
              <td><span className={`code kind kind-${l.kind}`}>{l.kind === "exact" ? "Exact" : l.kind === "estimate" ? "Estimate" : "Not priced"}</span></td>
              <td className="num code">{l.kind === "not_priced" ? "—" : money(l.amount, cur, costs.fx)}</td>
            </tr>))}
        </Fragment>))}</tbody>
    </table></div>
  );
}

export function CostsTab() {
  const s = useWorkspace();
  const [cur, setCur] = useState<Cur>("INR");
  if (!s.selected) return <Empty title="Open a trip to see what it costs">Choose one of the options on the Overview tab.</Empty>;
  if (!s.bundle) return <p className="plan-wait"><Spinner label="Adding it up…" /></p>;
  const { costs, calendar } = s.bundle;
  const m = (n: number) => money(n, cur, costs.fx);
  const used = Math.min(100, (costs.exact_total / costs.budget) * 100);
  const maxDay = Math.max(...Object.values(costs.by_day), 1);
  const maxCity = Math.max(...Object.values(costs.by_city), 1);
  return (
    <div className="costs-tab">
      <header className="pane-head"><h2>Costs</h2>
        <div className="cur-toggle" role="group" aria-label="Currency">{(["INR", "EUR", "USD"] as Cur[]).map((c) => (
          <button key={c} type="button" className={`chip ${cur === c ? "on" : ""}`} aria-pressed={cur === c} onClick={() => setCur(c)}>{c}</button>))}</div></header>
      <section className="cost-summary" aria-label="Totals">
        <p className="big">{m(costs.exact_total)}<span className="code"> Bookable total · exact, from the synthetic inventory</span></p>
        <div className="budget-bar" role="img" aria-label={`${used.toFixed(0)}% of the budget used`}><span style={{ width: `${used}%` }} /></div>
        <p className="code">Budget {m(costs.budget)} · {m(costs.headroom)} to spare · {m(Math.round(costs.exact_total / Math.max(1, s.brief ? s.brief.adults + s.brief.children : 1)))} per person</p>
        <p>Add about <b>{m(costs.estimate_total)}</b> of estimates (food, local transport, visa fees, SIM) for a likely total of <b>{m(costs.likely_total)}</b>. Estimates carry their basis below; none is a quote.</p>
        {cur !== "INR" && <p className="code note">Converted at the ECB reference rate of {costs.fx_date} (1 EUR = ₹{costs.fx.INR?.toFixed(2)}). Indicative only.</p>}
      </section>
      <section aria-label="Where the money goes"><h3>By city</h3>
        <ul className="bars">{Object.entries(costs.by_city).sort((a, b) => b[1] - a[1]).map(([c, v]) => <Bar key={c} value={v} max={maxCity} label={c === "flights" ? "All flights" : s.names[c] ?? c} text={m(v)} />)}</ul>
        <h3>By day</h3>
        <ul className="bars days">{Object.entries(costs.by_day).map(([d, v]) => <Bar key={d} value={v} max={maxDay} label={dayMonth(d)} text={m(v)} />)}</ul></section>
      <section aria-label="Every cost line"><h3>Every line</h3><Lines costs={costs} cur={cur} /></section>
      <section aria-label="Money calendar" className="money-cal">
        <header className="pane-head"><h2>Money calendar</h2><span className="code">When you can still cancel for free · unique to Surely</span></header>
        <p>{calendar.summary}</p>
        <RiskChart cal={calendar} />
        <p className="code note">The line shows what cancelling everything on that date would cost you.</p>
        <ol className="cal-list">{calendar.events.filter((e) => e.kind === "free_cancel_deadline").map((e) => (
          <li key={e.item_id} className="cal-item"><span className="code">{dayMonth(e.date)}</span><span>{e.text}</span></li>))}</ol>
        <details><summary className="code">Committed once booked ({calendar.events.filter((e) => e.kind === "committed").length})</summary>
          <ul>{calendar.events.filter((e) => e.kind === "committed").map((e) => <li key={e.item_id}>{e.text}</li>)}</ul></details>
      </section>
    </div>
  );
}
