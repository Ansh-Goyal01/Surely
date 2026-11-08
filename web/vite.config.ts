import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The browser only ever talks to the gateway, via this proxy (decision D-004).
const GATEWAY_URL = "http://127.0.0.1:8080";

export default defineConfig({
  plugins: [react()],
  server: {
    // Same loopback address as the gateway and solver; "localhost" can resolve to ::1 only.
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": GATEWAY_URL },
  },
  // `npm run preview` serves the production build (used for Lighthouse) with the same gateway proxy.
  preview: { host: "127.0.0.1", port: 4173, strictPort: true, proxy: { "/api": GATEWAY_URL } },
  test: { environment: "node" },
});
