import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import "./watch.css";
import { along, boardDate, daysBetween, inr, inrCompact, KIND_LABEL, shortDate } from "./format";
import { fetchReport, type Issue, type Rules, type State, type Trip, type TripBrief, watchApi } from "./watchApi";

type SimReport = {
  trips_booked: number;
  events: { supplier_events: number; detected: number; missed: number; detected_before_service_date: number; lag_days_median: number };
  issues: { total: number; handled_automatically: number; needed_a_person: number };
  fixes: { proposed: number; proved: number; applied: number; penalties_paid: number; cancel_refund_penalties_avoided: number };
  money_found: { price_drop_rebooks: number; savings_captured: number; upgrades_sold?: number; upsell_value?: number };
  api_calls: { saved_pct: number; surely: { calls: number }; check_daily: { calls: number } };
};

type Decide = (id: string, action: "approve" | "dismiss", by?: "agent" | "traveller") => void;

/** A date as split-flap tiles; a changed tile flips (CSS animation restarts on a new key). */
function FlapDate({ iso }: { iso: string }) {
  const text = boardDate(iso);
  return (
    <span className="flap-text watch-clock" aria-label={text} role="img">
      {[...text].map((ch, i) => (
        <span className="flap" key={i} aria-hidden="true">
          <span key={`${i}-${ch}`} className="flap-face">{ch === " " ? " " : ch}</span>
        </span>
      ))}
    </span>
  );
}

function Kpis({ state }: { state: State }) {
  const s = state.summary;
  const tiles: [string, string, string?][] = [
    ["Trips under watch", String(s.active), `${s.trips} booked`],
    ["Booking value watched", inrCompact(s.booked_value)],
    ["Need a decision", String(s.open_issues)],
    ["Handled with no one", String(s.auto_handled), "platform rules"],
    ["Found in price drops", inrCompact(s.savings_captured)],
    ["Penalties avoided", inrCompact(s.penalties_avoided), "vs cancel and refund"],
    ["Premium & extras sold", inrCompact(s.upsell_value), `agents earned ${inrCompact(s.agent_markup)}`],
    ["Cost of watching", inr(state.meter.surely.cost_inr), `${state.meter.saved_pct}% below checking daily`],
  ];
  return (
    <section className="kpis" aria-label="Across every watched trip">
      {tiles.map(([k, v, sub]) => (
        <div key={k} className="kpi"><span className="code">{k.toUpperCase()}</span><b>{v}</b>{sub && <small>{sub}</small>}</div>
      ))}
    </section>
  );
}

function RiskBar({ score, level }: { score: number; level: string }) {
  return (
    <span className={`risk risk-${level}`} title={`risk ${score}/100`}>
      <span className="risk-track"><span style={{ width: `${Math.max(4, score)}%` }} /></span>
      <span className="code">{level === "done" ? "HOME" : level.toUpperCase()}</span>
    </span>
  );
}

