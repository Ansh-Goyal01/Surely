import { Empty, SourceChip, Spinner, clock, dayMonth, inr, weekday } from "./Bits";
import type { Block, Day } from "./types";
import { getState, proposeEdit, useWorkspace } from "./useWorkspace";

const KIND: Record<Block["kind"], string> = {
  flight: "FLIGHT", layover: "CONNECTION", transfer: "TRANSFER", checkin: "CHECK-IN", checkout: "CHECK-OUT", activity: "ACTIVITY",
  meal: "MEAL IDEA", travel: "GETTING THERE", free: "FREE TIME", rest: "REST DAY",
};

function BlockRow({ b }: { b: Block }) {
  const quiet = b.kind === "free" || b.kind === "travel" || b.kind === "meal";
  return (
    <li className={`tl-row tl-${b.kind} ${quiet ? "quiet" : ""}`}>
      <span className="tl-time code">{clock(b.start)}<br /><small>{clock(b.end)}</small></span>
      <div className="tl-body">
        <p className="tl-kind code">{KIND[b.kind]}
          {b.badge === "booked" && <span className="badge badge-booked">BOOKED</span>}
          {b.badge === "book_ahead" && <span className="badge badge-ahead">BOOK AHEAD{b.book_by ? ` · by ${dayMonth(b.book_by)}` : ""}</span>}
          {b.badge === "suggestion" && <span className="badge">SUGGESTION</span>}
        </p>
        <p className="tl-title">{b.title}</p>
        {b.detail && <p className="tl-detail">{b.detail}</p>}
        <div className="tl-foot">{b.amount ? <span className="code">{inr(b.amount)}</span> : null}<SourceChip source={b.source} /></div>
      </div>
    </li>
  );
}

function DayCard({ d, busy }: { d: Day; busy: boolean }) {
  // the buttons read the latest brief at click time (the store is module-level)
  const light = () => void proposeEdit({ light_days: [...(getState().brief?.light_days ?? []), d.date] });
  const rest = () => void proposeEdit({ rest_days: [...(getState().brief?.rest_days ?? []), d.date] });
  return (
    <article className="day-card" aria-label={d.title}>
      <header className="day-head">
        <div><p className="code">{weekday(d.date).toUpperCase()} {dayMonth(d.date).toUpperCase()}</p><h3>{d.title}</h3></div>
        <div className="day-facts">
          {d.weather && <span className="wx" title={`${d.weather.kind}. Rain on about ${d.weather.rainy_days_pct}% of days.`}>
            <span className="code">USUALLY</span> {Math.round(d.weather.low_c)}–{Math.round(d.weather.high_c)}°C · {d.weather.rainy_days_pct}% rainy
            <SourceChip source={d.weather.source} label="NASA POWER" /></span>}
          <span className="code">{inr(d.cost)} THIS DAY</span>
          {d.walk_km > 0 && <span className="code">~{d.walk_km} KM WALKING</span>}
        </div>
      </header>
      {d.holidays.map((h) => <p key={h.name} className="holiday code">PUBLIC HOLIDAY · {h.name}: some places close or change hours <SourceChip source={h.source} label="Nager.Date" /></p>)}
      <ol className="timeline">{d.blocks.map((b) => <BlockRow key={b.id} b={b} />)}</ol>
      {d.tips.length > 0 && (
        <ul className="day-tips" aria-label="Practical tips">{d.tips.map((t) => (
          <li key={t.title}><span className="code">TIP · {t.title.toUpperCase()}</span> {t.text} <SourceChip source={t.source} /></li>))}</ul>)}
      {d.activities > 0 && (
        <div className="day-actions">
          <button type="button" className="chip" disabled={busy} onClick={light}>Make this day lighter</button>
          <button type="button" className="chip" disabled={busy} onClick={rest}>Make it a rest day</button>
        </div>)}
    </article>
  );
}

export function DayTab() {
  const s = useWorkspace();
  if (!s.selected) return <Empty title="Open a trip to see it day by day">Choose one of the options on the Overview tab.</Empty>;
  if (!s.bundle) return <p className="plan-wait"><Spinner label="Building the day-by-day plan…" /></p>;
  const plan = s.bundle.dayplan;
  return (
    <div className="day-tab">
      <header className="pane-head"><h2>Day by day</h2><span className="code">{plan.days.length} DAYS · {plan.violations.length === 0 ? "NO OVERLAPS · OPENING HOURS RESPECTED" : "PROBLEM: " + plan.violations[0]}</span></header>
      {plan.days.map((d) => <DayCard key={d.date} d={d} busy={s.busy !== "idle"} />)}
      <details className="assume-box"><summary className="code">HOW THESE TIMES ARE ESTIMATED</summary>
        <ul>{plan.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></details>
    </div>
  );
}
