import { useState, type DragEvent } from "react";

import { Empty, SourceChip, Spinner, clock, dayMonth, inr, monthLong, weekday, weekdayLong } from "./Bits";
import type { ActivityOptions, Block, Day, DayEditOp } from "./types";
import { dayEdit, getState, loadBundle, proposeEdit, selectedOption, useWorkspace } from "./useWorkspace";
import { ws } from "./wsApi";

const KIND: Record<Block["kind"], string> = {
  flight: "Flight", layover: "Connection", transfer: "Transfer", checkin: "Check-in", checkout: "Check-out", activity: "Activity",
  meal: "Meal idea", travel: "Getting there", free: "Free time", rest: "Rest day",
};

// Lock, swap and move for one activity. Every choice is a re-solve the traveller confirms (nothing changes silently).
function ActivityTools({ b }: { b: Block }) {
  const s = useWorkspace();
  const [panel, setPanel] = useState<"swap" | "move" | null>(null);
  const [opts, setOpts] = useState<ActivityOptions | null>(null);
  const [failed, setFailed] = useState(false);
  const id = b.ref as string;
  const itn = selectedOption(s)?.itinerary;
  const locked = s.brief?.must_do.some((m) => m.activity_id === id) ?? false;
  const busy = s.busy !== "idle";

  const show = async (p: "swap" | "move") => {
    if (panel === p) { setPanel(null); return; }
    setPanel(p);
    if (opts || !s.brief || !itn) return;
    try { setOpts(await ws.activityOptions(s.brief, itn, id, s.today)); } catch { setFailed(true); }
  };
  const done = (edit: DayEditOp) => { setPanel(null); void dayEdit(edit); };

  return (
    <div className="act-tools">
      <button type="button" className="chip" aria-pressed={locked} disabled={busy} onClick={() => done({ op: locked ? "unlock" : "lock", activity_id: id })}>
        {locked ? "Locked · tap to unlock" : "Lock this"}</button>
      <button type="button" className="chip" aria-expanded={panel === "swap"} disabled={busy} onClick={() => void show("swap")}>Swap for another</button>
      <button type="button" className="chip" aria-expanded={panel === "move"} disabled={busy} onClick={() => void show("move")}>Move to another day</button>
      {panel && (
        <div className="act-panel" role="group" aria-label={panel === "swap" ? "Swap this activity" : "Move this activity"}>
          {failed && <p className="tl-detail">Could not load the choices. Please try again.</p>}
          {!failed && !opts && <p className="tl-detail"><Spinner label="Looking for choices…" /></p>}
          {opts && panel === "swap" && (opts.alternatives.length === 0
            ? <p className="tl-detail">There is nothing else to swap in for this city.</p>
            : <ul className="alt-list">{opts.alternatives.map((a) => (
              <li key={a.activity_id}>
                <button type="button" className="alt-pick" disabled={busy} onClick={() => done({ op: "swap", activity_id: id, to_activity_id: a.activity_id })}>
                  <span className="tl-title">{a.name}</span>
                  <span className="code">{a.same_kind ? "Same kind" : a.tag} · {inr(a.price)} each · {Math.floor(a.duration_min / 60)} h {String(a.duration_min % 60).padStart(2, "0")} min</span>
                </button>
                <SourceChip source={a.source} />
              </li>))}</ul>)}
          {opts && panel === "move" && (opts.days.length === 0
            ? <p className="tl-detail">There is no other day in this city where it is open.</p>
            : <label className="move-pick"><span className="code">Move to</span>
              <select defaultValue="" disabled={busy} onChange={(e) => e.target.value && done({ op: "move", activity_id: id, to_date: e.target.value })}>
                <option value="" disabled>Choose a day…</option>
                {opts.days.map((d) => <option key={d} value={d}>{weekday(d)} {dayMonth(d)}</option>)}
              </select></label>)}
        </div>)}
    </div>
  );
}

