// Display formatting for booking item labels. The gateway's labels stay machine-readable (ISO dates, IATA
// codes); only what the advisor reads is changed here.
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2027-06-03" -> "3 Jun". Anything that is not an ISO date is returned unchanged. */
export function humanDate(iso: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  return m ? `${Number(m[3])} ${MONTHS[Number(m[2]) - 1]}` : iso;
}

/** "DEL>ROM 2027-06-10T12:35:00" -> "DEL → ROM · 10 Jun, 12:35"; "H-PAR-3 2027-06-17 to 2027-06-19" -> "H-PAR-3 · 17 Jun → 19 Jun". */
export function humanLabel(label: string): string {
  return label
    .replace(/\b([A-Z]{3})>([A-Z]{3})\b/g, "$1 → $2")
    .replace(/ (\d{4}-\d{2}-\d{2})T(\d{2}:\d{2})(?::\d{2})?/g, (_, d: string, t: string) => ` · ${humanDate(d)}, ${t}`)
    .replace(/ (\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})/g, (_, a: string, b: string) => ` · ${humanDate(a)} → ${humanDate(b)}`);
}
