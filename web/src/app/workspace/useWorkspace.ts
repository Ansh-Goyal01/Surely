// The workspace store: one source of truth for the conversation and the trip. It lives for one visit only: every open
// or reload of the planner starts a fresh conversation. Bookings the traveller holds or makes are what outlast the visit;
// they are saved on this device by ../../bookingStore and can be reopened from "Your bookings". Actions are plain async functions over a module-level state, so a long planning call can never act
// on stale state. Everything the UI shows comes from server responses; nothing is computed here.
import { useSyncExternalStore } from "react";

import { api, ApiError, type Itinerary } from "../../api";
import { getSaved, rememberQuote } from "../../bookingStore";
import type { AgentMeta, Brief, Bundle, ChatMessage, DayEditOp, EditResult, Followup, Idea, TabId, TurnResult, WorkspacePlan } from "./types";
import { ws } from "./wsApi";

export type PlannedOption = { label: string; itinerary: Itinerary; differs: string[]; bookingId: string | null };
export type Busy = "idle" | "turn" | "plan" | "edit" | "workspace";
export type WsState = {
  today: string; names: Record<string, string>; messages: ChatMessage[]; brief: Brief | null; plan: WorkspacePlan | null;
  options: PlannedOption[]; selected: string | null; bundle: Bundle | null; followups: Followup[]; pendingEdit: EditResult | null;
  busy: Busy; error: string | null; tab: TabId; mode: "traveller" | "agent"; agent: { live: boolean; providers: { name: string; model: string; state: string; reason?: string }[] } | null;
  ready: boolean;
};

const initial: WsState = {
  today: "2027-05-20", names: {}, messages: [], brief: null, plan: null, options: [], selected: null, bundle: null, followups: [],
  pendingEdit: null, busy: "idle", error: null, tab: "overview", mode: "traveller", agent: null, ready: false,
};

let state: WsState = { ...initial };
const listeners = new Set<() => void>();

function set(patch: Partial<WsState> | ((s: WsState) => Partial<WsState>)) {
  state = { ...state, ...(typeof patch === "function" ? patch(state) : patch) };
  listeners.forEach((l) => l());
}

export function useWorkspace(): WsState {
  return useSyncExternalStore((cb) => { listeners.add(cb); return () => listeners.delete(cb); }, () => state, () => state);
}
export const getState = () => state;

let seq = 0;
const newId = () => `m${Date.now().toString(36)}${seq++}`;
const message = (m: Omit<ChatMessage, "id">): ChatMessage => ({ id: newId(), ...m });
const push = (m: ChatMessage) => set((s) => ({ messages: [...s.messages, m] }));
const patchMessage = (id: string, fn: (m: ChatMessage) => ChatMessage) =>
  set((s) => ({ messages: s.messages.map((m) => (m.id === id ? fn(m) : m)) }));
const say = (text: string, extra: Partial<ChatMessage> = {}) => push(message({ role: "surely", text, kind: "text", ...extra }));
const fail = (e: unknown) => {
  const text = e instanceof ApiError ? e.message : "Something went wrong. Please try again.";
  set({ error: text, busy: "idle" });
  say(text);
};

export const selectedOption = (s: WsState) => s.options.find((o) => o.label === s.selected) ?? null;

// ---- start-up -----------------------------------------------------------------------------------------------------
export async function init() {
  if (state.ready) return;
  set({ ready: true });
  try {
    const [meta, cities] = await Promise.all([api.meta(), api.cities()]);
    set({ today: meta.today, names: Object.fromEntries(cities.map((c) => [c.code, c.name])),
      agent: (meta as unknown as { agent?: WsState["agent"] }).agent ?? null });
  } catch (e) {
    fail(e);
    return;
  }
  const s = state;
  if (s.selected && s.brief && !s.bundle) void loadBundle();
}

