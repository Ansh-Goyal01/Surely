import "@fontsource-variable/archivo/wdth.css";
import "@fontsource-variable/eb-garamond/wght.css";
import "@fontsource-variable/eb-garamond/wght-italic.css";
import "@fontsource-variable/jost/wght.css";
import "@fontsource/courier-prime/400.css";
import "./styles.css";
import "./theme/theme.css";

import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { App } from "./App";
import { AppPage } from "./app/AppPage";
import { Shell } from "./shell/Shell";

// the story pulls in the WebGL sky, Lenis and the scroll scenes, so it loads on demand and the planner stays light
const StoryPage = lazy(() => import("./story/StoryPage"));
const HowItWorks = lazy(() => import("./views/HowItWorks"));
const Explore = lazy(() => import("./views/Explore"));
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
          {/* the platform: one shell, six tabs, each its own view */}
          <Route element={<Shell />}>
            <Route path="/" element={<StoryPage />} />
            <Route path="/planner" element={<AppPage />} />
            <Route path="/how-it-works" element={<HowItWorks />} />
            <Route path="/explore" element={<Explore />} />
            <Route path="/watch" element={<WatchPage />} />
            <Route path="/traveller/:id" element={<TravellerPage />} />
          </Route>
          {/* old addresses */}
          <Route path="/app" element={<Navigate to="/planner" replace />} />
          <Route path="/story" element={<Navigate to="/" replace />} />
          <Route path="/story-film" element={<Navigate to="/" replace />} />
          <Route path="/landing" element={<Navigate to="/how-it-works" replace />} />
          {/* pages shared outside the platform */}
          <Route path="/trip/:token" element={<TripPage />} />
          <Route path="/quote/:token" element={<QuotePage />} />
          <Route path="/status" element={<App />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </StrictMode>,
);
