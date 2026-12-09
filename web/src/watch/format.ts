// Formatting for Trip Watch. Indian digit grouping for rupees; simulated dates shown as 15 DEC 2026.

export function inr(n: number | undefined | null): string {
  if (n === undefined || n === null || Number.isNaN(n)) return "—";
  const neg = n < 0;
  const s = String(Math.round(Math.abs(n)));
  let head = s.slice(0, -3);
  let tail = s.slice(-3);
  while (head.length > 2) {
    tail = `${head.slice(-2)},${tail}`;
    head = head.slice(0, -2);
  }
  return `${neg ? "−" : ""}₹${head ? `${head},${tail}` : tail}`;
}

const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];

export function boardDate(iso: string): string {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d} ${MONTHS[Number(m) - 1]} ${y}`;
}

export function shortDate(iso: string): string {
  const [, m, d] = iso.slice(0, 10).split("-");
  return `${Number(d)} ${MONTHS[Number(m) - 1].charAt(0)}${MONTHS[Number(m) - 1].slice(1).toLowerCase()}`;
}

export function daysBetween(a: string, b: string): number {
  return Math.round((Date.parse(b.slice(0, 10)) - Date.parse(a.slice(0, 10))) / 86_400_000);
}

/** Position of a date on the booking → return line, 0..1. */
export function along(start: string, end: string, at: string): number {
  const span = daysBetween(start, end);
  if (span <= 0) return 0;
  return Math.min(1, Math.max(0, daysBetween(start, at) / span));
}

export const KIND_LABEL: Record<string, string> = {
  price_drop: "Price drop", schedule_change: "Retime", connection_broken: "Connection broken",
  flight_cancelled: "Flight cancelled", supplier_cancelled: "Hotel cancelled", reconfirmation_failed: "Not reconfirmed",
  deadline: "Deadline", change_request: "Change request", upgrade_offer: "Upgrade on offer",
};

/** "₹38.0L", "₹2.9Cr", "₹45,200": compact rupees for KPI tiles. */
export function inrCompact(n: number): string {
  const a = Math.abs(n);
  if (a >= 1e7) return `${n < 0 ? "−" : ""}₹${(a / 1e7).toFixed(2)}Cr`;
  if (a >= 1e5) return `${n < 0 ? "−" : ""}₹${(a / 1e5).toFixed(1)}L`;
  return inr(n);
}