// ---- conversation -----------------------------------------------------------------------------------------------------
export async function send(text: string) {
  const words = text.trim();
  if (!words || state.busy !== "idle") return;
  push(message({ role: "user", text: words }));
  set({ busy: "turn", error: null });
  try {
    const s = state;
    const r = await ws.turn(words, { brief: s.brief, itinerary: selectedOption(s)?.itinerary ?? null, options: s.options.map((o) => o.itinerary), today: s.today });
    push(message({ role: "surely", text: r.reply, cards: r.cards, chips: r.chips, ideas: r.ideas ?? undefined, notes: r.notes,
      edit: r.edit && r.edit.status === "ok" ? r.edit : undefined, agent: r.agent, kind: r.ideas ? "ideas" : r.edit?.status === "ok" ? "diff" : "text" }));
    set({ busy: "idle", ...(r.kind === "discover" && r.brief ? { brief: r.brief } : {}) }); // ideas are planned from this brief
    await runActions(r);
  } catch (e) {
    fail(e);
  }
}

async function runActions(r: TurnResult) {
  for (const a of r.actions) {
    if (a.type === "plan") await runPlan(a.brief as Brief);
    else if (a.type === "propose_edit" && r.edit?.status === "ok") set({ pendingEdit: r.edit });
    else if (a.type === "set_brief" && state.brief) { set({ brief: a.brief as Brief }); if (state.selected) await loadBundle(); }
    else if (a.type === "select") await selectOption(a.label as string);
    else if (a.type === "open_tab") { cancelOpen(); set({ tab: a.tab as TabId }); }
  }
}

// ---- planning -------------------------------------------------------------------------------------------------------------
export async function runPlan(brief: Brief) {
  ++loadSeq; // a plan load for the old trips must not land on the new ones
  set({ busy: "plan", brief, error: null, plan: null, options: [], selected: null, bundle: null, followups: [], pendingEdit: null, tab: "overview" });
  const pid = newId();
  push({ id: pid, role: "surely", kind: "progress", text: "Planning your trip", progress: [] });
  try {
    const plan = await ws.planStream(brief, state.today, (e) => {
      if (e.message) patchMessage(pid, (m) => ({ ...m, progress: [...(m.progress ?? []), e.message!] }));
    });
    if (plan.status !== "ok") {
      set({ plan, busy: "idle" });
      patchMessage(pid, (m) => ({ ...m, text: "No valid trip fits those rules" }));
      if (plan.reason) {
        say(`No valid trip: ${plan.reason}${plan.fixes?.length ? " Tap a fix to try it:" : ""}`, { chips: plan.fixes ?? [] });
        return;
      }
      const fixes = plan.relaxations.filter((r) => r.feasible && r.min_cost).slice(0, 3)
        .map((r) => `${r.label.replace(/^accept /, "accept ").replace("budget +10%", "a 10% higher budget").replace("budget +25%", "a 25% higher budget")}: the cheapest trip would then cost ₹${(r.min_cost ?? 0).toLocaleString("en-IN")}`);
      say(`I can prove there is no valid trip with those exact rules (${plan.note || "every hard rule must hold"}).` + (fixes.length ? ` The nearest changes that work: ${fixes.join("; ")}.` : " Try changing the dates, budget or hotel rating."),
        { chips: plan.fixes ?? [] });
      return;
    }
    const reg = await ws.register(plan.spec, plan.options.map((o) => o.itinerary));
    reg.options.forEach((r) => rememberQuote(r.booking_id, r.seal, plan.brief, r.label));
    const options: PlannedOption[] = plan.options.map((o, i) => ({ label: o.itinerary.label, itinerary: o.itinerary, differs: o.differs, bookingId: reg.options[i]?.booking_id ?? null }));
    set({ plan, options, brief: plan.brief, busy: "idle" });
    patchMessage(pid, (m) => ({ ...m, text: `${options.length} valid trip${options.length === 1 ? "" : "s"} found in ${plan.seconds.toFixed(1)} s` }));
    say(`Here ${options.length === 1 ? "is" : "are"} ${options.length} genuinely different trip${options.length === 1 ? "" : "s"}, each proved against all 12 rules. Open one to see it day by day.`, {
      chips: options.map((o) => ({ label: `Open ${titleOf(o.label)}`, send: `Show me the ${o.label === "cheapest" ? "cheapest" : o.label === "most_flexible" ? "most flexible" : "best experience"} option` })) });
    const cheapest = options.reduce((a, b) => (a.itinerary.total_cost <= b.itinerary.total_cost ? a : b));
    ws.followups(plan.brief, cheapest.itinerary.total_cost).then((followups) => {
      set({ followups });
      if (followups.length) say("Two quick questions that could change the price:", { chips: [] });
    }).catch(() => undefined);
  } catch (e) {
    patchMessage(pid, (m) => ({ ...m, text: "Planning did not finish" }));
    fail(e);
  }
}

