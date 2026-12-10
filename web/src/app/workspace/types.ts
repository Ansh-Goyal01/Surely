// Types of the Phase 7 product API (`/api/ws/*`). They mirror the solver's pydantic models; money is integer INR and
// every figure is SIMULATED (synthetic inventory) except where a `source` says otherwise.
import type { Itinerary } from "../../api";

export type Source = { name: string; url: string; licence?: string; checked?: string };
export type Pace = "relaxed" | "moderate" | "packed";

export type BriefCity = { code: string; must: boolean };
export type MustDo = { tag: string | null; city: string | null; activity_id: string | null; label: string };
export type Brief = {
  adults: number; children: number; child_ages: number[]; origin: string; depart: string; flex_days: number; nights: number;
  cities: BriefCity[]; budget: number; budget_per_person: boolean; pace: Pace; min_stars: number;
  hotel_areas: Record<string, string>; interests: string[]; food: string[]; accessibility: string[]; must_do: MustDo[];
  light_days: string[]; rest_days: string[]; avoid_activities: string[]; pin_days: Record<string, string>; assumed: string[];
};
export type DayEditOp =
  | { op: "lock" | "unlock"; activity_id: string }
  | { op: "swap"; activity_id: string; to_activity_id: string }
  | { op: "move"; activity_id: string; to_date: string };
export type Alternative = {
  activity_id: string; name: string; tag: string; price: number; duration_min: number; same_kind: boolean;
  real_name: boolean; source: { name: string; url: string } | null;
};
export type ActivityOptions = { alternatives: Alternative[]; days: string[] };
export type Chip = { key: string; label: string; value: string; assumed: boolean };

export type DiverseOption = { itinerary: Itinerary; differs: string[] };
export type Reason = { text: string; basis: string };
export type OptionCard = {
  label: string; title: string; tagline: string; itinerary_id: string; total: number; per_person: number;
  route: { city: string; name: string; nights: number; stars: number }[]; hotel_tier: string; hotel_areas: string[];
  early_flights: number; travel_hours: number; walk_km_per_day: number; free_items: number; cancel_items: number;
  earliest_deadline: string | null; activities: number; interest_matches: number; checks_passed: number; checks_total: number;
  why: Reason[]; give_up: string; differs: string[];
};
export type CompareRow = { key: string; label: string; values: string[]; best: number | null };
export type Comparison = { cards: OptionCard[]; rows: CompareRow[]; note: string };
export type Relaxation = { label: string; feasible: boolean; min_cost: number | null; saving: number | null };
export type WorkspacePlan = {
  status: "ok" | "infeasible" | "unknown"; brief: Brief; spec: Record<string, unknown>; chips: Chip[]; options: DiverseOption[];
  comparison: Comparison | null; relaxations: Relaxation[]; invalid: number; seconds: number; counts: Record<string, number>;
  note: string; synthetic: boolean; reason?: string; fixes?: Fix[];
};

/** A one-tap change to the Trip Brief, offered when a request has no valid trip; it is re-solved and proved as usual. */
export type Fix = { label: string; patch: Partial<Brief> };
export type FollowupChip = { label: string; patch: Partial<Brief> | null };
export type Followup = { id: string; text: string; effect: string; chips: FollowupChip[] };

export type Block = {
  id: string; kind: "flight" | "layover" | "transfer" | "checkin" | "checkout" | "activity" | "meal" | "travel" | "free" | "rest";
  start: string; end: string; title: string; detail: string; city: string | null; amount: number | null; ref: string | null;
  badge: "booked" | "book_ahead" | "suggestion" | null; book_by: string | null; source: { name: string; url: string } | null;
  pos: [number, number] | null; walk_km: number | null;
};
export type Tip = { title: string; text: string; source: Source };
export type Weather = { high_c: number; low_c: number; rain_mm_per_day: number; rainy_days_pct: number; source: Source; kind: string };
export type Day = {
  day_no: number; date: string; title: string; cities: string[]; blocks: Block[]; weather: Weather | null;
  holidays: { date: string; name: string; regional: boolean; source: Source }[]; tips: Tip[]; cost: number; walk_km: number; activities: number;
};
export type DayPlan = { days: Day[]; assumptions: string[]; violations: string[] };

