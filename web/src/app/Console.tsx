import { useRef, useState } from "react";

import { api, ApiError, inr, type Booking, type Disruption, type Item, type SimOut } from "../api";
import { Board, boardRows, statusLabel } from "./Board";
import { humanDate, humanLabel } from "./format";
import { ProofCardView, Stamp } from "./ProofCard";

const POLICY_NAMES: Record<string, string> = { cancel_refund: "Cancel and refund", naive_replan: "Re-plan from scratch", surely_repair: "Surely repair" };

const message = (e: unknown) => (e instanceof ApiError ? e.message : "Something went wrong. Try again.");

/** Idempotency keys are stable per action and resource, so a retry can never double-book. */
function useKeys() {
  const keys = useRef(new Map<string, string>());
  return (k: string) => {
    if (!keys.current.has(k)) keys.current.set(k, `${k}-${crypto.randomUUID()}`);
    return keys.current.get(k) as string;
  };
}

const STATUS_NEXT: Record<string, { kind: "hold" | "book"; action: string; label: string } | undefined> = {
  quoted: { kind: "hold", action: "hold_trip", label: "Approve and hold" },
  held: { kind: "book", action: "book_trip", label: "Approve and book" },
};

function ItemRow({ item, onCancel }: { item: Item; onCancel?: () => void }) {
  const p = item.policy;
  return (
    <li className={`item item-${item.status}`}>
      <span className="code item-kind">{item.kind.toUpperCase()}</span>
      <span className="item-label" title={item.label}>{humanLabel(item.label)}</span>
      <span className="item-amount">{inr(item.amount)}</span>
      <span className="code item-status">{item.status.toUpperCase()}</span>
      <span className="code item-policy">
        {p ? (p.non_refundable ? "Non-refundable" : p.free_until ? `FREE CANCEL TO ${humanDate(p.free_until).toUpperCase()}` : "No free cancel") : ""}
        {p && p.penalty_now > 0 ? ` · Penalty now ${inr(p.penalty_now)}` : ""}
      </span>
      {item.voucher && <span className="code item-voucher">VOUCHER {item.voucher}</span>}
      {onCancel && item.status === "confirmed" && (
        <button type="button" className="link code" onClick={onCancel}>Cancel item</button>
      )}
    </li>
  );
}

