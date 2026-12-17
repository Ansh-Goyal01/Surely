// Bookings the traveller made, kept on this device so they outlast a reload, a closed tab and a cold server.
//
// The planner itself starts fresh on every visit (nothing about the conversation is saved). What is kept is each booking
// once it is held, booked or changed: the record as the server last returned it, the server's seal for it (a signed copy
// any server instance can restore, see hosted/surely_hosted/bookings.py), the brief it was planned from, and the
// traveller's own progress on it (simulated payment, document checklist, packing list).
import { useSyncExternalStore } from "react";

import type { Booking } from "./api";

export type SavedBooking = {
  id: string; booking: Booking; seal: string | null; brief: unknown; label: string; savedAt: string; updatedAt: string;
  paid?: boolean; docs?: Record<string, string>; packed?: string[];
};

const KEY = "surely.bookings.v2";
// earlier builds saved the whole workspace and per-booking flags under ids that every server instance reused
// (BK-0001 ...), so a new booking could inherit an old one's "paid" flag. They are dropped once, here.
const LEGACY = ["surely.workspace.v1", "surely.packed.v1", "surely.docs.v1"];
const LEGACY_PREFIXES = ["surely.paid.", "surely.hold."];

function storage(): Storage | null {
  try { return typeof localStorage === "undefined" ? null : localStorage; } catch { return null; }
}

function dropLegacy() {
  const ls = storage();
  if (!ls) return;
  try {
    LEGACY.forEach((k) => ls.removeItem(k));
    const old: string[] = [];
    for (let i = 0; i < ls.length; i++) { const k = ls.key(i); if (k && LEGACY_PREFIXES.some((p) => k.startsWith(p))) old.push(k); }
    old.forEach((k) => ls.removeItem(k));
  } catch { /* blocked storage: nothing to clean */ }
}

function load(): Record<string, SavedBooking> {
  try {
    const raw = storage()?.getItem(KEY);
    const out = raw ? JSON.parse(raw) : {};
    return out && typeof out === "object" ? out : {};
  } catch { return {}; }
}

dropLegacy();
let saved: Record<string, SavedBooking> = load();
let list: SavedBooking[] = [];
const listeners = new Set<() => void>();
const seals = new Map<string, { seal: string; rev: number }>(); // every booking seen this visit, saved or not
const context = new Map<string, { brief: unknown; label: string }>(); // what each quote was planned from
type Progress = Pick<SavedBooking, "paid" | "docs" | "packed">;
// ticks made on a quote (packing list, document checklist), kept for this visit and saved with it once it is held
const pending = new Map<string, Progress>();

function sorted() { return Object.values(saved).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt)); }
list = sorted();

const revOf = (b: Booking | undefined | null) => (b as (Booking & { rev?: number }) | undefined)?.rev ?? 0;

// Every change starts from what is on disk now, so a change made in another tab since this one loaded is kept, not
// written over: each change touches one booking, the rest are left as the other tab saved them.
function fresh() {
  if (!storage()) return;
  const disk = load();
  for (const [id, mine] of Object.entries(saved)) { // kept for this visit only if storage refused it
    if (!disk[id] && !hadOnDisk.has(id)) disk[id] = mine;
  }
  forgotten.forEach((id) => { delete disk[id]; }); // removed here, even if storage refused to write the removal
  saved = disk;
  const merged: string[] = [];
  for (const [id, p] of pending) { // ticks made here on a quote that another tab has since held: add them to its copy
    if (!saved[id]) continue;
    saved = { ...saved, [id]: withProgress(saved[id], p) };
    merged.push(id);
  }
  if (merged.length && commit()) merged.forEach((id) => pending.delete(id)); // kept to merge again if storage refused
}

function withProgress(have: SavedBooking, p: Progress): SavedBooking {
  const out = { ...have };
  if (p.paid) out.paid = true;
  if (p.docs) out.docs = { ...have.docs, ...p.docs };
  if (p.packed) out.packed = [...new Set([...(have.packed ?? []), ...p.packed])];
  return out;
}

/** The server's order for two copies of one booking (``_newer`` in hosted/surely_hosted/bookings.py): the later
    revision, then the later change, then a fixed order on the seal, so every tab settles on the same copy. */
function olderThan(a: Booking, aSeal: string | null, b: Booking, bSeal: string | null): boolean {
  if (revOf(a) !== revOf(b)) return revOf(a) < revOf(b);
  const ta = a.updated_at ?? "", tb = b.updated_at ?? "";
  if (ta !== tb) return ta < tb;
  return (aSeal ?? "") < (bSeal ?? "");
}
const hadOnDisk = new Set<string>(Object.keys(saved)); // ids this tab saw on disk; gone later means another tab forgot it
const forgotten = new Set<string>(); // ids removed in this tab