function Book({ trips, selected, now, onPick }: { trips: TripBrief[]; selected: string | null; now: string; onPick: (id: string) => void }) {
  const rows = [...trips].sort((a, b) => b.risk.score - a.risk.score || a.departure.localeCompare(b.departure));
  return (
    <section className="panel" aria-labelledby="book-h">
      <div className="panel-head"><h2 id="book-h">The book</h2><span className="code">{trips.length} TRIPS · SORTED BY RISK</span></div>
      <div className="table-wrap">
        <table className="book">
          <thead>
            <tr><th>Risk</th><th>Trip</th><th>Route</th><th>Departs</th><th>Agent</th><th className="num">Value</th><th className="num">Open</th><th>Why</th></tr>
          </thead>
          <tbody>
            {rows.map((t) => {
              const d = daysBetween(now, t.departure);
              return (
                <tr key={t.id} className={t.id === selected ? "row-on" : ""} onClick={() => onPick(t.id)}>
                  <td><RiskBar score={t.risk.score} level={t.risk.level} /></td>
                  <td><button type="button" className="link" onClick={() => onPick(t.id)}>{t.id}</button> {t.name}</td>
                  <td className="code">{t.route.join(" · ")}</td>
                  <td className="code">{t.status === "completed" ? "HOME" : d > 0 ? `T−${d}` : "TRAVELLING"}</td>
                  <td>{t.agent.split(",")[0]}</td>
                  <td className="num">{inr(t.value)}</td>
                  <td className="num">{t.open || ""}</td>
                  <td className="why">{t.risk.reasons.slice(0, 2).join(" · ")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Journey({ trip, now, story }: { trip: Trip; now: string; story: State["story"] }) {
  const start = trip.booked_at;
  const end = trip.return;
  const pct = (d: string) => `${(along(start, end, d) * 100).toFixed(2)}%`;
  const left = daysBetween(now, trip.departure);
  return (
    <div className="journey" aria-label="Trip timeline from booking to return">
      <div className="journey-line">
        <span className="journey-done" style={{ width: pct(now) }} />
        {story.map((s) => (
          <span key={s.at + s.text} className="journey-tick" style={{ left: pct(s.at) }} title={`${shortDate(s.at)}: ${s.text}`} />
        ))}
        {trip.issues.filter((i) => i.kind !== "deadline").map((i) => (
          <span key={i.id} className={`journey-dot dot-${i.status}`} style={{ left: pct(i.detected_at) }} title={`${shortDate(i.detected_at)}: ${i.title}`} />
        ))}
        <span className="journey-dep" style={{ left: pct(trip.departure) }} />
        <span className="journey-now" style={{ left: pct(now) }} />
      </div>
      <div className="journey-labels code">
        <span>BOOKED {shortDate(start).toUpperCase()}</span>
        <span>{trip.status === "completed" ? "TRIP COMPLETED" : left > 0 ? `${left} DAYS TO DEPARTURE` : left === 0 ? "DEPARTS TODAY" : "TRAVELLING"}</span>
        <span>HOME {shortDate(end).toUpperCase()}</span>
      </div>
    </div>
  );
}

function MoneyRow({ issue }: { issue: Issue }) {
  const m = issue.money;
  if (issue.kind === "price_drop") {
    const split = m.split;
    return (
      <dl className="money">
        <div><dt>Saving</dt><dd>{inr(m.captured ?? m.saving)}</dd></div>
        {split && <div><dt>Traveller · agent · platform</dt><dd>{inr(split.traveller)} · {inr(split.agent)} · {inr(split.platform)}</dd></div>}
      </dl>
    );
  }
  if (issue.kind === "upgrade_offer") {
    return (
      <dl className="money">
        <div><dt>Published rate</dt><dd className="was">{inr(m.published)}</dd></div>
        <div><dt>On offer</dt><dd>{inr(m.offered)}</dd></div>
        <div><dt>Traveller pays extra</dt><dd>{inr(m.traveller_pays)}</dd></div>
        <div><dt>Agent markup</dt><dd>{inr(m.markup)}</dd></div>
      </dl>
    );
  }
  if (issue.kind === "deadline") return <dl className="money"><div><dt>Free to cancel until the deadline</dt><dd>{inr(m.at_risk)}</dd></div></dl>;
  if (m.penalties === undefined) return null;
  return (
    <dl className="money">
      <div><dt>Penalties</dt><dd>{inr(m.penalties_actual ?? m.penalties)}</dd></div>
      <div><dt>Price difference</dt><dd>{inr(m.delta)}</dd></div>
      {m.extra_for_traveller !== undefined && <div><dt>Extra for the traveller</dt><dd>{inr(m.extra_for_traveller)}</dd></div>}
      {m.cancel_refund_penalties !== undefined && <div><dt>Cancel and refund would cost</dt><dd>{inr(m.cancel_refund_penalties)}</dd></div>}
    </dl>
  );
}

export function IssueCard({ issue, busy, onDecide, tripLabel }: { issue: Issue; busy: boolean; onDecide: Decide; tripLabel?: string }) {
  const p = issue.proposal;
  const open = issue.status === "open";
  const btn = (label: string, action: "approve" | "dismiss", by?: "agent" | "traveller", ghost = false) => (
    <button type="button" className={ghost ? "btn btn-ghost" : "btn"} disabled={busy} onClick={() => onDecide(issue.id, action, by)}>{label}</button>
  );
  return (
    <article className={`issue issue-${issue.severity} ${open ? "" : "issue-done"}`}>
      <header className="issue-head code">
        <span className="issue-kind">{KIND_LABEL[issue.kind] ?? issue.kind.toUpperCase()}</span>
        <span>{tripLabel ? `${tripLabel} · ` : ""}{shortDate(issue.detected_at).toUpperCase()} · {issue.days_to_departure > 0 ? `T−${issue.days_to_departure}` : "IN TRIP"}</span>
      </header>
      <h3>{issue.title}</h3>
      <p>{issue.detail}</p>
      <MoneyRow issue={issue} />
      {p && p.type === "itinerary" && (
        <div className="fix">
          <p className="code fix-head">
            PROPOSED FIX · {p.changed.length} CHANGE{p.changed.length === 1 ? "" : "S"} · {p.kept} KEPT
            {p.proof.passed && <span className="stamp">PROVED {p.proof.checks}/{p.proof.checks}</span>}
          </p>
          <ul>
            {p.changed.map((c, i) => (
              <li key={i}><span className="was">{c.before ?? "—"}</span> → <b>{c.after ?? "removed"}</b></li>
            ))}
          </ul>
        </div>
      )}
      {p && p.type === "upgrade" && p.proof.passed && (
        <p className="code fix-head">WHOLE PLAN RE-CHECKED <span className="stamp">PROVED {p.proof.checks}/{p.proof.checks}</span></p>
      )}
      {open ? (
        <div className="actions">
          {issue.options.includes("apply") && issue.needs === "traveller" && btn("Traveller approves", "approve", "traveller")}
          {issue.options.includes("apply") && btn("Apply fix", "approve", "agent", issue.needs === "traveller")}
          {issue.options.includes("upgrade") && btn("Traveller accepts", "approve", "traveller")}
          {issue.options.includes("rebook") && btn("Rebook for less", "approve")}
          {issue.options.includes("keep") && btn("Keep booking", "approve")}
          {issue.options.includes("accept") && btn("Accept", "approve")}
          {issue.options.includes("dismiss") && btn(issue.kind === "upgrade_offer" ? "Not interested" : "Dismiss", "dismiss", undefined, true)}
          <span className="code needs">{issue.needs === "traveller" ? "TRAVELLER'S CALL" : "NEEDS AGENT"}</span>
        </div>
      ) : (
        <p className="code decided">{issue.status === "auto_applied" ? "HANDLED AUTOMATICALLY" : issue.status.toUpperCase()}
          {issue.decided_by ? ` · ${issue.decided_by.toUpperCase()}` : ""}</p>
      )}
    </article>
  );
}

function RulesPanel({ rules, busy, onChange }: { rules: Rules; busy: boolean; onChange: (r: Rules) => void }) {
  const pct = (x: number) => `${Math.round(x * 100)}%`;
  const toggle = (key: keyof Rules, label: string) => (
    <label className="toggle">
      <input type="checkbox" checked={Boolean(rules[key])} disabled={busy} onChange={(e) => onChange({ ...rules, [key]: e.target.checked })} />
      {label}
    </label>
  );
  return (
    <section className="panel" aria-labelledby="rules-h">
      <div className="panel-head"><h2 id="rules-h">Platform rules</h2><span className="code">SET BY TBO, NOT BY EACH AGENT</span></div>
      {toggle("auto_accept_safe_retimes", "Accept airline retimes automatically when every connection still works")}
      {toggle("auto_rebook_price_drops", "Rebook price drops automatically (same room, still free to cancel)")}
      {toggle("upgrade_offers", "Offer premium rooms on deal to travellers already booked in that city")}
      {toggle("auto_keep_at_deadline", "Keep bookings at their free-cancellation deadline when nothing on the trip is at risk")}
      <ul className="facts code">
        <li>PRICE DROP WORTH ACTING ON: ≥ {inr(rules.price_drop_min_inr)} AND ≥ {pct(rules.price_drop_min_pct)}</li>
        <li>SAVING SPLIT: TRAVELLER {pct(rules.share_traveller)} · AGENT {pct(rules.share_agent)} · PLATFORM {pct(rules.share_platform)}</li>
        <li>UPGRADES: ≥ {pct(rules.upgrade_min_discount_pct)} BELOW PUBLISHED, ≤ {pct(rules.upgrade_max_extra_pct)} EXTRA · AGENT MARKUP {pct(rules.agent_markup_pct)}</li>
        <li>TRAVELLER SELF-SERVE CHANGES UP TO {inr(rules.self_serve_change_max_inr)}</li>
        <li>DEADLINE WARNING {rules.deadline_warning_days} DAYS AHEAD</li>
      </ul>
    </section>
  );
}

function MeterPanel({ state }: { state: State }) {
  const m = state.meter;
  const max = Math.max(1, m.check_daily.calls);
  return (
    <section className="panel" aria-labelledby="meter-h">
      <div className="panel-head"><h2 id="meter-h">What watching costs</h2><span className="code">{m.saved_pct}% FEWER CALLS</span></div>
      <p className="small">TBO's APIs do not push changes, so every check is a paid call. Surely checks rarely when nothing is at
        stake and often when it matters, and one city search covers both the price check and the upgrade radar.</p>
      <div className="bars">
        <div className="bar-row"><span className="code">SURELY</span>
          <span className="bar"><span style={{ width: `${(100 * m.surely.calls) / max}%` }} /></span>
          <span className="code">{m.surely.calls.toLocaleString("en-IN")} · {inr(m.surely.cost_inr)}</span></div>
        <div className="bar-row"><span className="code">CHECK DAILY</span>
          <span className="bar bar-rose"><span style={{ width: "100%" }} /></span>
          <span className="code">{m.check_daily.calls.toLocaleString("en-IN")} · {inr(m.check_daily.cost_inr)}</span></div>
      </div>
      <p className="code tiny">{m.note.toUpperCase()}</p>
    </section>
  );
}

function PortfolioPanel({ report }: { report: SimReport | null }) {
  if (!report) {
    return (
      <section className="panel"><div className="panel-head"><h2>At scale</h2></div>
        <p className="small">Run <span className="code">uv run --package sutra-eval python -m watch_sim.run</span> to simulate a whole book of trips.</p></section>
    );
  }
  const e = report.events;
  return (
    <section className="panel" aria-labelledby="scale-h">
      <div className="panel-head"><h2 id="scale-h">At scale</h2><span className="code">{report.trips_booked} TRIPS · SIMULATED</span></div>
      <dl className="stats">
        <div><dt>Supplier changes caught before the day</dt><dd>{e.detected_before_service_date}/{e.supplier_events}</dd></div>
        <div><dt>Median time to notice</dt><dd>{e.lag_days_median} days</dd></div>
        <div><dt>Handled without a person</dt><dd>{report.issues.handled_automatically}/{report.issues.total}</dd></div>
        <div><dt>Penalties avoided</dt><dd>{inrCompact(report.fixes.cancel_refund_penalties_avoided - report.fixes.penalties_paid)}</dd></div>
        <div><dt>Found in price drops</dt><dd>{inrCompact(report.money_found.savings_captured)}</dd></div>
        <div><dt>Fewer API calls</dt><dd>{report.api_calls.saved_pct}%</dd></div>
      </dl>
      <p className="code tiny">FROM EVAL/REPORTS/WATCH_SIM.JSON · MOCK TBO PLATFORM · SEEDED</p>
    </section>
  );
}

export function WatchPage() {
  const [state, setState] = useState<State | null>(null);
  const [trip, setTrip] = useState<Trip | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<SimReport | null>(null);
  const [crKind, setCrKind] = useState("extend_city");
  const [crCity, setCrCity] = useState("");
  const [showDone, setShowDone] = useState(false);
  const [tripId, setTripId] = useState<string | null>(null);
  const [scope, setScope] = useState<"all" | "trip">("all");

  const load = useCallback(async () => {
    const s = await watchApi.state();
    setState(s);
    const id = s.trips.find((t) => t.id === tripId)?.id ?? s.trips[0]?.id;
    setTrip(id ? await watchApi.trip(id) : null);
  }, [tripId]);

  useEffect(() => {
    load().catch((e: Error) => setError(`Trip Watch is not reachable: ${e.message}`));
  }, [load]);
  useEffect(() => {
    fetchReport<SimReport>("watch_sim.json").then(setReport).catch(() => undefined);
  }, []);

  const run = async (label: string, fn: () => Promise<unknown>) => {
    setBusy(label);
    setError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const cities = useMemo(() => trip?.spec.cities.map((c) => c.code) ?? [], [trip]);
  useEffect(() => { if (cities.length && !cities.includes(crCity)) setCrCity(cities[cities.length - 1]); }, [cities, crCity]);

  const names = useMemo(() => new Map(state?.trips.map((t) => [t.id, t.name]) ?? []), [state]);
  const pool = scope === "all" ? state?.issues ?? [] : trip?.issues ?? [];
  const open = pool.filter((i) => i.status === "open").sort((a, b) => a.days_to_departure - b.days_to_departure || b.id.localeCompare(a.id));
  const forAgent = open.filter((i) => i.needs === "agent");
  const forTraveller = open.filter((i) => i.needs === "traveller");
  const done = (trip?.issues ?? []).filter((i) => i.status !== "open" && i.status !== "superseded").sort((a, b) => b.id.localeCompare(a.id));
  const now = state?.summary.now ?? "";
  const anyActive = (state?.summary.active ?? 0) > 0;
  const decide: Decide = (id, action, by) => run("decide", () => (action === "dismiss" ? watchApi.dismiss(id) : watchApi.approve(id, by)));

  return (
    <div className="shell watch">
      <header className="topbar">
        <Link to="/story" className="brand">SURELY</Link>
        <nav aria-label="Sections" className="code">
          <Link to="/app">COPILOT</Link>
          <Link to="/watch" aria-current="page" className="current">CONTROL TOWER</Link>
          {trip && <Link to={`/trip/${trip.id}`}>TRAVELLER APP</Link>}
          <Link to="/story">STORY</Link>
        </nav>
        <span className="code banner">MOCK TBO APIS · SYNTHETIC INVENTORY · ILLUSTRATIVE PRICES · SIMULATED CLOCK</span>
      </header>

      <main className="stack watch-stack">
        <section className="watch-hero">
          <div>
            <p className="code eyebrow">CONTROL TOWER · AFTER THE BOOKING</p>
            <h1>Booked months ahead.<br />Kept alive until they're home.</h1>
            <p className="lede">Surely books through TBO's APIs, then watches every flight and hotel: retimes, cancellations,
              hotels that fail to reconfirm, prices that drop while a booking is still free to cancel, premium rooms going
              unsold. Each change arrives with a fix that is already priced and proved, inside rules TBO sets.</p>
          </div>
          {state && trip && (
            <div className="clock-box">
              <span className="code">SIMULATED DATE</span>
              <FlapDate iso={now} />
              <div className="actions">
                <button type="button" className="btn" disabled={!!busy || !anyActive} onClick={() => run("ff", () => watchApi.advance(220, true))}>
                  {busy === "ff" ? "Watching…" : "Fast-forward to next decision"}</button>
                <button type="button" className="btn btn-ghost" disabled={!!busy || !anyActive} onClick={() => run("w", () => watchApi.advance(7, false))}>+1 week</button>
                <button type="button" className="btn btn-ghost" disabled={!!busy || !anyActive} onClick={() => run("m", () => watchApi.advance(30, false))}>+1 month</button>
              </div>
            </div>
          )}
        </section>

        {error && <p className="error" role="alert">{error}</p>}

        {state && !trip && (
          <section className="panel empty">
            <h2>Start the six-month story</h2>
            <p>Book the Mehra family's Florence, Barcelona and Paris trip on 15 December 2026 through the TBO APIs, then
              fast-forward to June. Along the way: hotel promotions, a premium upgrade on offer, two airline retimes (one
              harmless, one that breaks a connection) and a hotel that fails to reconfirm a week before arrival.</p>
            <button type="button" className="btn" disabled={!!busy} onClick={() => run("demo", () => watchApi.demo())}>
              {busy === "demo" ? "Booking through the TBO APIs…" : "Book the demo trip"}</button>
          </section>
        )}

        {state && trip && (
          <>
            <Kpis state={state} />
            {state.trips.length > 1 ? (
              <Book trips={state.trips} selected={trip.id} now={now} onPick={(id) => { setTripId(id); setScope("trip"); }} />
            ) : (
              <section className="panel add-book">
                <p>One trip is a demo. An agency has hundreds. Add 18 more trips, each with its own unscripted supplier events,
                  and watch the whole book at once.</p>
                <button type="button" className="btn" disabled={!!busy} onClick={() => run("agency", () => watchApi.agency(18))}>
                  {busy === "agency" ? "Planning and booking 18 trips…" : "Add the agency's book"}</button>
              </section>
            )}

            <div className="watch-grid">
              <section className="panel" aria-labelledby="inbox-h">
                <div className="panel-head">
                  <h2 id="inbox-h">Needs a decision</h2>
                  {state.trips.length > 1 && (
                    <span className="seg code" role="group" aria-label="Inbox scope">
                      <button type="button" aria-pressed={scope === "all"} onClick={() => setScope("all")}>ALL TRIPS</button>
                      <button type="button" aria-pressed={scope === "trip"} onClick={() => setScope("trip")}>{trip.id}</button>
                    </span>
                  )}
                </div>
                {forAgent.length === 0 && forTraveller.length === 0 && (
                  <p className="quiet">{anyActive ? "Nothing needs anyone right now. Surely is still watching."
                    : "Every trip is complete. Surely watched each one from the day it was booked until the travellers got home."}</p>
                )}
                {forAgent.slice(0, 12).map((i) => (
                  <IssueCard key={i.id} issue={i} busy={!!busy} onDecide={decide} tripLabel={scope === "all" ? `${i.trip_id} ${names.get(i.trip_id) ?? ""}` : undefined} />
                ))}
                {forAgent.length > 12 && <p className="code tiny">+{forAgent.length - 12} MORE, MOST URGENT SHOWN FIRST</p>}
                {forTraveller.length > 0 && (
                  <>
                    <h3 className="sub">Waiting on the traveller</h3>
                    {forTraveller.slice(0, 6).map((i) => (
                      <IssueCard key={i.id} issue={i} busy={!!busy} onDecide={decide} tripLabel={scope === "all" ? `${i.trip_id} ${names.get(i.trip_id) ?? ""}` : undefined} />
                    ))}
                  </>
                )}
              </section>

              <section className="panel" aria-labelledby="trip-h">
                <div className="panel-head">
                  <h2 id="trip-h">{trip.name} · {trip.spec.cities.map((c) => c.code).join(" · ")}</h2>
                  <span className="code">{trip.id} · {trip.agent.split(",")[0].toUpperCase()}</span>
                </div>
                <Journey trip={trip} now={now} story={trip.id === "T-0001" ? state.story : []} />
                <p className="actions"><Link className="btn btn-ghost" to={`/trip/${trip.id}`}>Open the traveller app</Link></p>

                <h3>Bookings at TBO</h3>
                <ul className="items">
                  {trip.items.map((it) => (
                    <li key={it.key + it.booking_id} className={`item ${it.status === "cancelled" ? "item-cancelled" : ""}`}>
                      <span className="code item-kind">{it.kind === "stay" ? "HOTEL" : it.kind.toUpperCase()}{it.connection ? " · CNX" : ""}</span>
                      <span>{it.label}
                        <span className="code ref"> {it.pnr ? `PNR ${it.pnr}` : it.confirmation ? `CONF ${it.confirmation}` : `#${it.booking_id}`}</span>
                        {it.status === "active" && it.next_status && <span className="code ref"> · NEXT CHECK {shortDate(it.next_status).toUpperCase()}</span>}
                      </span>
                      <span className="item-amount">{inr(it.paid)}</span>
                    </li>
                  ))}
                </ul>
                {trip.transfers_note && <p className="code tiny">{trip.transfers_note.toUpperCase()}</p>}

                <div className="cr">
                  <h3>Traveller asks for a change</h3>
                  <div className="cr-row">
                    <select aria-label="Kind of change" value={crKind} onChange={(e) => setCrKind(e.target.value)}>
                      <option value="extend_city">One more night in</option>
                      <option value="shorten_city">One fewer night in</option>
                      <option value="shift_dates">Move the whole trip a day later</option>
                    </select>
                    {crKind !== "shift_dates" && (
                      <select aria-label="City" value={crCity} onChange={(e) => setCrCity(e.target.value)}>
                        {cities.map((c) => <option key={c} value={c}>{c}</option>)}
                      </select>
                    )}
                    <button type="button" className="btn" disabled={!!busy || trip.status !== "active"}
                      onClick={() => { setScope("trip"); run("cr", () => watchApi.change(trip.id, crKind, crKind === "shift_dates" ? undefined : crCity, 1)); }}>
                      {busy === "cr" ? "Pricing…" : "Price it"}</button>
                  </div>
                  <p className="small">Re-planned around what is already booked, every penalty priced, the result proved.</p>
                </div>

                {done.length > 0 && (
                  <button type="button" className="link code" onClick={() => setShowDone((v) => !v)}>
                    {showDone ? "HIDE" : "SHOW"} {done.length} HANDLED ON THIS TRIP</button>
                )}
                {showDone && done.map((i) => <IssueCard key={i.id} issue={i} busy onDecide={() => undefined} />)}

                <h3>Messages to the traveller</h3>
                <ol className="chat">
                  {trip.messages.filter((m) => m.to === "traveller").slice().reverse().map((m, i) => (
                    <li key={i}><span className="code">{shortDate(m.at).toUpperCase()}</span><p>{m.text}</p></li>
                  ))}
                </ol>

                <h3>Timeline</h3>
                <ol className="timeline">
                  {trip.timeline.slice().reverse().map((t, i) => (
                    <li key={i} className={`tl-${t.kind}`}><span className="code">{shortDate(t.at).toUpperCase()}</span> {t.text}</li>
                  ))}
                </ol>
              </section>
            </div>

            <div className="watch-foot">
              <RulesPanel rules={state.rules} busy={!!busy} onChange={(r) => run("rules", () => watchApi.setRules(r))} />
              <MeterPanel state={state} />
              <PortfolioPanel report={report} />
            </div>

            <div className="actions">
              <button type="button" className="btn btn-ghost" disabled={!!busy} onClick={() => { setTripId(null); setScope("all"); run("demo", () => watchApi.demo()); }}>Restart the demo</button>
              <span className="code tiny">EVERYTHING ON THIS PAGE IS SIMULATED: SEE DOCS/TBO_MOCK.MD</span>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

export default WatchPage;