function BlockRow({ b }: { b: Block }) {
  const quiet = b.kind === "free" || b.kind === "travel" || b.kind === "meal";
  const movable = b.kind === "activity" && !!b.ref;
  return (
    <li className={`tl-row tl-${b.kind} ${quiet ? "quiet" : ""} ${movable ? "movable" : ""}`} draggable={movable || undefined}
      onDragStart={movable ? (e) => { e.dataTransfer.setData("text/plain", b.ref as string); e.dataTransfer.effectAllowed = "move"; } : undefined}>
      <span className="tl-time code">{clock(b.start)}<br /><small>{clock(b.end)}</small></span>
      <div className="tl-body">
        <p className="tl-kind code">{KIND[b.kind]}
          {b.badge === "booked" && <span className="badge badge-booked">Booked</span>}
          {b.badge === "book_ahead" && <span className="badge badge-ahead">Book ahead{b.book_by ? ` · by ${dayMonth(b.book_by)}` : ""}</span>}
          {b.badge === "suggestion" && <span className="badge">Suggestion</span>}
        </p>
        <p className="tl-title">{b.title}</p>
        {b.detail && <p className="tl-detail">{b.detail}</p>}
        <div className="tl-foot">{b.amount ? <span className="code">{inr(b.amount)}</span> : null}<SourceChip source={b.source} /></div>
        {movable && <ActivityTools b={b} />}
      </div>
    </li>
  );
}

function DayCard({ d, busy }: { d: Day; busy: boolean }) {
  // the buttons read the latest brief at click time (the store is module-level)
  const light = () => void proposeEdit({ light_days: [...(getState().brief?.light_days ?? []), d.date] });
  const rest = () => void proposeEdit({ rest_days: [...(getState().brief?.rest_days ?? []), d.date] });
  const [over, setOver] = useState(false);
  const drop = (e: DragEvent<HTMLElement>) => {
    e.preventDefault();
    setOver(false);
    const id = e.dataTransfer.getData("text/plain");
    if (id && !busy && !d.blocks.some((b) => b.ref === id && b.kind === "activity")) void dayEdit({ op: "move", activity_id: id, to_date: d.date });
  };
  return (
    <article className={`day-card ${over ? "drop-ok" : ""}`} aria-label={d.title}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={drop}>
      <header className="day-head">
        <div className="day-date"><b>{Number(d.date.slice(8, 10))}</b><span>{monthLong(d.date)}<br />{weekdayLong(d.date)}</span></div>
        <div className="day-name"><p className="code">Day {d.day_no}</p><h3>{d.title.replace(/^Day \d+ · /, "")}</h3></div>
        <div className="day-facts">
          {d.weather && <span className="wx" title={`${d.weather.kind}. Rain on about ${d.weather.rainy_days_pct}% of days.`}>
            <span className="code">Usually</span> {Math.round(d.weather.low_c)}–{Math.round(d.weather.high_c)}°C · {d.weather.rainy_days_pct}% rainy
            <SourceChip source={d.weather.source} label="NASA POWER" /></span>}
          <span className="code">{inr(d.cost)} this day</span>
          {d.walk_km > 0 && <span className="code">~{d.walk_km} km walking</span>}
        </div>
      </header>
      {d.holidays.map((h) => <p key={h.name} className="holiday code">Public holiday · {h.name}: some places close or change hours <SourceChip source={h.source} label="Nager.Date" /></p>)}
      <ol className="timeline">{d.blocks.map((b) => <BlockRow key={b.id} b={b} />)}</ol>
      {d.tips.length > 0 && (
        <ul className="day-tips" aria-label="Practical tips">{d.tips.map((t) => (
          <li key={t.title}><b>{t.title}.</b> {t.text} <SourceChip source={t.source} /></li>))}</ul>)}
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
  if (!s.bundle && s.busy === "idle" && s.error) return (
    <Empty title="The day-by-day plan did not load">
      <p>{s.error}</p>
      <button type="button" className="btn" onClick={() => void loadBundle()}>Try again</button>
    </Empty>);
  if (!s.bundle) return <p className="plan-wait"><Spinner label="Building the day-by-day plan…" /></p>;
  const plan = s.bundle.dayplan;
  return (
    <div className="day-tab">
      <header className="pane-head"><h2>Day by day</h2><span className="code">{plan.days.length} days · {plan.violations.length === 0 ? "no overlaps, opening hours respected" : "problem: " + plan.violations[0]}</span></header>
      {plan.days.map((d) => <DayCard key={d.date} d={d} busy={s.busy !== "idle"} />)}
      <details className="assume-box"><summary className="code">How these times are estimated</summary>
        <ul>{plan.assumptions.map((a) => <li key={a}>{a}</li>)}</ul></details>
    </div>
  );
}
