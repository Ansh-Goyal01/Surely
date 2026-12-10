// Client for Trip Watch (/api/ws/watch/*): the post-booking engine. Everything is SIMULATED:
// a mock TBO platform with synthetic inventory, illustrative prices and a simulated clock.

export type Money = {
  saving?: number; old?: number; new?: number; captured?: number;
  split?: { traveller: number; agent: number; platform: number };
  penalties?: number; delta?: number; cancel_refund_penalties?: number; penalties_actual?: number;
  extra_for_traveller?: number; at_risk?: number;
  extra?: number; markup?: number; traveller_pays?: number; published?: number; offered?: number; below_published?: number;
  stars_from?: number; stars_to?: number;
};
export type Change = { kind: string; before: string | null; after: string | null };
export type Proposal =
  | { type: "rebook_same"; booking_code: string; new_total: number }
  | { type: "upgrade"; hotel_id: string; booking_code: string; new_total: number; proof: { passed: boolean; checks: number; failed: string[] } }
  | { type: "itinerary"; changed: Change[]; kept: number; penalties_estimate: number; price_delta: number;
      proof: { passed: boolean; checks: number; failed: string[] } };
export type Issue = {
  id: string; trip_id: string; kind: string; severity: "info" | "action" | "urgent"; title: string; detail: string;
  item: string | null; money: Money; proposal: Proposal | null; detected_at: string; decided_at?: string;
  status: "open" | "approved" | "auto_applied" | "dismissed" | "superseded" | "expired" | "failed";
  options: string[]; needs: "agent" | "traveller"; decided_by?: string; days_to_departure: number;
};
export type TripItem = {
  key: string; kind: "flight" | "stay" | "activity"; ref: string; booking_id: number; pnr?: string; confirmation?: string;
  paid: number; status: "active" | "cancelled"; label: string; date: string; connection?: boolean;
  refundable?: boolean; lcd?: string | null; next_status?: string | null; next_price?: string | null;
  city?: string; dep?: string; planned_dep?: string;
};
export type Trip = {
  id: string; name: string; agent: string; status: string; booked_at: string; departure: string; return: string;
  items: TripItem[]; timeline: { at: string; kind: string; text: string }[];
  messages: { at: string; to: string; text: string }[];
  ledger: { at: string; kind: string; amount: number; note: string }[];
  spec: { cities: { code: string }[] }; issues: Issue[]; transfers_note?: string;
};
export type Risk = { score: number; level: "low" | "medium" | "high" | "done"; reasons: string[] };
export type TripBrief = {
  id: string; name: string; agent: string; status: string; departure: string; return: string; booked_at: string;
  route: string[]; travellers: number; items: number; value: number; saved: number; open: number; risk: Risk;
};
export type Rules = {
  auto_accept_safe_retimes: boolean; auto_rebook_price_drops: boolean; price_drop_min_inr: number; price_drop_min_pct: number;
  share_traveller: number; share_agent: number; share_platform: number; self_serve_change_max_inr: number; deadline_warning_days: number;
  upgrade_offers: boolean; auto_keep_at_deadline: boolean; upgrade_min_discount_pct: number; upgrade_max_extra_pct: number; agent_markup_pct: number;
};
export type Meter = {
  surely: { status_calls: number; search_calls: number; calls: number; cost_inr: number };
  check_daily: { status_calls: number; search_calls: number; calls: number; cost_inr: number };
  saved_pct: number; note: string;
};
export type State = {
  summary: { now: string; trips: number; active: number; open_issues: number; auto_handled: number; resolved: number;
             savings_captured: number; penalties_paid: number; penalties_avoided: number; upsell_value: number;
             agent_markup: number; booked_value: number; by_kind: Record<string, number> };
  rules: Rules; meter: Meter; story: { at: string; text: string }[]; trips: TripBrief[]; issues: Issue[]; simulated: true;
};
export type DayEvent = { at: string; kind: "flight" | "checkin" | "checkout" | "activity"; title: string; detail: string; changed?: boolean };
export type TravellerView = {
  id: string; name: string; agent: string; status: string; trip_status: string; now: string; route: string[];
  departure: string; return: string; travellers: number; next: DayEvent | null;
  days: { date: string; city: string | null; events: DayEvent[] }[];
  decisions: Issue[]; credits: number; messages: { at: string; to: string; text: string }[]; handled_for_you: number; cities: string[];
};
export type Suggestion = {
  activity_id: string; name: string; tag: string; city: string; day: string; start: string; end: string;
  price_per_pax: number; total: number; why: string;
};
export type Advance = { now: string; steps: { day: string; issues: string[] }[]; new_issues: Issue[] };

