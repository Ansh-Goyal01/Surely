import { describe, expect, it } from "vitest";

import { FIG } from "../landing/figures";
import { valueFor } from "./ValueCalculator";

describe("value calculator", () => {
  it("returns the simulation's own totals for the simulation's own book", () => {
    const v = valueFor(FIG.watch.trips, FIG.sim.bookedValue / FIG.watch.trips, 20);
    expect(v.found).toBeCloseTo(FIG.sim.savingsCaptured);
    expect(v.platform + v.agents + v.travellers).toBeCloseTo(FIG.sim.savingsCaptured);
    expect(v.avoided).toBeCloseTo(FIG.sim.cancelRefundPenalties - FIG.sim.penaltiesPaid);
    expect(v.autoChanges).toBe(FIG.watch.handledAuto);
    expect(v.hours).toBeCloseTo((FIG.watch.handledAuto * 20) / 60);
  });

  it("scales money with volume and trip value, and counts with volume only", () => {
    const base = valueFor(100, 200000, 20);
    const more = valueFor(200, 400000, 20);
    expect(more.found).toBeCloseTo(base.found * 4);
    expect(more.autoChanges).toBeCloseTo(base.autoChanges * 2);
    expect(more.watchCost).toBeCloseTo(base.watchCost * 2);
  });
});