/** Booking view: items with policies and vouchers, human-approved hold/book/cancel, and grounded Q&A. */
export function BookingPanel({ booking, names, onChange, bookGate }: {
  booking: Booking; names: Record<string, string>; onChange: (b: Booking) => void;
  /** Optional: blocks the final "book" step until a (simulated) payment step is done. */
  bookGate?: { allowed: boolean; hint: string };
}) {
  const key = useKeys();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState<{ text: string; grounded: boolean } | null>(null);
  const next = STATUS_NEXT[booking.status];

  async function run(fn: () => Promise<{ saga: { status: string; error?: string }; booking: Booking }>) {
    setBusy(true);
    setError(null);
    try {
      const out = await fn();
      onChange(out.booking);
      if (out.saga.status !== "completed") setError(`The supplier step failed and was rolled back: ${out.saga.error ?? out.saga.status}`);
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  const advance = () => next && run(async () => {
    const { approval_token } = await api.approve(next.action, booking.id);
    return api.act(booking.id, next.kind, approval_token, key(`${next.kind}-${booking.id}`));
  });
  const cancel = (item: Item) => run(async () => {
    const { approval_token } = await api.approve("cancel_item", `${booking.id}:${item.id}`);
    return api.cancelItem(booking.id, item.id, approval_token, key(`cancel-${booking.id}-${item.id}`));
  });
  async function ask() {
    if (!question.trim()) return;
    try {
      setAnswer(await api.ask(booking.id, question));
    } catch (e) {
      setError(message(e));
    }
  }

  const vouchers = booking.items.filter((i) => i.voucher && i.status === "confirmed");
  return (
    <section className="panel" aria-label={`Booking ${booking.id}`}>
      <header className="panel-head">
        <h2>{booking.id}</h2>
        <span className="code">{booking.status.toUpperCase()} · {inr(booking.total)} · SIMULATED</span>
      </header>
      <Board rows={boardRows(booking.itinerary, names, new Set(), new Set(), statusLabel(booking.status))}
        caption={`Departure board for ${booking.id}`} />
      <ul className="items">
        {booking.items.map((i) => <ItemRow key={i.id} item={i} onCancel={() => cancel(i)} />)}
      </ul>
      {next && (
        <button type="button" className="btn" disabled={busy || (next.kind === "book" && bookGate?.allowed === false)} onClick={advance}>
          {busy ? "Working…" : next.label}
        </button>
      )}
      {next?.kind === "book" && bookGate?.allowed === false && <p className="code note">{bookGate.hint}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      {vouchers.length > 0 && (
        <p className="code note">{vouchers.length} voucher{vouchers.length > 1 ? "s" : ""} issued. Codes are shown beside each confirmed item.</p>
      )}
      <form className="ask" onSubmit={(e) => { e.preventDefault(); void ask(); }}>
        <label htmlFor="ask" className="code">Ask about this booking</label>
        <div className="ask-row">
          <input id="ask" value={question} onChange={(e) => setQuestion(e.target.value)}
            placeholder="What's my hotel's cancellation deadline in Rome?" />
          <button type="submit" className="btn btn-ghost">Ask</button>
        </div>
        {answer && <p className={`answer ${answer.grounded ? "" : "ungrounded"}`}>{answer.text}</p>}
      </form>
    </section>
  );
}

const kindLabel: Record<string, string> = { flight: "Flight", stay: "Hotel", activity: "Activity" };

/** The repair diff: Kept and Rerouted stamps, penalties, price delta, a three-policy comparison and a proof card. */
export function RepairDiff({ sim, booking, names, onApplied }: {
  sim: SimOut; booking: Booking; names: Record<string, string>; onApplied: (b: Booking) => void;
}) {
  const key = useKeys();
  const [state, setState] = useState<"idle" | "busy" | "applied" | "rejected">("idle");
  const [error, setError] = useState<string | null>(null);
  const p = sim.proposal;
  if (sim.status !== "ok" || !p || !sim.proposal_id) {
    return <p className="note" role="status">{sim.note || "This disruption does not need a repair, or none was found within the time limit."}</p>;
  }
  const pid = sim.proposal_id;
  const kept = new Set(p.kept);
  const rerouted = new Set(p.changed.filter((c) => c.kind === "stay" && c.after).map((c) => c.after as string));
  async function apply() {
    setState("busy");
    setError(null);
    try {
      const { approval_token } = await api.approve("apply_repair", pid);
      const out = await api.applyRepair(pid, approval_token, key(`repair-${pid}`), booking.id, sim.proposal_seal);
      if (out.saga.status !== "completed") throw new ApiError(500, "saga", `Rolled back: ${out.saga.error ?? out.saga.status}`);
      onApplied(out.booking);
      setState("applied");
    } catch (e) {
      setError(message(e));
      setState("idle");
    }
  }
  return (
    <section className="panel repair" aria-label="Repair proposal">
      <header className="panel-head">
        <h2>Repair proposal {pid}</h2>
        <span className="code">{p.change_count} CHANGES · PENALTIES {inr(p.penalties_paid)} · PRICE Δ {inr(p.price_delta)} · {sim.seconds}s</span>
      </header>
      <Board rows={boardRows(p.itinerary, names, kept, rerouted)} caption="Repaired itinerary" />
      <div className="diff">
        <div><h3>Kept <Stamp>KEPT ✓</Stamp></h3><ul className="code">{p.kept.map((k) => <li key={k}>{k}</li>)}</ul></div>
        <div><h3>Rerouted <Stamp tone="rose">REROUTED</Stamp></h3><ul className="code">
          {p.changed.map((c) => <li key={`${c.before}-${c.after}`}>{kindLabel[c.kind] ?? c.kind}: {c.before ?? "—"} → {c.after ?? "—"}</li>)}
          {p.cancelled.map((c) => <li key={c}>Cancelled: {c}</li>)}
        </ul></div>
      </div>
      {sim.comparison && (
        <table className="compare code">
          <thead><tr><th>What happens</th><th>Trip kept</th><th>Penalties</th><th>Extra cost</th><th>Items changed</th></tr></thead>
          <tbody>{sim.comparison.map((c) => (
            <tr key={c.name}><td>{POLICY_NAMES[c.name] ?? c.name.replace(/_/g, " ")}</td><td>{c.trip_retained ? "Yes" : "No"}</td>
              <td>{inr(c.penalties)}</td><td>{inr(c.extra_cost)}</td><td>{c.changed_items}</td></tr>))}</tbody>
        </table>
      )}
      <p className="code note">A repair may cost up to 20% more than the original budget, so the budget rule (H5) checks against that limit.</p>
      <ProofCardView proof={p.proof} title="Repair proof" />
      {state === "applied" ? <p role="status" className="ok">Repair applied. New vouchers are on the booking.</p>
        : state === "rejected" ? <p role="status" className="note">Repair rejected. The booking is unchanged.</p> : (
          <div className="actions">
            <button type="button" className="btn" disabled={state === "busy"} onClick={apply}>{state === "busy" ? "Applying…" : "Approve repair"}</button>
            <button type="button" className="btn btn-ghost" onClick={() => setState("rejected")}>Reject</button>
          </div>)}
      {error && <p role="alert" className="error">{error}</p>}
      <p className="code note">Booking {booking.id}. Nothing changes until you approve.</p>
    </section>
  );
}

/** Inject a live disruption into the open booking and see the guard's alert and the proposed repair. */
export function DisruptionConsole({ booking, names, onSim }: {
  booking: Booking; names: Record<string, string>; onSim: (s: SimOut) => void;
}) {
  const stays = [...booking.itinerary.stays].sort((a, b) => a.check_in.localeCompare(b.check_in));
  const [kind, setKind] = useState<Disruption["kind"]>("city_closed");
  const [city, setCity] = useState(stays.find((s) => s.city === "PAR")?.city ?? stays[0]?.city ?? "");
  const stay = stays.find((s) => s.city === city);
  const [start, setStart] = useState(stay?.check_in ?? "");
  const [end, setEnd] = useState(stay ? new Date(Date.parse(stay.check_out) - 86_400_000).toISOString().slice(0, 10) : "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function pick(code: string) {
    setCity(code);
    const s = stays.find((x) => x.city === code);
    if (s) {
      setStart(s.check_in);
      setEnd(new Date(Date.parse(s.check_out) - 86_400_000).toISOString().slice(0, 10));
    }
  }
  async function inject() {
    setBusy(true);
    setError(null);
    const d: Disruption = kind === "city_closed" ? { kind, city, start, end }
      : kind === "flight_cancelled" ? { kind, flight_ids: [booking.itinerary.flights[0]?.flight_id].filter(Boolean) }
        : kind === "hotel_overbooked" ? { kind, hotel_ids: [stays[0]?.hotel_id].filter(Boolean) }
          : { kind, flight_ids: [booking.itinerary.flights[0]?.flight_id].filter(Boolean), hotel_ids: [stays[0]?.hotel_id].filter(Boolean) };
    try {
      onSim(await api.disrupt(booking.id, d));
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="panel console" onSubmit={(e) => { e.preventDefault(); void inject(); }} aria-label="Disruption console">
      <header className="panel-head"><h2>Disruption console</h2><span className="code">Simulated event</span></header>
      <label className="code" htmlFor="dk">EVENT</label>
      <select id="dk" value={kind} onChange={(e) => setKind(e.target.value as Disruption["kind"])}>
        <option value="city_closed">City closed for a date range</option>
        <option value="flight_cancelled">First flight cancelled</option>
        <option value="hotel_overbooked">First hotel overbooked</option>
        <option value="supplier_failure">Supplier failure (first flight + hotel)</option>
      </select>
      {kind === "city_closed" && (
        <div className="grid3">
          <div><label className="code" htmlFor="dc">CITY</label>
            <select id="dc" value={city} onChange={(e) => pick(e.target.value)}>
              {stays.map((s) => <option key={s.hotel_id} value={s.city}>{names[s.city] ?? s.city}</option>)}</select></div>
          <div><label className="code" htmlFor="ds">FROM</label><input id="ds" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></div>
          <div><label className="code" htmlFor="de">TO</label><input id="de" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></div>
        </div>
      )}
      <button type="submit" className="btn" disabled={busy}>{busy ? "Guarding…" : "Inject and propose a repair"}</button>
      {error && <p role="alert" className="error">{error}</p>}
    </form>
  );
}
