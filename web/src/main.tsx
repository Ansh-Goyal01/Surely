import "@fontsource-variable/archivo/wdth.css";
import "./styles.css";

import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { App } from "./App";
import { AppPage } from "./app/AppPage";

// /story pulls in the WebGL sky, Lenis and the scroll scenes, so it loads on demand and /app stays light.
const StoryPage = lazy(() => import("./story/StoryPage"));
// the read-only traveller page and the client's quote page (links created in the Share tab)
const TripPage = lazy(() => import("./app/workspace/SharedPages").then((m) => ({ default: m.TripPage })));
// Trip Watch: the post-booking control tower (time machine over the mock TBO platform)
const WatchPage = lazy(() => import("./watch/WatchPage"));
// Traveller app: the direct-to-traveller view of a watched trip
const TravellerPage = lazy(() => import("./watch/TravellerPage"));
const QuotePage = lazy(() => import("./app/workspace/SharedPages").then((m) => ({ default: m.QuotePage })));

const root = document.getElementById("root");
if (!root) throw new Error("#root element is missing from index.html");

createRoot(root).render(
  <StrictMode>
    <BrowserRouter>
      <Suspense fallback={<p className="code note" role="status">Loading…</p>}>
        <Routes>
          <Route path="/" element={<Navigate to="/story" replace />} />
          <Route path="/story" element={<StoryPage />} />
          <Route path="/app" element={<AppPage />} />
          <Route path="/watch" element={<WatchPage />} />
          <Route path="/trip/:id" element={<TravellerPage />} />
          <Route path="/trip/:token" element={<TripPage />} />
          <Route path="/quote/:token" element={<QuotePage />} />
          <Route path="/status" element={<App />} />
          <Route path="*" element={<Navigate to="/app" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </StrictMode>,
);
