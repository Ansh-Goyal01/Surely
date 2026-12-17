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
    expect(store.sealOf("BK-AAAA0001")).toBe("seal-q");
    store.noteBooking(booking("BK-AAAA0001", "quoted"));
    expect(store.getSaved("BK-AAAA0001")).toBeNull();
    expect(store.sealOf("BK-AAAA0001")).toBe("seal-BK-AAAA0001-quoted");
  });

  it("saves a held booking with its brief, and keeps the latest copy and seal as it changes", () => {
    store.noteBooking(booking("BK-AAAA0001", "held", { held_at: "2027-05-20T10:00:00+00:00", rev: 1 } as Partial<Booking>));
    const held = store.getSaved("BK-AAAA0001")!;
    expect(held.booking.status).toBe("held");
    expect(held.brief).toEqual({ cities: ["ROM"] });
    expect(held.label).toBe("cheapest");
    expect((held.booking as Booking & { seal?: string }).seal).toBeUndefined(); // the seal is kept once, beside it
    store.markPaid("BK-AAAA0001");
    store.noteBooking(booking("BK-AAAA0001", "confirmed", { rev: 2 } as Partial<Booking>)); // every change bumps the revision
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
    expect(store.getSaved("BK-AAAA0001")!.packed).toBeUndefined();
    store.forgetBooking("BK-BBBB0002");
    expect(store.getSaved("BK-BBBB0002")).toBeNull();
    expect(store.getSaved("BK-AAAA0001")).not.toBeNull();
  });

  it("keeps a booking another tab saved meanwhile, instead of writing over it", () => {
    const disk = JSON.parse(ls.getItem("surely.bookings.v2")!);
    const other = booking("BK-CCCC0003", "held");
    disk["BK-CCCC0003"] = { id: other.id, booking: other, seal: other.seal, brief: null, label: "", savedAt: "2027-05-20T00:00:00Z", updatedAt: "2027-05-20T00:00:00Z" };
    ls.setItem("surely.bookings.v2", JSON.stringify(disk)); // the other tab's write; this tab has not heard of it yet
    store.noteBooking(booking("BK-DDDD0004", "held"));
    const now = JSON.parse(ls.getItem("surely.bookings.v2")!);
    expect(Object.keys(now)).toEqual(expect.arrayContaining(["BK-AAAA0001", "BK-CCCC0003", "BK-DDDD0004"]));
  });

  it("reopens with the newest seal any tab saved, and never saves an older copy over a newer one", () => {
    store.noteBooking(booking("BK-EEEE0005", "held", { rev: 2 } as Partial<Booking>));
    const disk = JSON.parse(ls.getItem("surely.bookings.v2")!);
    const later = booking("BK-EEEE0005", "confirmed", { rev: 3 } as Partial<Booking>);
    disk["BK-EEEE0005"] = { ...disk["BK-EEEE0005"], booking: later, seal: later.seal };
    ls.setItem("surely.bookings.v2", JSON.stringify(disk)); // another tab booked it
    expect(store.sealOf("BK-EEEE0005")).toBe("seal-BK-EEEE0005-confirmed");
    store.noteBooking(booking("BK-EEEE0005", "held", { rev: 2 } as Partial<Booking>)); // a stale answer arriving late
    expect(store.getSaved("BK-EEEE0005")!.booking.status).toBe("confirmed");
  });

  it("forgets a booking another tab removed", () => {
    const disk = JSON.parse(ls.getItem("surely.bookings.v2")!);
    delete disk["BK-DDDD0004"];
    ls.setItem("surely.bookings.v2", JSON.stringify(disk));
    store.noteBooking(booking("BK-FFFF0006", "held"));
    expect(store.getSaved("BK-DDDD0004")).toBeNull();
  });
  it("keeps packing and checklist ticks made while it was a quote, once it is held", () => {
    store.rememberQuote("BK-GGGG0007", "seal-g", null, "cheapest");
    store.setPacked("BK-GGGG0007", ["Passport"]);
    store.setDocs("BK-GGGG0007", { visa: "In progress" });
    expect(store.getSaved("BK-GGGG0007")).toBeNull(); // still not saved as a booking
    expect(store.progressOf("BK-GGGG0007").packed).toEqual(["Passport"]); // but the ticks are not lost
    store.noteBooking(booking("BK-GGGG0007", "held"));
    const held = store.getSaved("BK-GGGG0007")!;
    expect(held.packed).toEqual(["Passport"]);
    expect(held.docs).toEqual({ visa: "In progress" });
    expect(JSON.parse(ls.getItem("surely.bookings.v2")!)["BK-GGGG0007"].packed).toEqual(["Passport"]);
  });
  it("merges ticks made on a quote into the copy another tab held meanwhile", () => {
    store.rememberQuote("BK-HHHH0008", "seal-h", null, "cheapest");
    store.setPacked("BK-HHHH0008", ["Adapter"]);
    store.setDocs("BK-HHHH0008", { visa: "In progress" });
    const disk = JSON.parse(ls.getItem("surely.bookings.v2")!);
    const theirs = booking("BK-HHHH0008", "held", { rev: 1 } as Partial<Booking>);
    disk["BK-HHHH0008"] = { id: theirs.id, booking: theirs, seal: theirs.seal, brief: null, label: "", savedAt: "2027-05-20T00:00:00Z",
      updatedAt: "2027-05-20T00:00:00Z", packed: ["Shoes"], docs: { passport: "Done" } };
    ls.setItem("surely.bookings.v2", JSON.stringify(disk)); // the other tab held it first
    store.noteBooking(booking("BK-HHHH0008", "held", { rev: 1 } as Partial<Booking>)); // this tab's own answer
    const kept = store.getSaved("BK-HHHH0008")!;
    expect(kept.packed).toEqual(expect.arrayContaining(["Shoes", "Adapter"]));
    expect(kept.docs).toEqual({ passport: "Done", visa: "In progress" });
    expect(JSON.parse(ls.getItem("surely.bookings.v2")!)["BK-HHHH0008"].packed).toEqual(expect.arrayContaining(["Adapter"]));
  });

  it("settles two copies at the same revision the way the server does", () => {
    const at = (t: string, status: string) => booking("BK-IIII0009", status, { rev: 3, updated_at: t } as Partial<Booking>);
    store.noteBooking(at("2027-05-20T10:00:05+00:00", "confirmed"));
    store.noteBooking(at("2027-05-20T10:00:00+00:00", "held")); // same revision, earlier change: not newer
    expect(store.getSaved("BK-IIII0009")!.booking.status).toBe("confirmed");
    store.noteBooking(at("2027-05-20T10:00:09+00:00", "cancelled")); // same revision, later change: newer
    expect(store.getSaved("BK-IIII0009")!.booking.status).toBe("cancelled");
  });
  it("keeps a booking forgotten for this visit even when storage refuses the write", () => {
    store.noteBooking(booking("BK-JJJJ0010", "held"));
    const real = ls.setItem.bind(ls);
    ls.setItem = () => { throw new Error("quota"); };
    try { store.forgetBooking("BK-JJJJ0010"); } finally { ls.setItem = real; }
    store.noteBooking(booking("BK-KKKK0011", "held")); // the next change re-reads the disk, which still has it
    expect(store.getSaved("BK-JJJJ0010")).toBeNull();
    expect(JSON.parse(ls.getItem("surely.bookings.v2")!)["BK-JJJJ0010"]).toBeUndefined();
  });
  it("keeps quote ticks for this visit if saving their merge into another tab's copy fails", () => {
    store.rememberQuote("BK-LLLL0012", "seal-l", null, "cheapest");
    store.setPacked("BK-LLLL0012", ["Charger"]);
    const disk = JSON.parse(ls.getItem("surely.bookings.v2")!);
    const theirs = booking("BK-LLLL0012", "held", { rev: 1 } as Partial<Booking>);
    disk["BK-LLLL0012"] = { id: theirs.id, booking: theirs, seal: theirs.seal, brief: null, label: "", savedAt: "2027-05-20T00:00:00Z", updatedAt: "2027-05-20T00:00:00Z" };
    ls.setItem("surely.bookings.v2", JSON.stringify(disk)); // another tab held it
    const real = ls.setItem.bind(ls);
    ls.setItem = () => { throw new Error("quota"); };
    try { store.sealOf("BK-LLLL0012"); } finally { ls.setItem = real; } // the merge is not written
    store.sealOf("BK-LLLL0012"); // the next re-read starts from the disk copy again
    expect(store.getSaved("BK-LLLL0012")!.packed).toEqual(["Charger"]);
    expect(JSON.parse(ls.getItem("surely.bookings.v2")!)["BK-LLLL0012"].packed).toEqual(["Charger"]);
  });
  it("keeps quote ticks if this tab's own save of the held copy fails too", () => {
    store.rememberQuote("BK-MMMM0013", "seal-m", null, "cheapest");
    store.setDocs("BK-MMMM0013", { visa: "Done" });
    const disk = JSON.parse(ls.getItem("surely.bookings.v2")!);
    const theirs = booking("BK-MMMM0013", "held", { rev: 1 } as Partial<Booking>);
    disk["BK-MMMM0013"] = { id: theirs.id, booking: theirs, seal: theirs.seal, brief: null, label: "", savedAt: "2027-05-20T00:00:00Z", updatedAt: "2027-05-20T00:00:00Z" };
    ls.setItem("surely.bookings.v2", JSON.stringify(disk)); // another tab held it
    const real = ls.setItem.bind(ls);
    ls.setItem = () => { throw new Error("quota"); };
    try { store.noteBooking(booking("BK-MMMM0013", "held", { rev: 1 } as Partial<Booking>)); } finally { ls.setItem = real; }
    store.sealOf("BK-MMMM0013"); // storage works again: the next re-read starts from the disk copy
    expect(store.getSaved("BK-MMMM0013")!.docs).toEqual({ visa: "Done" });
    expect(JSON.parse(ls.getItem("surely.bookings.v2")!)["BK-MMMM0013"].docs).toEqual({ visa: "Done" });
  });
});
