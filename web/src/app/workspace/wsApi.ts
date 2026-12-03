// Client for the Phase 7 endpoints. The browser only talks to the gateway (`/api/ws/*`).
import { ApiError, type Itinerary, type Option } from "../../api";
import type { ActivityOptions, Brief, Bundle, Chip, Comparison, DayEditOp, DiverseOption, EditResult, Followup, TurnResult, WorkspacePlan } from "./types";

async function post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "offline", "The Surely gateway is not reachable. Start it with scripts\\demo.ps1.");
  }
  const text = await res.text();
  const data = text ? JSON.parse(text) : {};
  if (!res.ok) throw new ApiError(res.status, data.error ?? "error", data.detail ?? `Request failed (${res.status})`);
  return data as T;
}

export type TurnState = { brief: Brief | null; itinerary: Itinerary | null; options: Itinerary[]; today: string };
export type PlanEvent = { stage: string; message?: string; counts?: Record<string, number>; result?: WorkspacePlan };

/** Build a document on the server (PDF, calendar) and save it through the browser: nothing leaves this machine. */
export async function saveFile(path: string, body: unknown, filename: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new ApiError(0, "offline", "The Surely gateway is not reachable. Start it with scripts\\demo.ps1.");
  }
  if (!res.ok) {
    const text = await res.text();
    let detail = "Could not build the document.";
    try { detail = JSON.parse(text).detail ?? detail; } catch { /* not JSON */ }
    throw new ApiError(res.status, "document", String(detail));
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export type QuoteInput = { agency_name: string; agent_name: string; client_name: string; markup: { kind: "percent" | "fixed"; value: number }; service_fee: number; notes: string; valid_days: number };
export type QuoteResult = {
  agent_view: { net_cost: number; markup_amount: number; service_fee: number; commission: number; client_total: number; margin_pct: number };
  client_view: { quote_no: string; valid_until: string; agency_name: string; client_name: string; lines: { group: string; label: string; amount: number }[]; total: number; per_person: number; notes: string; approval_link: string };
};
export type Shared = { payload: Record<string, unknown>; approved: boolean; approved_at?: string };

export const ws = {
  whatsapp: (brief: Brief, itinerary: Itinerary, today: string) => post<{ text: string }>("/api/ws/share/whatsapp", { brief, itinerary, today }),
  quote: (brief: Brief, itinerary: Itinerary, today: string, quote: QuoteInput) => post<QuoteResult>("/api/ws/quote", { brief, itinerary, today, quote }),
  share: (payload: unknown, token?: string) => post<{ token: string }>("/api/ws/share", { payload, token }),
  shared: async (token: string): Promise<Shared> => {
    const res = await fetch(`/api/ws/shared/${encodeURIComponent(token)}`);
    const data = await res.json();
    if (!res.ok) throw new ApiError(res.status, data.error ?? "not_found", data.detail ?? "Link not found.");
    return data as Shared;
  },
  approve: (token: string) => post<Shared>(`/api/ws/shared/${encodeURIComponent(token)}/approve`, {}),
  turn: (message: string, state: TurnState) => post<TurnResult>("/api/ws/turn", { message, state }),
  workspace: (brief: Brief, itinerary: Itinerary, today: string, status: Record<string, string> = {}) =>
    post<Bundle>("/api/ws/workspace", { brief, itinerary, today, status }),
  edit: (brief: Brief, itinerary: Itinerary | null, today: string) => post<EditResult>("/api/ws/edit", { brief, itinerary, today }),
  dayEdit: (brief: Brief, itinerary: Itinerary, edit: DayEditOp, today: string) =>
    post<EditResult>("/api/ws/day-edit", { brief, itinerary, edit, today }),
  activityOptions: (brief: Brief, itinerary: Itinerary, activityId: string, today: string) =>
    post<ActivityOptions>("/api/ws/alternatives", { brief, itinerary, activity_id: activityId, today }),
  followups: (brief: Brief, cheapest_total: number) => post<Followup[]>("/api/ws/followups", { brief, cheapest_total }),
  compare: (brief: Brief, options: DiverseOption[], today: string) => post<Comparison>("/api/ws/compare", { brief, options, today }),
  chips: (brief: Brief) => post<Chip[]>("/api/ws/chips", brief),
  register: (spec: Record<string, unknown>, itineraries: Itinerary[]) => post<{ options: Option[] }>("/api/ws/register", { spec, itineraries }),
  sources: async () => (await fetch("/api/ws/facts/sources")).json() as Promise<{ count: number; countries: string[]; sources: { name: string; url: string; licence: string; checked: string; verification: string }[] }>,

  /** Plan with live progress: server-sent events carry real counts ("Checking 1,262 flights…"), then the result. */
  async planStream(brief: Brief, today: string, onEvent: (e: PlanEvent) => void, signal?: AbortSignal): Promise<WorkspacePlan> {
    let res: Response;
    try {
      res = await fetch("/api/ws/plan/stream", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ brief, today }), signal });
    } catch (e) {
      if ((e as Error).name === "AbortError") throw e;
      throw new ApiError(0, "offline", "The Surely gateway is not reachable. Start it with scripts\\demo.ps1.");
    }
    if (!res.ok || !res.body) throw new ApiError(res.status, "error", `Planning failed (${res.status})`);
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let result: WorkspacePlan | null = null;
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let cut: number;
      while ((cut = buffer.indexOf("\n\n")) >= 0) {
        const line = buffer.slice(0, cut).split("\n").find((l) => l.startsWith("data: "));
        buffer = buffer.slice(cut + 2);
        if (!line) continue;
        const event = JSON.parse(line.slice(6)) as PlanEvent;
        if (event.stage === "error") throw new ApiError(500, "plan_failed", event.message ?? "Planning failed.");
        if (event.stage === "result" && event.result) result = event.result;
        onEvent(event);
      }
    }
    if (!result) throw new ApiError(500, "plan_failed", "Planning ended without a result.");
    return result;
  },
};
