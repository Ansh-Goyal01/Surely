import { describe, expect, it } from "vitest";

import { FIG } from "./figures";
import page from "../views/HowItWorks.tsx?raw";

// How it works reads its results from FIG; these tests fail if FIG drifts from the saved reports in eval/reports.
type Json = Record<string, any>;
const reports = import.meta.glob<Json>("../../../eval/reports/*.json", { eager: true, import: "default" });
const report = (name: string): Json => {
  const r = reports[`../../../eval/reports/${name}.json`];
  if (!r) throw new Error(`eval/reports/${name}.json is missing`);
  return r;
};
const lakh = (inr: number) => Math.round(inr / 10_000) / 10;

describe("landing figures match eval/reports", () => {
  it("watch simulation: trips, catches, penalties avoided, savings and API calls", () => {
    const w = report("watch_sim");
    expect(w.simulated).toBe(true);
    expect(FIG.watch.trips).toBe(w.trips_booked);
    expect(FIG.watch.caught).toBe(w.events.detected_before_service_date);
    expect(FIG.watch.events).toBe(w.events.supplier_events);
    expect(FIG.watch.lagDays).toBe(w.events.lag_days_median);
    expect(FIG.watch.fixesProved).toBe(w.fixes.proved);
    expect(FIG.watch.avoidedLakh).toBe(lakh(w.fixes.cancel_refund_penalties_avoided - w.fixes.penalties_paid));
    expect(FIG.watch.savedLakh).toBe(lakh(w.money_found.savings_captured));
    expect(FIG.watch.priceDrops).toBe(w.money_found.price_drop_rebooks);
    expect(FIG.watch.upgradeOffers).toBe(w.money_found.upgrade_offers);
    expect(FIG.watch.upgradesSold).toBe(w.money_found.upgrades_sold);
    expect(FIG.watch.fewerCallsPct).toBe(Math.round(w.api_calls.saved_pct));
    expect(FIG.watch.handledAuto).toBe(w.issues.handled_automatically);
    expect(FIG.watch.issues).toBe(w.issues.total);
  });

  it("value calculator rates are the watch simulation's own totals", () => {
    const w = report("watch_sim");
    const s = FIG.sim;
    expect(s.bookedValue).toBe(w.booked_value);
    expect(s.savingsCaptured).toBe(w.money_found.savings_captured);
    expect(s.split).toEqual(w.money_found.split);
    expect(s.upsellValue).toBe(w.money_found.upsell_value);
    expect(s.agentMarkup).toBe(w.money_found.agent_markup);
    expect(s.penaltiesPaid).toBe(w.fixes.penalties_paid);
    expect(s.cancelRefundPenalties).toBe(w.fixes.cancel_refund_penalties_avoided);
    expect(s.neededAnAgent).toBe(w.issues.needed_an_agent);
    expect(s.apiCostSurely).toBe(w.api_calls.surely.cost_inr);
    expect(s.apiCostDaily).toBe(w.api_calls.check_daily.cost_inr);
  });

  it("impact simulation: affected trips, value kept and penalties", () => {
    const sim = report("impact_sim");
    expect(FIG.impact.affected).toBe(sim.trips_affected);
    expect(FIG.impact.keptPct).toBe(sim.policies.surely_repair.pct_gtv_retained);
    expect(FIG.impact.surelyLakh).toBe(lakh(sim.policies.surely_repair.penalties_paid));
    expect(FIG.impact.cancelCrore).toBe(Math.round(sim.policies.cancel_refund.penalties_paid / 100_000) / 100);
  });

  it("every result on the page is read from FIG, not typed in", () => {
    for (const key of ["w.caught", "w.events", "w.avoidedLakh", "w.savedLakh", "w.fewerCallsPct", "FIG.impact.keptPct"]) {
      expect(page).toContain(key);
    }
    expect(page).not.toMatch(/113 of 113|38\.8|₹3\.1L|76%/);
  });

  it("the TravelPlanner figure is labelled as published work with its citation", () => {
    expect(page).toContain("0.6%");
    expect(page).toContain("published, not ours");
    expect(page).toContain("CITE.travelPlanner");
    expect(page).toContain("All figures are simulated");
  });
});
