import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { api, ApiError, type Booking, type SimOut } from "../../api";
import { BookingPanel, DisruptionConsole, RepairDiff } from "../Console";
import { Empty, SourceChip, Spinner, clock, inr } from "./Bits";
import type { Bundle, FactItem } from "./types";
import { selectedOption, useWorkspace } from "./useWorkspace";
import { saveFile } from "./wsApi";

const HOLD_MINUTES = 30; // simulated hold window
const read = (k: string): string | null => { try { return localStorage.getItem(k); } catch { return null; } };
const write = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* storage blocked */ } };

/** Loads the quote the selected trip was registered as (every option is stored as a quoted booking). */
function useBooking(bookingId: string | null) {
  const [booking, setBooking] = useState<Booking | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    setBooking(null);
    setError(null);
    if (!bookingId) return;
    api.trip(bookingId).then(setBooking).catch((e: unknown) => setError(e instanceof ApiError ? e.message : "Could not open the booking."));
  }, [bookingId]);
  return { booking, setBooking, error };
}

function findFact(bundle: Bundle, section: string, title: string): FactItem | undefined {
  return bundle.bygo.countries.flatMap((c) => c.sections).filter((x) => x.key === section).flatMap((x) => x.items).find((i) => i.title === title);
}

const STEPS = ["Review", "Hold all items", "Pay (simulated)", "Confirm"];

function Documents({ booking, bundle }: { booking: Booking; bundle: Bundle | null }) {
  const [status, setStatus] = useState<Record<string, string>>(() => { try { return JSON.parse(read("sutra.docs.v1") ?? "{}"); } catch { return {}; } });
  const set = (k: string, v: string) => { const next = { ...status, [k]: v }; setStatus(next); write("sutra.docs.v1", JSON.stringify(next)); };
  const rows = useMemo(() => {
    const out: { key: string; label: string; fact?: FactItem; auto?: string }[] = [];
    if (bundle) {
      const pass = findFact(bundle, "entry_visa", "Passport validity");
      const visa = findFact(bundle, "entry_visa", "Visa needed");
      const ins = findFact(bundle, "insurance", "Travel medical insurance");
      if (pass) out.push({ key: "passport", label: "Passport valid at least 3 months after you leave the Schengen area", fact: pass });
      if (visa) out.push({ key: "visa", label: "Schengen visa (apply 6 months to 15 days before)", fact: visa });
      if (ins) out.push({ key: "insurance", label: "Travel medical insurance certificate", fact: ins });
    }
    out.push({ key: "bookings", label: "Bookings confirmed", auto: booking.status === "confirmed" ? "Done" : booking.status === "held" ? "In progress" : "To do" });
    return out;
  }, [bundle, booking.status]);
  return (
    <section aria-label="Documents checklist"><h3>Documents checklist</h3>
      <ul className="doc-list">{rows.map((r) => (
        <li key={r.key}>
          <span>{r.label}{r.fact && <><br /><small>{r.fact.text}</small><SourceChip source={r.fact.source} /></>}</span>
          {r.auto ? <span className="code badge">{r.auto.toUpperCase()}</span> : (
            <select aria-label={`Status: ${r.label}`} value={status[r.key] ?? "To do"} onChange={(e) => set(r.key, e.target.value)}>
              <option>To do</option><option>In progress</option><option>Done</option></select>)}
        </li>))}</ul>
      <p className="code note">Rules change: confirm on the official sites linked in Before you go.</p>
    </section>
  );
}

