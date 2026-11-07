import { describe, expect, it } from "vitest";

import { describeChain } from "./chain";

describe("describeChain", () => {
  it("reports every service up when the gateway relays a healthy solver", () => {
    const state = describeChain({
      status: 200,
      body: {
        status: "ok",
        service: "gateway",
        solver: { status: "ok", ortools: "9.15.0", cpsat_smoke: { status: "OPTIMAL" } },
      },
    });

    expect(state).toEqual({
      gateway: "up",
      solver: "up",
      detail: "OR-Tools 9.15.0 · CP-SAT OPTIMAL",
    });
  });

  it("reports the solver down when the gateway answers 502", () => {
    const state = describeChain({
      status: 502,
      body: { status: "error", service: "gateway", error: "solver unavailable" },
    });

    expect(state.gateway).toBe("up");
    expect(state.solver).toBe("down");
  });

  it("reports the gateway down when there was no response at all", () => {
    const state = describeChain(null);

    expect(state.gateway).toBe("down");
    expect(state.solver).toBe("unknown");
  });

  it("treats a malformed 200 body as a failed solver instead of trusting it", () => {
    const state = describeChain({ status: 200, body: { status: "ok", solver: "nope" } });

    expect(state.gateway).toBe("up");
    expect(state.solver).toBe("down");
  });
});