/** Writes the saved bookings; false when storage refused, so the change is kept for this visit only. */
function commit(): boolean {
  list = sorted();
  let wrote = false;
  try {
    const ls = storage();
    if (ls) { ls.setItem(KEY, JSON.stringify(saved)); Object.keys(saved).forEach((id) => hadOnDisk.add(id)); wrote = true; }
  } catch { /* storage full or blocked: kept for this visit only */ }
  listeners.forEach((l) => l());
  return wrote;
}

// another tab booked or changed something: pick it up
if (typeof window !== "undefined") {
  window.addEventListener("storage", (e) => { if (e.key === KEY) { fresh(); list = sorted(); listeners.forEach((l) => l()); } });
}

const now = () => new Date().toISOString();
const strip = (b: Booking): Booking => { const { seal: _s, ...rest } = b as Booking & { seal?: string }; return rest as Booking; };

/** Remember the seal of a booking this visit created (a quote), and what it was planned from. */
export function rememberQuote(id: string, seal: string | null | undefined, brief: unknown, label: string) {
  if (seal && !seals.has(id)) seals.set(id, { seal, rev: -1 }); // a quote's revision is unknown: any later copy wins
  context.set(id, { brief, label });
}

/** The newest seal for a booking: what this tab saw, or what any tab saved, whichever is the later revision. */
export function sealOf(id: string): string | null {
  fresh();
  const mine = seals.get(id);
  const kept = saved[id];
  if (kept?.seal && (!mine || revOf(kept.booking) >= mine.rev)) return kept.seal;
  return mine?.seal ?? null;
}

/** Every booking the server returns passes through here: a held, booked or changed one is saved on this device. */
export function noteBooking(b: Booking | null | undefined): void {
  if (!b?.id) return;
  const seal = (b as Booking & { seal?: string }).seal ?? null;
  const mine = seals.get(b.id);
  if (seal && (!mine || revOf(b) >= mine.rev)) seals.set(b.id, { seal, rev: revOf(b) });
  fresh();
  const have = saved[b.id];
  if (!have && b.status === "quoted") return; // a quote is not a booking yet
  if (have && olderThan(b, seal, have.booking, have.seal)) return; // another tab already saved a later copy: an older one never replaces it
  const ctx = context.get(b.id);
  const early = have ? {} : pending.get(b.id) ?? {};
  forgotten.delete(b.id);
  saved = { ...saved, [b.id]: {
    ...(have ?? { id: b.id, savedAt: now(), brief: ctx?.brief ?? null, label: ctx?.label ?? b.itinerary?.label ?? "", ...early }),
    booking: strip(b), seal: seal ?? have?.seal ?? null, updatedAt: now(),
  } };
  if (commit()) pending.delete(b.id); // quote ticks stay pending until a write that holds them succeeds
}

function patch(id: string, p: Progress) {
  fresh();
  if (!saved[id]) { pending.set(id, { ...pending.get(id), ...p }); return; } // still a quote: kept until it is held
  saved = { ...saved, [id]: { ...saved[id], ...p } };
  commit();
}

export const getSaved = (id: string | null | undefined): SavedBooking | null => (id ? saved[id] ?? null : null);
/** The traveller's own progress on a booking, saved or still a quote. */
export const progressOf = (id: string | null | undefined): Progress => (id ? saved[id] ?? pending.get(id) ?? {} : {});
export const markPaid = (id: string) => patch(id, { paid: true });
export const setDocs = (id: string, docs: Record<string, string>) => patch(id, { docs });
export const setPacked = (id: string, packed: string[]) => patch(id, { packed });

/** Removes a booking from this device only (it is simulated; nothing is cancelled). */
export function forgetBooking(id: string) {
  fresh();
  if (!saved[id]) return;
  const { [id]: _gone, ...rest } = saved;
  saved = rest;
  forgotten.add(id);
  commit();
}

export function useSavedBookings(): SavedBooking[] {
  return useSyncExternalStore((cb) => { listeners.add(cb); return () => listeners.delete(cb); }, () => list, () => list);
}

/** For tests: start over with an empty store. */
export function _resetForTests() { saved = {}; list = []; seals.clear(); context.clear(); pending.clear(); hadOnDisk.clear(); forgotten.clear(); }
