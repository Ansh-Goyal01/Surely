import { useEffect, useState } from "react";

import { api, ApiError, type Booking, type SimOut } from "../../api";
import { BookingPanel, DisruptionConsole, RepairDiff } from "../Console";
import { Empty, Spinner, inr } from "./Bits";
import { selectedOption, useWorkspace } from "./useWorkspace";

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

export function BookingsTab() {
  const s = useWorkspace();
  const opt = selectedOption(s);
  const { booking, setBooking, error } = useBooking(opt?.bookingId ?? null);
  if (!opt) return <Empty title="Open a trip to book it">Choose one of the options on the Overview tab.</Empty>;
  if (error) return <p role="alert" className="error">{error}</p>;
  if (!booking) return <p className="plan-wait"><Spinner label="Opening the booking…" /></p>;
  return (
    <div className="bookings-tab">
      <header className="pane-head"><h2>Bookings</h2><span className="code">SIMULATED · NOTHING REAL IS BOOKED OR CHARGED</span></header>
      <p className="note-box">Total {inr(booking.total)}. Holding and booking each need your one-time approval; a failure part-way rolls everything back.</p>
      <BookingPanel booking={booking} names={s.names} onChange={setBooking} />
    </div>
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
      <DisruptionConsole booking={booking} names={s.names} onSim={setSim} />
      {sim?.alert && (
        <p role="status" className={`alert alert-${sim.alert.severity}`}>
          <span className="code">GUARD · {sim.alert.severity.toUpperCase()}</span> {sim.alert.reasons.join(" ")} Money at risk: {inr(sim.alert.money_at_risk)}. Departure in {sim.alert.days_to_departure} days.
        </p>)}
      {sim && <RepairDiff key={sim.proposal_id ?? "none"} sim={sim} booking={booking} names={s.names} onApplied={setBooking} />}
    </div>
  );
}