export function BookingsTab() {
  const s = useWorkspace();
  const opt = selectedOption(s);
  const { booking, setBooking, error } = useBooking(opt?.bookingId ?? null);
  const [paid, setPaid] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const [err, setErr] = useState<string | null>(null);
  const id = booking?.id;
  useEffect(() => { if (id) setPaid(read(`sutra.paid.${id}`) === "1"); }, [id]);
  useEffect(() => { const t = setInterval(() => setNow(Date.now()), 20_000); return () => clearInterval(t); }, []);
  useEffect(() => { if (booking?.status === "held" && !read(`sutra.hold.${booking.id}`)) write(`sutra.hold.${booking.id}`, new Date().toISOString()); }, [booking?.status, booking?.id]);

  if (!opt || !s.brief) return <Empty title="Open a trip to book it">Choose one of the options on the Overview tab.</Empty>;
  if (error) return <p role="alert" className="error">{error}</p>;
  if (!booking) return <p className="plan-wait"><Spinner label="Opening the booking…" /></p>;

  const stepIdx = booking.status === "confirmed" ? 3 : booking.status === "held" ? (paid ? 3 : 2) : 1;
  const heldAt = read(`sutra.hold.${booking.id}`);
  const expires = heldAt ? new Date(Date.parse(heldAt) + HOLD_MINUTES * 60_000) : null;
  const left = expires ? Math.max(0, Math.round((expires.getTime() - now) / 60_000)) : null;
  const docBody = { brief: s.brief, itinerary: opt.itinerary, today: s.today, booking };
  const doc = async (path: string, name: string) => { setErr(null); try { await saveFile(path, docBody, name); } catch (e) { setErr(e instanceof ApiError ? e.message : "Could not build the document."); } };
  return (
    <div className="bookings-tab">
      <header className="pane-head"><h2>Bookings and documents</h2><span className="code">SIMULATED · NOTHING REAL IS BOOKED OR CHARGED</span></header>
      <ol className="steps" aria-label="Booking steps">{STEPS.map((x, i) => <li key={x} className={i < stepIdx ? "done" : i === stepIdx ? "now" : ""}><span className="code">{i + 1}</span> {x}</li>)}</ol>
      <p className="note-box">Total {inr(booking.total)}. Holding and booking each need your one-time approval; a failure part-way rolls everything back.</p>
      {booking.status === "held" && expires && (
        <p role="status" className="code hold-line">HOLD EXPIRES AT {clock(expires.toISOString().replace("Z", ""))} UTC · {left} MIN LEFT (SIMULATED {HOLD_MINUTES}-MINUTE HOLD)</p>)}
      {booking.status === "held" && !paid && (
        <section className="pay-card" aria-label="Payment step (simulated)"><h3>Payment (simulated)</h3>
          <p>This is a mock payment. No card number is asked for and no money moves.</p>
          <button type="button" className="btn" onClick={() => { write(`sutra.paid.${booking.id}`, "1"); setPaid(true); }}>Pay {inr(booking.total)} (simulated)</button></section>)}
      <BookingPanel booking={booking} names={s.names} onChange={setBooking}
        bookGate={{ allowed: paid, hint: "Complete the simulated payment above, then approve and book." }} />
      <section aria-label="Wallet"><h3>Wallet</h3>
        <p>E-tickets and vouchers as one PDF, one page per item, with the booking reference and a QR placeholder. Items not yet confirmed are watermarked PROVISIONAL.</p>
        <div className="actions">
          <button type="button" className="btn" onClick={() => doc("/api/ws/doc/wallet", "surely-wallet.pdf")}>Download wallet (PDF)</button>
          <button type="button" className="btn btn-ghost" onClick={() => doc("/api/ws/doc/visa", "surely-visa-support-itinerary.pdf")}>Visa-support itinerary (PDF)</button>
        </div>
        <p className="code note">The visa-support itinerary is a supporting document. Check your consulate&apos;s checklist.</p>
        {err && <p role="alert" className="error">{err}</p>}
      </section>
      {booking.status === "confirmed" && <WatchHandover booking={booking} itinerary={opt.itinerary} />}
      <Documents booking={booking} bundle={s.bundle} />
    </div>
  );
}

/** After confirmation: book the same itinerary through the (mock) TBO APIs and hand it to Trip Watch. */
function WatchHandover({ booking, itinerary }: { booking: Booking; itinerary: unknown }) {
  const [state, setState] = useState<"idle" | "busy" | "done">("idle");
  const [msg, setMsg] = useState<string | null>(null);
  const start = async () => {
    setState("busy");
    setMsg(null);
    try {
      const res = await fetch("/api/ws/watch/book", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ spec: booking.spec, itinerary, name: "Copilot traveller", agent: "Copilot" }),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.detail ?? "Trip Watch could not book this trip");
      setState("done");
      setMsg(`Watching as ${body.id}: ${body.items.length} bookings made through the TBO APIs.`);
    } catch (e) {
      setState("idle");
      setMsg((e as Error).message);
    }
  };
  return (
    <section aria-label="Trip Watch"><h3>After the booking</h3>
      <p>Trip Watch books this itinerary through the TBO APIs and keeps it alive until the traveller is home: airline
        retimes, hotels that fail to reconfirm, price drops while still free to cancel, and change requests.</p>
      <div className="actions">
        {state !== "done" && <button type="button" className="btn" disabled={state === "busy"} onClick={start}>
          {state === "busy" ? "Booking through the TBO APIs…" : "Hand over to Trip Watch"}</button>}
        {state === "done" && <Link className="btn" to="/watch">Open Trip Watch</Link>}
      </div>
      {msg && <p role="status" className="code note">{msg}</p>}
    </section>
  );
}

