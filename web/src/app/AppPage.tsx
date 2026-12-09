import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { Workspace } from "./workspace/Workspace";
import { init, reset, send } from "./workspace/useWorkspace";

/** The Planner tab: one conversation and one trip workspace (overview, day by day, map, costs, before you go,
    bookings), full height under the shell's nav. Another tab can hand it a request to plan (Explore does). */
export function AppPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const request = (location.state as { request?: string } | null)?.request;

  useEffect(() => {
    if (!request) return;
    navigate(location.pathname, { replace: true, state: null });
    void init().then(() => send(request));
  }, [request, navigate, location.pathname]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement).tagName;
      if (e.shiftKey && e.key.toLowerCase() === "r" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") void reset();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <div className="shell planner-view">
      <main><Workspace /></main>
    </div>
  );
}

export default AppPage;
