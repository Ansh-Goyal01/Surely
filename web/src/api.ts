// Typed client for the gateway REST API (docs/API.md). The browser only ever talks to the gateway.
// Money is integer INR. Everything the gateway returns is SIMULATED (synthetic inventory).
import { noteBooking, sealOf } from "./bookingStore";

export type ProofCheck = { id: string; name: string; passed: boolean; detail: string; values: Record<string, unknown> };
export type ProofCard = { checks: ProofCheck[] };
export type FlightLeg = { flight_id: string; origin: string; dest: string; dep_local: string; arr_local: string; price_per_pax: number };
export type Stay = { hotel_id: string; city: string; check_in: string; check_out: string; rooms: number; total: number };
export type Activity = { activity_id: string; city: string; day: string; start_local: string; end_local: string; price_per_pax: number };
export type Transfer = { city: string; kind: "arrival" | "departure"; flight_id: string; duration_min: number; price: number };
export type Itinerary = {
  id: string; label: string; travellers: number; flights: FlightLeg[]; stays: Stay[]; transfers: Transfer[];
  activities: Activity[]; total_cost: number; utility: number; free_cancellation_items: number; proof: ProofCard | null;
};

export type Option = {
  booking_id: string; label: string; total_cost: number; utility: number; free_cancellation_items: number;
  checks_passed: number; checks_total: number; itinerary: Itinerary;
  /** The hosted server's signed copy of the quote (absent from the Go gateway). */
  seal?: string;
};
export type Relaxation = { label: string; feasible: boolean; min_cost: number | null; saving: number | null };
export type PlanOut = {
  status: "ok" | "infeasible" | "unknown"; options: Option[]; relaxations?: Relaxation[]; escalated: boolean;
  invalid: number; note?: string; synthetic: boolean; timings?: { total_s: number };
};

export type Draft = {
  fields: Record<string, unknown>; spec?: Record<string, unknown>; understood: string[]; assumptions: string[];
  missing?: string[]; errors?: string[]; ready: boolean; source: string;
};
export type Question = { id: string; text: string; relaxation?: string; saving?: number };

export type Policy = {
  item_id: string; kind: string; city?: string | null; label: string; amount: number; free_until: string | null;
  non_refundable: boolean; penalty_now: number; consumed?: boolean;
};
export type Item = {
  id: string; kind: "flight" | "stay" | "transfer" | "activity"; label: string; city?: string; amount: number;
  status: "quoted" | "held" | "confirmed" | "cancelled"; hold_ref?: string; voucher?: string; policy?: Policy;
};
export type Booking = {
  id: string; status: string; spec: Record<string, unknown>; itinerary: Itinerary; items: Item[]; total: number;
  synthetic: boolean; policies_as_of?: string;
  /** Hosted server only: a signed copy any instance can restore, and when it was held / booked. */
  seal?: string; held_at?: string; booked_at?: string; created_at?: string; updated_at?: string; rev?: number;
};
export type SagaResult = { status: string; error?: string; steps?: unknown[] };

export type Alert = { severity: "low" | "medium" | "high" | "critical"; affected_items: string[]; money_at_risk: number; days_to_departure: number; reasons: string[] };
export type ChangedItem = { kind: string; before: string | null; after: string | null };
export type RepairProposal = {
  kept: string[]; changed: ChangedItem[]; cancelled: string[]; penalties_paid: number; price_delta: number;
  change_count: number; itinerary: Itinerary; proof: ProofCard | null;
};
export type PolicyOutcome = { name: string; trip_retained: boolean; gtv_retained: number; penalties: number; extra_cost: number; changed_items: number };
export type SimOut = {
  proposal_id?: string; proposal_seal?: string; status: string; alert: Alert | null; proposal?: RepairProposal; comparison?: PolicyOutcome[];
  seconds: number; note?: string;
};
export type Disruption = { kind: "city_closed" | "flight_cancelled" | "hotel_overbooked" | "supplier_failure"; city?: string; start?: string; end?: string; flight_ids?: string[]; hotel_ids?: string[]; note?: string };
export type Answer = { text: string; grounded: boolean; sources?: string[] };
export type AuditEntry = { at: string; actor: string; action: string; resource: string; detail: string };
export type Meta = { today: string; llm: string; synthetic: boolean; note: string };

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, message: string) { super(message); }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) } });
  } catch {
    throw new ApiError(0, "offline", "The Surely gateway is not reachable. Start it with scripts\\dev.ps1.");
  }
  const text = await res.text();
  const body = text ? JSON.parse(text) : {};
  if (!res.ok) throw new ApiError(res.status, body.error ?? "error", body.detail ?? `Request failed (${res.status})`);
  return body as T;
}