export const titleOf = (label: string) => (label === "cheapest" ? "Smart saver" : label === "best_experience" ? "Best experience" : label === "most_flexible" ? "Most flexible" : label);

export async function selectOption(label: string) {
  const opt = state.options.find((o) => o.label === label);
  if (!opt) return;
  set({ selected: label, bundle: null, tab: state.tab === "overview" ? "overview" : state.tab });
  await loadBundle();
}

/** How long a picked trip's card stays highlighted before its day-by-day plan opens. */
export const OPEN_DELAY_MS = 1500;
let openTimer: ReturnType<typeof setTimeout> | null = null;
function cancelOpen() { if (openTimer) clearTimeout(openTimer); openTimer = null; }

/** "Open this trip": highlight the card now, then open the trip's day-by-day plan. The plan is fetched during the highlight.
    Nothing opens if the traveller picks another trip, moves to another tab or starts a new trip in the meantime. */
export async function openOption(label: string) {
  const opt = state.options.find((o) => o.label === label);
  if (!opt) return;
  cancelOpen();
  const id = opt.itinerary.id;
  openTimer = setTimeout(() => {
    openTimer = null;
    const s = state;
    if (s.selected === label && s.tab === "overview" && selectedOption(s)?.itinerary.id === id) set({ tab: "day" });
  }, OPEN_DELAY_MS);
  await selectOption(label);
  const s = state;
  if (s.selected === label && !s.bundle && s.error) cancelOpen(); // the plan did not load: stay on the Overview, where the error shows
}

/** Each plan load gets a number; only the newest one may write its result, so a slow load for an earlier pick can't replace the plan of the trip picked after it. */
let loadSeq = 0;
export async function loadBundle() {
  const s = state;
  const opt = selectedOption(s);
  if (!opt || !s.brief) return;
  const seq = ++loadSeq;
  set({ busy: "workspace", error: null });
  try {
    const bundle = await ws.workspace(s.brief, opt.itinerary, s.today);
    if (seq === loadSeq) set({ bundle, busy: "idle" });
  } catch (e) {
    if (seq === loadSeq) fail(e);
  }
}

// ---- edits -----------------------------------------------------------------------------------------------------------------------
// Shows a solved edit as a diff the traveller confirms, or says plainly why it cannot be made.
function presentEdit(res: EditResult) {
  set({ busy: "idle" });
  if (res.status !== "ok") {
    const fixes = res.fixes ?? [];
    say(`${res.note}${fixes.length ? " Tap a fix to try it:" : " Try other dates, cities or a higher budget."}`, { chips: fixes });
    return;
  }
  set({ pendingEdit: res });
  say("Here is the change. Apply it?", { edit: res, kind: "diff" });
}

/** A one-tap fix: re-plan with the patched brief when no trip is open yet, otherwise propose it as an edit. */
export async function applyFix(patch: Partial<Brief>) {
  if (!state.brief || state.busy !== "idle") return;
  if (!selectedOption(state)) { await runPlan({ ...state.brief, ...patch } as Brief); return; }
  await proposeEdit(patch);
}

export async function proposeEdit(patch: Partial<Brief>) {
  const s = state;
  if (!s.brief) return;
  const next = { ...s.brief, ...patch } as Brief;
  if (!selectedOption(s)) { await runPlan(next); return; }
  set({ busy: "edit", error: null });
  try {
    presentEdit(await ws.edit(next, selectedOption(s)?.itinerary ?? null, s.today));
  } catch (e) {
    fail(e);
  }
}

// Lock, unlock, swap or move one activity (same confirm-before-apply path as every other edit).
export async function dayEdit(edit: DayEditOp) {
  const s = state;
  const opt = selectedOption(s);
  if (!s.brief || !opt || s.busy !== "idle") return;
  set({ busy: "edit", error: null });
  try {
    presentEdit(await ws.dayEdit(s.brief, opt.itinerary, edit, s.today));
  } catch (e) {
    fail(e);
  }
}

