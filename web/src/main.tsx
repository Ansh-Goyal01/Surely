import "@fontsource-variable/archivo/wdth.css";
import "./styles.css";

import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { App } from "./App";
import { AppPage } from "./app/AppPage";

// /story pulls in the WebGL sky, Lenis and the scroll scenes, so it loads on demand and /app stays light.
const StoryPage = lazy(() => import("./story/StoryPage"));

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
          <Route path="/status" element={<App />} />
          <Route path="*" element={<Navigate to="/app" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </StrictMode>,
);
