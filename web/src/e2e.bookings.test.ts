// End-to-end check of a fresh visit and saved bookings against live hosted servers, the way Vercel runs them: every
// request may land on a different instance with its own memory. Skipped unless SURELY_E2E_URLS lists the servers, e.g.
//   SURELY_E2E_URLS=http://127.0.0.1:8080,http://127.0.0.1:8081 SURELY_E2E_COLD=http://127.0.0.1:8082 npx vitest run e2e
// Each server must be a separate `uvicorn surely_hosted.app:app` process started with the same VERCEL_PROJECT_ID (or
// APPROVAL_SECRET). SURELY_E2E_COLD is one more server that has never seen the booking: the "next day" instance.
import { describe, expect, it, vi } from "vitest";

// vitest runs in node; the app tsconfig has no node types, so read the environment through globalThis
const env = (globalThis as unknown as { process?: { env: Record<string, string | undefined> } }).process?.env ?? {};
const URLS = (env.SURELY_E2E_URLS ?? "").split(",").filter(Boolean);
const COLD = env.SURELY_E2E_COLD ?? "";
const run = URLS.length > 1 && COLD ? describe : describe.skip;

class MemoryStorage {
  data = new Map<string, string>();
  get length() { return this.data.size; }
  key(i: number) { return [...this.data.keys()][i] ?? null; }
  getItem(k: string) { return this.data.get(k) ?? null; }
  setItem(k: string, v: string) { this.data.set(k, String(v)); }
  removeItem(k: string) { this.data.delete(k); }
  clear() { this.data.clear(); }
}

const realFetch = globalThis.fetch;
let bases = URLS;
let turn = 0;
const hits: string[] = [];
function useServers(list: string[]) { bases = list; }
globalThis.fetch = ((input: RequestInfo | URL, init?: RequestInit) => {
  const base = bases[turn++ % bases.length]; // round robin: consecutive requests never share an instance
  hits.push(`${base} ${init?.method ?? "GET"} ${String(input)}`);
  return realFetch(base + String(input), init);
}) as typeof fetch;

const ls = new MemoryStorage();
(globalThis as unknown as { localStorage: Storage }).localStorage = ls as unknown as Storage;
// what an earlier build left behind, which used to bring back the last conversation
ls.setItem("surely.workspace.v1", JSON.stringify({ messages: [{ id: "m1", role: "user", text: "an old request" }], selected: "cheapest" }));

async function openPlanner() {
  vi.resetModules(); // a new page load: module state is gone, localStorage is not
  const ws = await import("./app/workspace/useWorkspace");
  const store = await import("./bookingStore");
  const { api } = await import("./api");
  return { ws, store, api };
}

run("a fresh visit and saved bookings across server instances", () => {
  let bookingId = "";

  it("opens fresh, plans, holds, pays and books with every request on a different instance", async () => {
    const { ws, store, api } = await openPlanner();
    expect(ws.getState().messages).toEqual([]);
    expect(ws.getState().selected).toBeNull();
    expect(ls.getItem("surely.workspace.v1")).toBeNull();

    await ws.init();
    await ws.send("Paris and Rome, 6 nights, 2 adults, ₹3 lakh");
    const s = ws.getState();
    expect(s.error).toBeNull();
    expect(s.options.length).toBeGreaterThan(0);
    const opt = s.options[0];
    bookingId = opt.bookingId!;
    expect(bookingId).toMatch(/^BK-[0-9A-F]{8}$/);
    await ws.selectOption(opt.label);
    expect(ws.getState().bundle).not.toBeNull();

    const quote = await api.trip(bookingId);
    expect(quote.status).toBe("quoted");
    expect(store.getSaved(bookingId)).toBeNull(); // a quote is not saved

    const hold = await api.approve("hold_trip", bookingId);
    const held = await api.act(bookingId, "hold", hold.approval_token, `hold-${bookingId}`);
    expect(held.saga.status).toBe("completed");
    expect(held.booking.status).toBe("held");
    expect(held.booking.held_at).toBeTruthy();
    expect(store.getSaved(bookingId)?.booking.status).toBe("held");

    store.markPaid(bookingId);
    const book = await api.approve("book_trip", bookingId);
    const booked = await api.act(bookingId, "book", book.approval_token, `book-${bookingId}`);
    expect(booked.saga.status).toBe("completed");
    expect(booked.booking.status).toBe("confirmed");
    expect(booked.booking.items.every((i) => i.voucher?.startsWith("VCH-"))).toBe(true);

    const saved = JSON.parse(ls.getItem("surely.bookings.v2")!)[bookingId];
    expect(saved.booking.status).toBe("confirmed");
    expect(saved.paid).toBe(true);
    expect(saved.brief).toBeTruthy();

    // reload within the visit: the server copy is still right on either instance
    expect((await api.trip(bookingId)).status).toBe("confirmed");
    expect((await api.trip(bookingId)).status).toBe("confirmed");
    const used = new Set(hits.map((h) => h.split(" ")[0]));
    expect(used.size).toBe(URLS.length);
  }, 180_000);

  it("reopens fresh the next day on a server that never saw the booking, and the booking is all there", async () => {
    useServers([COLD]);
    const gone = await realFetch(`${COLD}/api/trips/${bookingId}`);
    expect(gone.status).toBe(404); // the cold instance has no memory of it: this is what used to lose bookings

    const { ws, store, api } = await openPlanner();
    expect(ws.getState().messages).toEqual([]);
    expect(ws.getState().options).toEqual([]);
    const entry = store.getSaved(bookingId)!;
    expect(entry.booking.status).toBe("confirmed");
    expect(entry.paid).toBe(true);

    await ws.init();
    await ws.openSaved(bookingId);
    const s = ws.getState();
    expect(s.selected).toBeTruthy();
    expect(s.tab).toBe("bookings");
    expect(s.bundle).not.toBeNull();
    expect(s.options[0].bookingId).toBe(bookingId);

    const b = await api.trip(bookingId);
    expect(b.status).toBe("confirmed");
    expect(b.id).toBe(bookingId);
    const ans = await api.ask(bookingId, "What is the total?");
    expect(ans.grounded).toBe(true);
  }, 180_000);

  it("repairs a disruption when the proposal and the apply land on different instances", async () => {
    useServers([COLD, ...URLS]);
    const { store, api } = await openPlanner();
    const b = store.getSaved(bookingId)!.booking;
    const stay = b.itinerary.stays[b.itinerary.stays.length - 1];
    const sim = await api.disrupt(bookingId, { kind: "city_closed", city: stay.city, start: stay.check_in, end: stay.check_out });
    const pid = sim.proposal_id;
    if (!pid) throw new Error(`no repair proposed: ${JSON.stringify(sim).slice(0, 300)}`);
    const tok = await api.approve("apply_repair", pid);
    const out = await api.applyRepair(pid, tok.approval_token, `repair-${pid}`, bookingId, sim.proposal_seal);
    expect(out.saga.status).toBe("completed");
    expect(store.getSaved(bookingId)!.booking.itinerary.stays.every((x) => x.city !== stay.city)).toBe(true);
  }, 180_000);
});