export async function applyEdit() {
  const s = state;
  const e = s.pendingEdit;
  if (!e?.itinerary) return;
  const label = s.selected ?? e.itinerary.label;
  ++loadSeq; // an earlier plan load that is still running must not replace the edited trip
  set({ busy: "workspace", error: null });
  try {
    const itn = { ...e.itinerary, label };
    const bundle = await ws.workspace(e.brief, itn, s.today);
    const reg = await ws.register(bundle.spec, [itn]);
    reg.options.forEach((r) => rememberQuote(r.booking_id, r.seal, e.brief, label));
    const planned: PlannedOption = { label, itinerary: itn, differs: ["Your edited trip"], bookingId: reg.options[0]?.booking_id ?? null };
    const comparison = await ws.compare(e.brief, [{ itinerary: itn, differs: planned.differs }], s.today);
    set({ brief: e.brief, options: [planned], selected: label, bundle, pendingEdit: null, busy: "idle", followups: [],
      plan: s.plan ? { ...s.plan, brief: e.brief, options: [{ itinerary: itn, differs: planned.differs }], comparison, spec: bundle.spec } : s.plan });
    say(`Done. Your trip is now ₹${itn.total_cost.toLocaleString("en-IN")} and still passes all 12 rules. Want three fresh options for the updated brief?`, {
      chips: [{ label: "Re-plan three options", send: "__replan__" }] });
  } catch (err) {
    fail(err);
  }
}

export function cancelEdit() {
  set({ pendingEdit: null });
  say("Okay, I kept the trip as it was.");
}

export async function replanAll() {
  if (state.brief) await runPlan(state.brief);
}

export async function pickIdea(idea: Idea) {
  const b = state.brief;
  if (!b) return;
  const nights = Object.values(idea.nights).reduce((a, n) => a + n, 0);
  await runPlan({ ...b, cities: idea.cities.map((code) => ({ code, must: true })), nights, assumed: b.assumed.filter((a) => a !== "dates") });
}

export async function answerFollowup(patch: Partial<Brief> | null, label: string) {
  push(message({ role: "user", text: label }));
  set((s) => ({ followups: s.followups.filter((f) => !f.chips.some((c) => c.label === label)) }));
  if (patch) await proposeEdit(patch);
  else say("Okay, I kept it as it is.");
}

export function setTab(tab: TabId) { cancelOpen(); set({ tab }); } // the traveller chose where to go: a pending open never overrides it
export function setMode(mode: "traveller" | "agent") { set({ mode }); }

/** Start a new trip: clears this visit's conversation. Saved bookings stay (they are on this device, not in the chat),
    and the server is not reset, because on a shared server that would wipe other people's bookings too. */
export function reset() {
  cancelOpen();
  ++loadSeq;
  const keep = { today: state.today, names: state.names, agent: state.agent, ready: true, mode: state.mode };
  state = { ...initial, ...keep };
  listeners.forEach((l) => l());
}

/** Reopen a booking saved on this device: its trip becomes the open trip, on the Bookings tab. */
export async function openSaved(id: string) {
  const entry = getSaved(id);
  if (!entry || state.busy !== "idle") return;
  const label = entry.label || entry.booking.itinerary.label || "your_trip";
  rememberQuote(id, entry.seal, entry.brief, label);
  set({
    brief: (entry.brief as Brief | null) ?? null, plan: null, followups: [], pendingEdit: null, bundle: null, error: null,
    options: [{ label, itinerary: entry.booking.itinerary, differs: ["Your booked trip"], bookingId: id }], selected: label, tab: "bookings",
  });
  say(`Opened your booking ${id}.`);
  await loadBundle();
}

export const agentLabel = (a: AgentMeta | undefined) =>
  !a ? "" : a.source === "llm" ? `Read by ${a.provider ?? "AI"}${a.model ? ` (${a.model})` : ""}` : `Read by the offline parser${a.fallback ? ` · ${a.fallback}` : ""}`;

/** Tests only: start from a known state. */
export function _resetForTests(patch: Partial<WsState> = {}) { cancelOpen(); ++loadSeq; state = { ...initial, ...patch }; listeners.forEach((l) => l()); }