export type CostLine = {
  id: string; group: string; label: string; city: string | null; day: string | null; amount: number;
  kind: "exact" | "estimate" | "not_priced"; basis: string; source: Source | null;
};
export type CostBreakdown = {
  lines: CostLine[]; exact_total: number; estimate_total: number; likely_total: number; budget: number; headroom: number;
  per_person: number; by_group: Record<string, number>; by_city: Record<string, number>; by_day: Record<string, number>;
  fx: Record<string, number>; fx_date: string; notes: string[];
};
export type CalendarEvent = { date: string; kind: "free_cancel_deadline" | "committed" | "departure"; item_id: string; label: string; amount: number; penalty_after: number; text: string };
export type MoneyCalendar = { today: string; events: CalendarEvent[]; risk: { date: string; at_risk: number }[]; earliest_deadline: string | null; max_at_risk: number; summary: string };

export type FactItem = { title: string; text: string; source: Source; scope: string };
export type CountryPack = { code: string; name: string; covered: boolean; note: string; cities: string[]; sections: { key: string; title: string; items: FactItem[] }[] };
export type PackItem = { item: string; reason: string; source: Source | null };
export type BeforeYouGo = {
  passport_note: string; countries: CountryPack[]; weather_source: Source; packing: PackItem[];
  weather: { city: string; name: string; nights: string; high_c: number; low_c: number; rainy_days_pct: number; rain_mm_per_day: number }[];
  closures: { date: string; country: string; name: string; note: string; regional: boolean; source: Source }[];
  phrases: { country: string; language: string; phrases: { english: string; local: string }[]; source_name: string; source_url: string; licence: string }[];
  sources: Source[];
};
export type MapCity = { code: string; name: string; lat: number; lon: number; nights: number; first_day: number };
export type MapData = {
  cities: MapCity[]; home: MapCity; note: string;
  arcs: { flight_id: string; origin: string; dest: string; day: number; label: string }[];
  pins: { id: string; kind: "hotel" | "activity"; city: string; lat: number; lon: number; label: string; day: number | null; order: number | null; real?: boolean }[];
};
export type Bundle = {
  validated: boolean; spec: Record<string, unknown>; dayplan: DayPlan; costs: CostBreakdown; calendar: MoneyCalendar;
  bygo: BeforeYouGo; map: MapData; chips: Chip[];
};

export type FactCard = { title: string; text: string; source: Source | null };
export type Idea = {
  id: string; cities: string[]; names: string[]; nights: Record<string, number>; why: string[]; price_from: number;
  hours_in_air: number; weather: string | null; photos: string[];
};
export type DiffLine = { kind: "kept" | "changed" | "added" | "removed"; group: string; text: string; amount_delta: number };
export type EditResult = {
  status: "ok" | "infeasible" | "unknown"; brief: Brief; itinerary: Itinerary | null; lines: DiffLine[]; kept: number;
  changed: number; added: number; removed: number; cost_before: number; cost_after: number; delta: number;
  checks_passed: number; checks_total: number; seconds: number; note: string; relaxations: Relaxation[]; fixes?: Fix[];
};
export type AgentMeta = { source: "llm" | "rules"; provider?: string; model?: string; fallback?: string };
export type TurnResult = {
  reply: string; kind: string; source: string; actions: { type: string; [k: string]: unknown }[]; cards: FactCard[];
  chips: { label: string; send: string }[]; notes: string[]; edit: EditResult | null; ideas: Idea[] | null; brief: Brief | null;
  agent?: AgentMeta;
};

export type ChatMessage = {
  id: string; role: "user" | "surely"; text: string; cards?: FactCard[]; chips?: { label: string; send?: string; patch?: Partial<Brief> }[];
  ideas?: Idea[]; edit?: EditResult; followups?: Followup[]; progress?: string[]; agent?: AgentMeta; notes?: string[];
  kind?: "text" | "progress" | "ideas" | "diff" | "plan";
};
export type TabId = "overview" | "day" | "map" | "costs" | "go" | "bookings" | "live" | "share";