// ---- live trip -----------------------------------------------------------------------------------------------------

function osmLink(lat: number, lon: number) { return `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=16/${lat}/${lon}`; }

/** Today view: the next thing, a countdown, where it is, its booking reference and emergency numbers for that city. */
function TodayView({ booking }: { booking: Booking }) {
  const s = useWorkspace();
  const days = s.bundle?.dayplan.days ?? [];
  const [dayIdx, setDayIdx] = useState(0);
  const [minute, setMinute] = useState(8 * 60);
  if (!s.bundle || days.length === 0) return null;
  const day = days[Math.min(dayIdx, days.length - 1)];
  const nowIso = `${day.date}T${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}:00`;
  const fixed = day.blocks.filter((b) => ["flight", "transfer", "checkin", "checkout", "activity"].includes(b.kind));
  const next = fixed.find((b) => b.start >= nowIso) ?? null;
  const mins = next ? Math.round((Date.parse(next.start) - Date.parse(nowIso)) / 60_000) : 0;
  const item = next?.ref ? booking.items.find((i) => i.id === next.ref) : undefined;
  const city = next?.city ?? day.cities[day.cities.length - 1];
  const cityInfo = s.bundle.map.cities.find((c) => c.code === city);
  const pos = next?.pos ?? (cityInfo ? ([cityInfo.lat, cityInfo.lon] as [number, number]) : null);
  const emergency = s.bundle.bygo.countries.flatMap((c) => c.sections).filter((x) => x.key === "safety").flatMap((x) => x.items).find((i) => i.title === "Emergency numbers");
  return (
    <section className="today" aria-label="Today view">
      <h3>Today <span className="code">PRETEND IT IS…</span></h3>
      <div className="editor-grid">
        <label>Day<select value={dayIdx} onChange={(e) => setDayIdx(Number(e.target.value))}>{days.map((d, i) => <option key={d.date} value={i}>{d.title}</option>)}</select></label>
        <label>Time {clock(nowIso)}<input type="range" min={300} max={1380} step={15} value={minute} onChange={(e) => setMinute(Number(e.target.value))} /></label>
      </div>
      {next ? (
        <div className="today-next">
          <p className="code">NEXT · IN {mins >= 60 ? `${Math.floor(mins / 60)} H ${mins % 60} MIN` : `${mins} MIN`}</p>
          <p className="tl-title">{clock(next.start)} {next.title}</p>
          {next.detail && <p className="tl-detail">{next.detail}</p>}
          <p className="code">BOOKING {booking.id} · {item ? `${item.status.toUpperCase()}${item.voucher ? ` · REF ${item.voucher}` : ""}` : "NOT A BOOKED ITEM"}</p>
          {pos && <p><a href={osmLink(pos[0], pos[1])} target="_blank" rel="noreferrer noopener">Open on a map</a> <span className="code">(position is illustrative: the inventory is synthetic)</span></p>}
        </div>) : <p>Nothing else is scheduled today.</p>}
      {emergency && <p className="note-box"><b>Emergency:</b> {emergency.text} <SourceChip source={emergency.source} /></p>}
    </section>
  );
}

export function LiveTab() {
  const s = useWorkspace();
  const opt = selectedOption(s);
  const { booking, setBooking } = useBooking(opt?.bookingId ?? null);
  const [sim, setSim] = useState<SimOut | null>(null);
  if (!opt) return <Empty title="Open a trip to watch it live">Disruptions, alerts and repairs appear here.</Empty>;
  if (!booking) return <p className="plan-wait"><Spinner label="Opening the trip…" /></p>;
  return (
    <div className="live-tab">
      <header className="pane-head"><h2>Live trip</h2><span className="code">TRIP GUARDIAN · SIMULATED DISRUPTIONS</span></header>
      <TodayView booking={booking} />
      <DisruptionConsole booking={booking} names={s.names} onSim={setSim} />
      {sim?.alert && (
        <p role="status" className={`alert alert-${sim.alert.severity}`}>
          <span className="code">GUARD · {sim.alert.severity.toUpperCase()}</span> {sim.alert.reasons.join(" ")} Money at risk: {inr(sim.alert.money_at_risk)}. Departure in {sim.alert.days_to_departure} days.
        </p>)}
      {sim && <RepairDiff key={sim.proposal_id ?? "none"} sim={sim} booking={booking} names={s.names} onApplied={setBooking} />}
    </div>
  );
}
