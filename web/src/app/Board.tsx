import { useEffect, useRef, useState } from "react";

import type { Itinerary } from "../api";
import { prefersReducedMotion } from "../motion/gsap";

const FLIP_MS = 70; // one flip, per the addendum
const MAX_STEPS = 6; // a change flips through at most 6 intermediate characters
const CHARSET = " ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-:✓";

export type BoardRow = { key: string; date: string; city: string; nights: string; status: string };

/** One split-flap cell: a change flips through up to MAX_STEPS intermediate characters. */
function FlapChar({ value }: { value: string }) {
  const [shown, setShown] = useState(value);
  const [flips, setFlips] = useState(0);
  const current = useRef(value);

  useEffect(() => {
    if (value === current.current) return;
    if (prefersReducedMotion()) {
      current.current = value;
      setShown(value);
      return;
    }
    const from = Math.max(0, CHARSET.indexOf(current.current));
    const to = Math.max(0, CHARSET.indexOf(value));
    const span = (to - from + CHARSET.length) % CHARSET.length;
    const steps = Math.min(MAX_STEPS, Math.max(1, span));
    const path = Array.from({ length: steps }, (_, i) =>
      i === steps - 1 ? value : CHARSET[(from + Math.ceil(((i + 1) * span) / steps)) % CHARSET.length]);
    let i = 0;
    const timer = window.setInterval(() => {
      setShown(path[i]);
      setFlips((n) => n + 1);
      current.current = path[i];
      i += 1;
      if (i >= path.length) window.clearInterval(timer);
    }, FLIP_MS);
    return () => window.clearInterval(timer);
  }, [value]);

  return (
    <span className="flap" aria-hidden="true">
      <span key={flips} className="flap-face">
        {shown === " " ? " " : shown}
      </span>
    </span>
  );
}

function FlapText({ text, width }: { text: string; width: number }) {
  const padded = text.toUpperCase().padEnd(width, " ").slice(0, width);
  return (
    <span className="flap-text">
      <span className="sr-only">{text}</span>
      {[...padded].map((ch, i) => (
        <FlapChar key={i} value={ch} />
      ))}
    </span>
  );
}

/** The departure board: date, city, nights, status. Statuses use a rose plate when REROUTED. */
export function Board({ rows, caption }: { rows: BoardRow[]; caption?: string }) {
  if (rows.length === 0) return <p className="code note">Nothing on the board yet: plan a trip first.</p>;
  return (
    <div className="board-wrap"><table className="board" aria-label={caption ?? "Itinerary departure board"}>
      <thead className="code">
        <tr>
          <th scope="col">DATE</th>
          <th scope="col">CITY</th>
          <th scope="col">NIGHTS</th>
          <th scope="col">STATUS</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.key}>
            <td><FlapText text={r.date} width={6} /></td>
            <td><FlapText text={r.city} width={10} /></td>
            <td><FlapText text={r.nights} width={2} /></td>
            <td className={r.status.startsWith("REROUTED") ? "plate" : undefined}><FlapText text={r.status} width={11} /></td>
          </tr>
        ))}
      </tbody>
    </table></div>
  );
}

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
const dayLabel = (iso: string) => `${iso.slice(8, 10)} ${MONTHS[Number(iso.slice(5, 7)) - 1]}`;
const nightsBetween = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);

/** The board's word for a booking status: a quote reads QUOTED, never BOOKED. */
export const statusLabel = (status: string): string => (status === "confirmed" ? "BOOKED" : status.toUpperCase());

/** Board rows for an itinerary. `kept` and `rerouted` hold hotel ids; other stays show `base` (the booking status). */
export function boardRows(itn: Itinerary, names: Record<string, string>, kept: Set<string> = new Set(),
                          rerouted: Set<string> = new Set(), base = "BOOKED"): BoardRow[] {
  return [...itn.stays]
    .sort((a, b) => a.check_in.localeCompare(b.check_in))
    .map((s) => ({
      key: s.hotel_id, date: dayLabel(s.check_in), city: names[s.city] ?? s.city,
      nights: String(nightsBetween(s.check_in, s.check_out)),
      status: rerouted.has(s.hotel_id) ? "REROUTED" : kept.has(s.hotel_id) ? "KEPT ✓" : base,
    }));
}
