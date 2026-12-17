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
const seals = new Map<string, string>(); // every booking seen this visit, saved or not
const context = new Map<string, { brief: unknown; label: string }>(); // what each quote was planned from

function sorted() { return Object.values(saved).sort((a, b) => b.updatedAt.localeCompare(a.updatedAt)); }
list = sorted();

function commit() {
  list = sorted();
  try { storage()?.setItem(KEY, JSON.stringify(saved)); } catch { /* storage full or blocked: kept for this visit only */ }
  listeners.forEach((l) => l());
}

// another tab booked or changed something: pick it up
if (typeof window !== "undefined") {
  window.addEventListener("storage", (e) => { if (e.key === KEY) { saved = load(); list = sorted(); listeners.forEach((l) => l()); } });
}

const now = () => new Date().toISOString();
const strip = (b: Booking): Booking => { const { seal: _s, ...rest } = b as Booking & { seal?: string }; return rest as Booking; };

/** Remember the seal of a booking this visit created (a quote), and what it was planned from. */
export function rememberQuote(id: string, seal: string | null | undefined, brief: unknown, label: string) {
  if (seal) seals.set(id, seal);
  context.set(id, { brief, label });
}

export function sealOf(id: string): string | null {
  return seals.get(id) ?? saved[id]?.seal ?? null;
}

/** Every booking the server returns passes through here: a held, booked or changed one is saved on this device. */
export function noteBooking(b: Booking | null | undefined): void {
  if (!b?.id) return;
  const seal = (b as Booking & { seal?: string }).seal ?? null;
  if (seal) seals.set(b.id, seal);
  const have = saved[b.id];
  if (!have && b.status === "quoted") return; // a quote is not a booking yet
  const ctx = context.get(b.id);
  saved = { ...saved, [b.id]: {
    ...(have ?? { id: b.id, savedAt: now(), brief: ctx?.brief ?? null, label: ctx?.label ?? b.itinerary?.label ?? "" }),
    booking: strip(b), seal: seal ?? have?.seal ?? null, updatedAt: now(),
  } };
  commit();
}

function patch(id: string, p: Partial<SavedBooking>) {
  if (!saved[id]) return;
  saved = { ...saved, [id]: { ...saved[id], ...p } };
  commit();
}

export const getSaved = (id: string | null | undefined): SavedBooking | null => (id ? saved[id] ?? null : null);
export const markPaid = (id: string) => patch(id, { paid: true });
export const setDocs = (id: string, docs: Record<string, string>) => patch(id, { docs });
export const setPacked = (id: string, packed: string[]) => patch(id, { packed });

/** Removes a booking from this device only (it is simulated; nothing is cancelled). */
export function forgetBooking(id: string) {
  if (!saved[id]) return;
  const { [id]: _gone, ...rest } = saved;
  saved = rest;
  commit();
}

export function useSavedBookings(): SavedBooking[] {
  return useSyncExternalStore((cb) => { listeners.add(cb); return () => listeners.delete(cb); }, () => list, () => list);
}

/** For tests: start over with an empty store. */
export function _resetForTests() { saved = {}; list = []; seals.clear(); context.clear(); }
