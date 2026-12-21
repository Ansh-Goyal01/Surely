/** Totals that have already counted up on screen. A card that re-mounts (for example when it is opened and
 * gains its highlight border) shows the exact total at once instead of counting up again from a lower number. */
const counted = new Set<number>();

/** Where a price starts: below the total the first time it appears with motion on, at the total otherwise. */
export function priceStart(value: number, motion: boolean): number {
  return motion && !counted.has(value) ? Math.round(value * 0.86) : value;
}

/** Record that a total has finished counting up, so it is never animated again. */
export function markCounted(value: number): void {
  counted.add(value);
}

/** For tests only. */
export function resetCounted(): void {
  counted.clear();
}

/** "ROM closed 14 Jun-16 Jun breaks 6 booked item(s)" read as "Rome closed 14 Jun to 16 Jun · 6 booked items affected". */
export function guardHeadline(reason: string, names: Record<string, string>): string {
  let r = reason.replace(/^([A-Z]{3}) closed (\d{2} \w{3})-(\d{2} \w{3})/, (_m, c: string, a: string, b: string) =>
    `${names[c] ?? c} closed ${a} to ${b}`);
  r = r.replace(/ breaks (\d+) booked item\(s\)/, (_m, n: string) => ` · ${n} booked ${n === "1" ? "item" : "items"} affected`);
  return r.charAt(0).toUpperCase() + r.slice(1);
}
