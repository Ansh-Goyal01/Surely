import { lazy, Suspense, useEffect, useState } from "react";

import { ByGoTab } from "./ByGoTab";
import { ChatPane } from "./ChatPane";
import { CostsTab } from "./CostsTab";
import { DayTab } from "./DayTab";
import { Overview } from "./Overview";
import { ShareTab } from "./ShareTab";
import { BookingsTab, LiveTab } from "./TripActions";
import type { TabId } from "./types";
import { init, reset, setMode, setTab, titleOf, useWorkspace } from "./useWorkspace";
import "./workspace.css";

const MapTab = lazy(() => import("./MapTab").then((m) => ({ default: m.MapTab }))); // Leaflet loads only with the map

const TABS: { id: TabId; label: string }[] = [
  { id: "overview", label: "Overview" }, { id: "day", label: "Day by day" }, { id: "map", label: "Map" }, { id: "costs", label: "Costs" },
  { id: "go", label: "Before you go" }, { id: "bookings", label: "Bookings" }, { id: "live", label: "Live trip" }, { id: "share", label: "Share" },
];

/** Left ~38%: the conversation. Right ~62%: the Trip Workspace. On a phone the two become tabs. */
export function Workspace() {
  const s = useWorkspace();
  const [pane, setPane] = useState<"chat" | "trip">("chat");
  useEffect(() => { void init(); }, []);
  // a new plan or an opened trip is something to look at: on a phone, bring the trip pane forward
  useEffect(() => { if (s.selected) setPane("trip"); }, [s.selected]);
  // each tab opens at its top
  useEffect(() => { document.querySelector(".ws-panel")?.scrollTo(0, 0); }, [s.tab]);

  const onTabKey = (e: React.KeyboardEvent, i: number) => {
    const next = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : null;
    if (next === null) return;
    const t = TABS[(next + TABS.length) % TABS.length];
    setTab(t.id);
    document.getElementById(`tab-${t.id}`)?.focus();
  };

  return (
    <div className="ws-shell">
      <div className="ws-mobile-tabs" role="tablist" aria-label="Show">
        <button type="button" role="tab" aria-selected={pane === "chat"} onClick={() => setPane("chat")}>Chat</button>
        <button type="button" role="tab" aria-selected={pane === "trip"} onClick={() => setPane("trip")}>Trip{s.options.length ? ` · ${s.options.length}` : ""}</button>
      </div>
      <div className="ws-grid" data-pane={pane}>
        <ChatPane />
        <section className="ws-pane" aria-label="Trip workspace">
          <div className="ws-bar">
            <div className="ws-tabs" role="tablist" aria-label="Trip workspace sections">
              {TABS.map((t, i) => (
                <button key={t.id} id={`tab-${t.id}`} type="button" role="tab" aria-selected={s.tab === t.id} aria-controls={`panel-${t.id}`}
                  tabIndex={s.tab === t.id ? 0 : -1} onClick={() => setTab(t.id)} onKeyDown={(e) => onTabKey(e, i)}>{t.label}</button>))}
            </div>
            {(s.messages.length > 0 || s.selected) && (
              <button type="button" className="link code new-trip" disabled={s.busy !== "idle"} onClick={() => reset()}>New trip</button>)}
            <div className="mode-toggle" role="group" aria-label="Who is using Surely">
              <button type="button" aria-pressed={s.mode === "traveller"} onClick={() => setMode("traveller")}>Traveller</button>
              <button type="button" aria-pressed={s.mode === "agent"} onClick={() => setMode("agent")}>Agent</button>
            </div>
          </div>
          {s.selected && <p className="trip-line"><span>Open</span> {titleOf(s.selected)}{s.bundle ? <i>Checked just now</i> : null}</p>}
          <div role="tabpanel" id={`panel-${s.tab}`} aria-labelledby={`tab-${s.tab}`} className="ws-panel">
            {s.tab === "overview" && <Overview />}
            {s.tab === "day" && <DayTab />}
            {s.tab === "map" && <Suspense fallback={<p className="plan-wait">Loading the map…</p>}><MapTab /></Suspense>}
            {s.tab === "costs" && <CostsTab />}
            {s.tab === "go" && <ByGoTab />}
            {s.tab === "bookings" && <BookingsTab />}
            {s.tab === "live" && <LiveTab />}
            {s.tab === "share" && <ShareTab />}
          </div>
        </section>
      </div>
    </div>
  );
}
