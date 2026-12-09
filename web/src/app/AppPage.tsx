import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api";
import { Metrics } from "./Metrics";
import { Evidence } from "./workspace/Evidence";
import { Workspace } from "./workspace/Workspace";
import { reset } from "./workspace/useWorkspace";

type Tab = "copilot" | "evidence";

/** The Copilot: one conversation and one Trip Workspace (overview, day by day, map, costs, before you go, bookings). */
export function AppPage() {
  const [tab, setTab] = useState<Tab>("copilot");
  const [today, setToday] = useState<string>("");

  useEffect(() => { api.meta().then((m) => setToday(m.today)).catch(() => undefined); }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (e.shiftKey && e.key.toLowerCase() === "r" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") void reset();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="shell">
      <header className="topbar">
        <Link to="/story" className="brand">SURELY</Link>
        <nav aria-label="Sections" className="code">
          <button type="button" aria-current={tab === "copilot"} onClick={() => setTab("copilot")}>COPILOT</button>
          <button type="button" aria-current={tab === "evidence"} onClick={() => setTab("evidence")}>EVIDENCE</button>
          <Link to="/watch">TRIP WATCH</Link>
          <Link to="/story">STORY</Link>
        </nav>
        <span className="code banner">SYNTHETIC INVENTORY · SIMULATED · TODAY <span className="today">{today}</span> · SHIFT+R RESETS</span>
      </header>
      {tab === "evidence" ? <main className="stack"><Evidence /><Metrics /></main> : <main><Workspace /></main>}
    </div>
  );
}