export type DemoInfo = { key: string; name: string; agent: string; agency: string; cities: string[]; route: string; nights: number; travellers: number; region: string };

export type Health = { watch: string; tbo: string; trips: number; tbo_clock?: string };
export type BreakResult = { kind: string; item: string; issues: Issue[]; seconds: number };

/** Every call has a time limit, so a stopped service shows an error instead of an endless wait. */
async function call<T>(method: string, path: string, body?: unknown, timeoutMs = 30_000): Promise<T> {
  const ctl = new AbortController();
  const timer = window.setTimeout(() => ctl.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(`/api/ws/watch${path}`, {
      method, headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body), signal: ctl.signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw new Error(`no answer from Trip Watch after ${Math.round(timeoutMs / 1000)} s`);
    throw new Error("the server is not reachable");
  } finally {
    window.clearTimeout(timer);
  }
  const text = await res.text();
  if (!res.ok) {
    let detail = text;
    try { detail = (JSON.parse(text) as { detail?: string }).detail ?? text; } catch { /* plain text */ }
    throw Object.assign(new Error(detail || `${res.status}`), { status: res.status });
  }
  return JSON.parse(text) as T;
}

export const watchApi = {
  state: () => call<State>("GET", "/state"),
  health: () => call<Health>("GET", "/health", undefined, 15_000),
  demo: (key = "mehra") => call<{ trip: Trip; demo: string }>("POST", "/demo", { key }, 120_000),
  demos: () => call<DemoInfo[]>("GET", "/demos", undefined, 15_000),
  reset: () => call<{ ok: boolean }>("POST", "/reset"),
  advance: (days: number, stopOnAction: boolean) => call<Advance>("POST", "/advance", { days, stop_on_action: stopOnAction }, 240_000),
  breakTrip: (tripId: string, kind: string) => call<BreakResult>("POST", `/trips/${tripId}/break`, { kind }, 60_000),
  trip: (id: string) => call<Trip>("GET", `/trips/${id}`),
  approve: (id: string, by: "agent" | "traveller" = "agent") => call<Issue>("POST", `/issues/${id}/approve`, { by }, 90_000),
  dismiss: (id: string) => call<Issue>("POST", `/issues/${id}/dismiss`),
  change: (tripId: string, kind: string, city?: string, days = 1) =>
    call<Issue>("POST", `/trips/${tripId}/change`, { kind, city, days }, 90_000),
  setRules: (rules: Rules) => call<Rules>("PUT", "/rules", rules),
  agency: (trips = 18) => call<{ booked: string[]; skipped: number }>("POST", "/agency", { trips }, 240_000),
  traveller: (id: string) => call<TravellerView>("GET", `/traveller/${id}`),
  suggestions: (id: string) => call<{ suggestions: Suggestion[] }>("GET", `/trips/${id}/suggestions`),
  addActivity: (id: string, s: Suggestion) =>
    call<TripItem>("POST", `/trips/${id}/activities`, { activity_id: s.activity_id, day: s.day, start: s.start, by: "traveller" }),
  ask: (id: string, question: string) => call<{ answer: string; source: string }>("POST", `/trips/${id}/ask`, { question }),
};

export async function fetchReport<T>(name: string): Promise<T | null> {
  const res = await fetch(`/api/reports/${name}`);
  return res.ok ? ((await res.json()) as T) : null;
}
