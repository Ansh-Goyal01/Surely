import { type FormEvent, useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import "./watch.css";
import "./traveller.css";
import { inr, shortDate } from "./format";
import { type Issue, type Suggestion, type TravellerView, watchApi } from "./watchApi";

const WEEKDAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const time = (iso: string) => iso.slice(11, 16);
const PHOTO: Record<string, string> = { PAR: "paris", ROM: "rome", FLR: "florence", BCN: "barcelona", AMS: "amsterdam", IST: "istanbul", DXB: "dubai", KYO: "kyoto" };
const dayName = (iso: string) => `${WEEKDAY[new Date(`${iso.slice(0, 10)}T12:00:00`).getDay()]} ${shortDate(iso)}`;

/** Up to `perCity` ideas from each city, so the list covers the whole trip, not just the first stop. */
function pickVaried(ideas: Suggestion[], perCity: number, total: number): Suggestion[] {
  const seen = new Map<string, number>();
  const out: Suggestion[] = [];
  for (const s of ideas) {
    const n = seen.get(s.city) ?? 0;
    if (n < perCity) {
      out.push(s);
      seen.set(s.city, n + 1);
    }
    if (out.length >= total) break;
  }
  return out;
}

function Decision({ issue, busy, onYes, onNo }: { issue: Issue; busy: boolean; onYes: () => void; onNo: () => void }) {
  const m = issue.money;
  if (issue.kind === "upgrade_offer") {
    return (
      <article className="tv-card tv-offer">
        <p className="code">Upgrade on offer · {m.stars_from}★ → {m.stars_to}★</p>
        <h3>{issue.title.replace(/^Upgrade on offer: /, "").replace(/ for .*$/, "")}</h3>
        <p>Usually <s>{inr(m.published)}</s> for your nights, on offer at {inr(m.offered)}. Your current room is still free
          to cancel, and the rest of your plan has been re-checked.</p>
        <p className="tv-price">{inr(m.traveller_pays)} more</p>
        <div className="actions">
          <button type="button" className="btn" disabled={busy} onClick={onYes}>Upgrade</button>
          <button type="button" className="btn btn-ghost" disabled={busy} onClick={onNo}>No thanks</button>
        </div>
      </article>
    );
  }
  return (
    <article className="tv-card tv-offer">
      <p className="code">Your change, priced</p>
      <h3>{issue.title.replace(/^Traveller asks: /, "")}</h3>
      <p>{issue.detail}</p>
      {issue.proposal && issue.proposal.type === "itinerary" && (
        <ul className="tv-changes">{issue.proposal.changed.map((c, i) => <li key={i}>{c.before ?? "—"} → <b>{c.after ?? "removed"}</b></li>)}</ul>
      )}
      <p className="tv-price">{inr(m.extra_for_traveller)} extra{m.penalties ? `, including ${inr(m.penalties)} in fare penalties` : ""}</p>
      <div className="actions">
        <button type="button" className="btn" disabled={busy} onClick={onYes}>Confirm the change</button>
        <button type="button" className="btn btn-ghost" disabled={busy} onClick={onNo}>Keep my trip as it is</button>
      </div>
    </article>
  );
}

export function TravellerPage() {
  const { id = "" } = useParams();
  const [view, setView] = useState<TravellerView | null>(null);
  const [ideas, setIdeas] = useState<Suggestion[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [answers, setAnswers] = useState<{ q: string; a: string; source: string }[]>([]);
  const [crKind, setCrKind] = useState("extend_city");
  const [crCity, setCrCity] = useState("");

  const load = useCallback(async () => {
    const v = await watchApi.traveller(id);
    setView(v);
    setCrCity((c) => c || v.cities[v.cities.length - 1] || "");
    if (v.trip_status === "active") setIdeas((await watchApi.suggestions(id)).suggestions);
  }, [id]);

  useEffect(() => {
    setMissing(false);
    load().catch((e: Error & { status?: number }) => (e.status === 404 ? setMissing(true) : setError(e.message)));
  }, [load]);

  const bookDemo = async () => {
    setBusy(true);
    setError(null);
    try {
      await watchApi.demo();
      setMissing(false);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const run = async (fn: () => Promise<unknown>, after?: string) => {
    setBusy(true);
    setError(null);
    setNote(null);
    try {
      await fn();
      await load();
      if (after) setNote(after);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const askIt = async (e: FormEvent) => {
    e.preventDefault();
    const question = q.trim();
    if (!question) return;
    setBusy(true);
    try {
      const r = await watchApi.ask(id, question);
      setAnswers((a) => [{ q: question, a: r.answer, source: r.source }, ...a].slice(0, 4));
      setQ("");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const requestChange = () =>
    run(async () => {
      const issue = await watchApi.change(id, crKind, crKind === "shift_dates" ? undefined : crCity, 1);
      if (issue.needs === "agent") {
        setNote(`Priced at ${inr(issue.money.extra_for_traveller)} extra. That is above the self-serve limit, so your agent will confirm it with you.`);
      }
    });

  if (missing && !view) {
    return (
      <div className="shell tv"><main className="stack tv-empty">
        <h1>No trip {id} yet</h1>
        <p>The traveller app shows a trip once it is booked. Book the Mehra family's demo trip to see it, or open Live trips to pick another trip.</p>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="tv-empty-actions">
          <button type="button" className="btn primary" disabled={busy} onClick={bookDemo}>{busy ? "Booking the demo trip…" : "Book the demo trip"}</button>
          <Link to="/watch">Open Live trips</Link>
        </div>
      </main></div>
    );
  }
  if (error && !view) {
    return <div className="shell tv"><main className="stack"><p className="error" role="alert">{error}</p><Link to="/watch">Back to the control tower</Link></main></div>;
  }
  if (!view) return <div className="shell tv"><main className="stack"><p className="code">Loading your trip…</p></main></div>;

  const active = view.trip_status === "active";
  return (
    <div className="shell tv">
      <header className="tv-top">
        <span className="brand">Surely</span>
        <span className="code">Your trip · {view.id}</span>
      </header>
      <p className="code tv-banner">Demo · simulated date {shortDate(view.now)} {view.now.slice(0, 4)} · <Link to="/watch">Control tower</Link></p>

      <main className="tv-main">
        <section className="tv-hero">
          {PHOTO[view.cities[0]] && <img className="tv-photo" src={`/images/surely/${PHOTO[view.cities[0]]}.jpg`} alt="" width={900} height={600} decoding="async" />}
          <p className="code">{view.name} · {view.travellers} traveller{view.travellers > 1 ? "s" : ""}</p>
          <h1>{view.route.join(" · ")}</h1>
          <p className="tv-status">{view.status}</p>
          <p className="code">{dayName(view.departure)} → {dayName(view.return)}</p>
        </section>

        {view.next && active && (
          <section className="tv-next" aria-label="Next up">
            <p className="code">Next up · {dayName(view.next.at)}</p>
            <h2>{view.next.title}</h2>
            <p>{view.next.detail}</p>
          </section>
        )}

        {error && <p className="error" role="alert">{error}</p>}
        {note && <p className="tv-note" role="status">{note}</p>}

        {view.decisions.length > 0 && (
          <section aria-label="Your decisions">
            <h2 className="tv-h">For you to decide</h2>
            {view.decisions.map((d) => (
              <Decision key={d.id} issue={d} busy={busy}
                onYes={() => run(() => watchApi.approve(d.id, "traveller"), d.kind === "upgrade_offer" ? "Upgraded. Your new confirmation is in your messages." : "Done. Your plan below is updated.")}
                onNo={() => run(() => watchApi.dismiss(d.id))} />
            ))}
          </section>
        )}

        <section className="tv-wallet" aria-label="Looked after">
          <div><b>{inr(view.credits)}</b><span>back to you from hotel price drops</span></div>
          <div><b>{view.handled_for_you}</b><span>changes handled for you, from airline retimes to price drops</span></div>
        </section>

        <section aria-label="Day by day">
          <h2 className="tv-h">Day by day</h2>
          <ol className="tv-days">
            {view.days.map((d) => (
              <li key={d.date} className={d.date < view.now.slice(0, 10) ? "tv-past" : ""}>
                <p className="code tv-day">{dayName(d.date)}{d.city ? ` · ${d.city}` : ""}</p>
                {d.events.length === 0 ? <p className="tv-free">Free day{active ? ": see ideas below" : ""}</p> : (
                  <ul>
                    {d.events.map((e, i) => (
                      <li key={i} className={`tv-ev tv-${e.kind}`}>
                        <span className="code">{time(e.at)}</span>
                        <span><b>{e.title}</b>{e.changed && <span className="tv-flag code">New time</span>}<br /><small>{e.detail}</small></span>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ol>
        </section>

        {active && ideas.length > 0 && (
          <section aria-label="Things to do">
            <h2 className="tv-h">Things to do in your free time</h2>
            <p className="small">Picked for your interests and checked against your whole plan: opening hours, your flights, your hotels.</p>
            <div className="tv-ideas">
              {pickVaried(ideas, 2, 6).map((s) => (
                <article key={s.activity_id + s.day} className="tv-card">
                  <p className="code">{dayName(s.day)} · {time(s.start)}–{time(s.end)} · {s.city}</p>
                  <h3>{s.name}</h3>
                  <p className="small">{s.why}</p>
                  <div className="actions">
                    <button type="button" className="btn" disabled={busy} onClick={() => run(() => watchApi.addActivity(id, s), `Booked ${s.name}.`)}>Book · {inr(s.total)}</button>
                  </div>
                </article>
              ))}
            </div>
          </section>
        )}

        {active && (
          <section className="tv-card" aria-label="Need a change">
            <h2 className="tv-h">Need a change?</h2>
            <div className="cr-row">
              <select aria-label="Kind of change" value={crKind} onChange={(e) => setCrKind(e.target.value)}>
                <option value="extend_city">One more night in</option>
                <option value="shorten_city">One fewer night in</option>
                <option value="shift_dates">Move the trip a day later</option>
              </select>
              {crKind !== "shift_dates" && (
                <select aria-label="City" value={crCity} onChange={(e) => setCrCity(e.target.value)}>
                  {view.cities.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              )}
              <button type="button" className="btn" disabled={busy} onClick={requestChange}>{busy ? "Pricing…" : "See the cost"}</button>
            </div>
            <p className="small">You'll see the exact extra cost before anything changes. Small changes you can confirm yourself.</p>
          </section>
        )}

        <section className="tv-card" aria-label="Ask about your booking">
          <h2 className="tv-h">Ask about your booking</h2>
          <form className="cr-row" onSubmit={askIt}>
            <input aria-label="Your question" value={q} onChange={(e) => setQ(e.target.value)} placeholder="When is my flight? Can I still cancel?" maxLength={500} />
            <button type="submit" className="btn" disabled={busy || !q.trim()}>Ask</button>
          </form>
          {answers.map((a, i) => (
            <div key={i} className="tv-qa"><p className="code">You asked: {a.q}</p><p>{a.a}</p><p className="code tiny">{a.source === "agent" ? "Sent to your agent" : "From your booking record"}</p></div>
          ))}
        </section>

        <section aria-label="Messages">
          <h2 className="tv-h">Messages</h2>
          <ol className="chat">
            {view.messages.map((m, i) => (
              <li key={i}><span className="code">{shortDate(m.at)}</span><p>{m.text}</p></li>
            ))}
          </ol>
          <p className="code tiny">Your agent: {view.agent}</p>
        </section>
      </main>
    </div>
  );
}

export default TravellerPage;
