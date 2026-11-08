// Client for the Phase 7 endpoints. The browser only talks to the gateway (`/api/ws/*`).
import { ApiError, type Itinerary, type Option } from "../../api";
import type { Brief, Bundle, Chip, Comparison, DiverseOption, EditResult, Followup, TurnResult, WorkspacePlan } from "./types";

async function post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "offline", "The SUTRA gateway is not reachable. Start it with scripts\\demo.ps1.");
  }
  const text = await res.text();
  const data = text ? JSON.parse(text) : {};
  if (!res.ok) throw new ApiError(res.status, data.error ?? "error", data.detail ?? `Request failed (${res.status})`);
  return data as T;
}

export type TurnState = { brief: Brief | null; itinerary: Itinerary | null; options: Itinerary[]; today: string };
export type PlanEvent = { stage: string; message?: string; counts?: Record<string, number>; result?: WorkspacePlan };

export const ws = {
  turn: (message: string, state: TurnState) => post<TurnResult>("/api/ws/turn", { message, state }),
  workspace: (brief: Brief, itinerary: Itinerary, today: string, status: Record<string, string> = {}) =>
    post<Bundle>("/api/ws/workspace", { brief, itinerary, today, status }),
  edit: (brief: Brief, itinerary: Itinerary | null, today: string) => post<EditResult>("/api/ws/edit", { brief, itinerary, today }),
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
      throw new ApiError(0, "offline", "The SUTRA gateway is not reachable. Start it with scripts\\demo.ps1.");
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