const post = <T>(path: string, body: unknown) => call<T>(path, { method: "POST", body: JSON.stringify(body) });

// Every booking the server returns is noted, so the ones the traveller holds or books are saved on this device.
const kept = <T extends { booking: Booking }>(out: T): T => { noteBooking(out.booking); return out; };
const seal = (id: string) => sealOf(id) ?? undefined;

/** Opens a booking. With a saved seal it is restored first, so a server instance that never saw it (or holds an
    older copy) answers with the latest one; the Go gateway has no restore route, so it falls back to a plain read. */
async function openTrip(id: string): Promise<Booking> {
  const s = sealOf(id);
  if (s) {
    try {
      const b = await post<Booking>("/api/trips/restore", { seal: s });
      noteBooking(b);
      return b;
    } catch (e) {
      if (!(e instanceof ApiError) || (e.status !== 400 && e.status !== 404 && e.status !== 405)) throw e;
    }
  }
  const b = await call<Booking>(`/api/trips/${id}`);
  noteBooking(b);
  return b;
}

export const api = {
  meta: () => call<Meta>("/api/meta"),
  intake: (text: string) => post<Draft>("/api/intake", { text }),
  refine: (draft: Draft, text: string) => post<Draft>("/api/intake/refine", { draft, text }),
  questions: (draft: Draft) => post<{ questions: Question[] }>("/api/intake/questions", { draft }),
  plan: (spec: Record<string, unknown>) => post<PlanOut>("/api/plan", { spec }),
  trip: openTrip,
  approve: (action: string, resource: string) =>
    post<{ approval_token: string; expires_at: string }>("/api/approvals", { action, resource, approver: "advisor" }),
  act: (id: string, kind: "hold" | "book", token: string, key: string) =>
    post<{ saga: SagaResult; booking: Booking }>(`/api/trips/${id}/${kind}`, { approval_token: token, idempotency_key: key, seal: seal(id) }).then(kept),
  cancelItem: (id: string, itemId: string, token: string, key: string) =>
    post<{ saga: SagaResult; booking: Booking }>(`/api/trips/${id}/cancel`, { approval_token: token, idempotency_key: key, item_id: itemId, seal: seal(id) }).then(kept),
  ask: (id: string, question: string) => post<Answer>(`/api/trips/${id}/ask`, { question, seal: seal(id) }),
  explain: (ids: string[]) => post<{ text: string }>("/api/trips/x/explain", { booking_ids: ids }),
  disrupt: (tripId: string, disruption: Disruption) => post<SimOut>("/api/disruptions", { trip_id: tripId, disruption, seal: seal(tripId) }),
  applyRepair: (proposalId: string, token: string, key: string, tripId?: string, proposalSeal?: string) =>
    post<{ saga: SagaResult; booking: Booking }>(`/api/repairs/${proposalId}/apply`, {
      approval_token: token, idempotency_key: key, seal: tripId ? seal(tripId) : undefined, proposal_seal: proposalSeal }).then(kept),
  recommend: (body: Record<string, unknown>) => post<{ city: string; score: number; reasons: string[] }[]>("/api/recommend", body),
  cities: () => call<{ code: string; name: string; country: string }[]>("/api/cities"),
  report: <T>(name: string) => call<T>(`/api/reports/${name}`),
  reset: () => post<{ status: string }>("/api/demo/reset", {}),
};

export const inr = (n: number) => (n < 0 ? "−" : "") + "₹" + Math.abs(Math.round(n)).toLocaleString("en-IN");
