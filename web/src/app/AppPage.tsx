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
        <Link to="/" className="brand">Surely</Link>
        <nav aria-label="Sections">
          <button type="button" aria-current={tab === "copilot"} onClick={() => setTab("copilot")}>Planner</button>
          <button type="button" aria-current={tab === "evidence"} onClick={() => setTab("evidence")}>Evidence</button>
          <Link to="/watch">Control tower</Link>
          <Link to="/">About</Link>
        </nav>
        <span className="banner">Synthetic inventory · today is <span className="today">{today}</span> · Shift+R resets</span>
      </header>
      {tab === "evidence" ? <main className="stack"><Evidence /><Metrics /></main> : <main><Workspace /></main>}
    </div>
  );
}
