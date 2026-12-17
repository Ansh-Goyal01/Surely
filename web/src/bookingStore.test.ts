import { beforeAll, describe, expect, it } from "vitest";

import type { Booking } from "./api";

class MemoryStorage {
  data = new Map<string, string>();
  get length() { return this.data.size; }
  key(i: number) { return [...this.data.keys()][i] ?? null; }
  getItem(k: string) { return this.data.get(k) ?? null; }
  setItem(k: string, v: string) { this.data.set(k, String(v)); }
  removeItem(k: string) { this.data.delete(k); }
  clear() { this.data.clear(); }
}

const ls = new MemoryStorage();
let store: typeof import("./bookingStore");

const booking = (id: string, status: string, extra: Partial<Booking> = {}): Booking & { seal: string } => ({
  id, status, spec: {}, items: [], total: 100000, synthetic: true, seal: `seal-${id}-${status}`,
  itinerary: { id: "x", label: "cheapest", travellers: 2, flights: [], stays: [], transfers: [], activities: [], total_cost: 100000, utility: 0, free_cancellation_items: 0, proof: null },
  ...extra,
});

beforeAll(async () => {
  // what an earlier build left behind: the whole conversation, and flags under ids every server instance reused
  ls.setItem("surely.workspace.v1", JSON.stringify({ messages: [{ text: "old chat" }] }));
  ls.setItem("surely.paid.BK-0001", "1");
  ls.setItem("surely.hold.BK-0001", "2027-01-01T00:00:00Z");
  ls.setItem("surely.docs.v1", "{}");
  ls.setItem("surely.packed.v1", "[]");
  ls.setItem("unrelated", "kept");
  (globalThis as unknown as { localStorage: Storage }).localStorage = ls as unknown as Storage;
  store = await import("./bookingStore");
});

describe("bookings saved on this device", () => {
  it("drops the old saved conversation and the colliding per-booking flags", () => {
    expect(ls.getItem("surely.workspace.v1")).toBeNull();
    expect(ls.getItem("surely.paid.BK-0001")).toBeNull();
    expect(ls.getItem("surely.hold.BK-0001")).toBeNull();
    expect(ls.getItem("surely.docs.v1")).toBeNull();
    expect(ls.getItem("surely.packed.v1")).toBeNull();
    expect(ls.getItem("unrelated")).toBe("kept");
  });

  it("does not save a quote, but remembers its seal for this visit", () => {
    store.rememberQuote("BK-AAAA0001", "seal-q", { cities: ["ROM"] }, "cheapest");
    store.noteBooking(booking("BK-AAAA0001", "quoted"));
    expect(store.getSaved("BK-AAAA0001")).toBeNull();
    expect(store.sealOf("BK-AAAA0001")).toBe("seal-BK-AAAA0001-quoted");
  });

  it("saves a held booking with its brief, and keeps the latest copy and seal as it changes", () => {
    store.noteBooking(booking("BK-AAAA0001", "held", { held_at: "2027-05-20T10:00:00+00:00" }));
    const held = store.getSaved("BK-AAAA0001")!;
    expect(held.booking.status).toBe("held");
    expect(held.brief).toEqual({ cities: ["ROM"] });
    expect(held.label).toBe("cheapest");
    expect((held.booking as Booking & { seal?: string }).seal).toBeUndefined(); // the seal is kept once, beside it
    store.markPaid("BK-AAAA0001");
    store.noteBooking(booking("BK-AAAA0001", "confirmed"));
    const done = store.getSaved("BK-AAAA0001")!;
    expect(done.booking.status).toBe("confirmed");
    expect(done.seal).toBe("seal-BK-AAAA0001-confirmed");
    expect(done.paid).toBe(true);
    expect(JSON.parse(ls.getItem("surely.bookings.v2")!)["BK-AAAA0001"].booking.status).toBe("confirmed");
  });

  it("keeps each booking's own checklist and packing list, and forgets on request", () => {
    store.noteBooking(booking("BK-BBBB0002", "held"));
    store.setDocs("BK-BBBB0002", { visa: "Done" });
    store.setPacked("BK-BBBB0002", ["Adapter"]);
    expect(store.getSaved("BK-AAAA0001")!.docs).toBeUndefined();
    expect(store.getSaved("BK-BBBB0002")!.docs).toEqual({ visa: "Done" });
    expect(store.getSaved("BK-BBBB0002")!.packed).toEqual(["Adapter"]);
    store.forgetBooking("BK-BBBB0002");
    expect(store.getSaved("BK-BBBB0002")).toBeNull();
    expect(store.getSaved("BK-AAAA0001")).not.toBeNull();
  });
});
