import { forgetBooking, useSavedBookings } from "../../bookingStore";
import { dayMonth, inr } from "./Bits";
import { openSaved, useWorkspace } from "./useWorkspace";

const STATUS: Record<string, string> = { held: "Held", confirmed: "Booked", partial: "Partly booked", cancelled: "Cancelled", quoted: "Quote" };

/** Bookings held or made on this device. The planner starts fresh each visit; these are what carry over. */
export function SavedBookings({ heading = "Your bookings" }: { heading?: string }) {
  const saved = useSavedBookings();
  const s = useWorkspace();
  if (saved.length === 0) return null;
  return (
    <section className="saved-bookings" aria-label={heading}>
      <header className="pane-head"><h2>{heading}</h2><span className="code">Saved on this device · simulated</span></header>
      <ul>{saved.map((e) => {
        const itn = e.booking.itinerary;
        const cities = [...new Set((itn?.stays ?? []).map((x) => s.names[x.city] ?? x.city))].join(", ");
        const start = itn?.stays?.[0]?.check_in;
        return (
          <li key={e.id} className="saved-row">
            <span className="saved-main">
              <b>{cities || e.id}</b>
              <small className="code">{e.id}{start ? ` · from ${dayMonth(start)}` : ""} · {inr(e.booking.total)}</small>
            </span>
            <span className={`code badge saved-${e.booking.status}`}>{STATUS[e.booking.status] ?? e.booking.status}</span>
            <span className="saved-actions">
              <button type="button" className="btn" disabled={s.busy !== "idle" || !e.brief} onClick={() => void openSaved(e.id)}>Open</button>
              <button type="button" className="link code" onClick={() => {
                if (window.confirm(`Remove ${e.id} from this device? It is simulated, so nothing is cancelled.`)) forgetBooking(e.id);
              }}>Remove</button>
            </span>
          </li>);
      })}</ul>
    </section>
  );
}
