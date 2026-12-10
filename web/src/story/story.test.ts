import { describe, expect, it } from "vitest";

import citations from "../../../docs/CITATIONS.md?raw";
import { CITE, IMG, LOG } from "./content";
import page from "./StoryPage.tsx?raw";

// /story's copy is fixed text (the approved design). These tests fail if a figure or an MCP log line on the page
// drifts from the saved reports in eval/reports, so the "every number comes from eval/" rule stays enforced.
type Json = Record<string, any>;
const reports = import.meta.glob<Json>("../../../eval/reports/*.json", { eager: true, import: "default" });
const report = (name: string): Json => {
  const r = reports[`../../../eval/reports/${name}.json`];
  if (!r) throw new Error(`eval/reports/${name}.json is missing`);
  return r;
};

describe("/story figures match eval/reports", () => {
  it("98% is Surely's valid plans plus correct 'no valid trip' answers on the breaking test", () => {
    const c = report("breaking_test").systems.surely.counts;
    const total = c.valid + c.correct_infeasible + c.invalid + c.wrong_infeasible + c.no_answer;
    expect(total).toBe(50);
    expect(((c.valid + c.correct_infeasible) / total) * 100).toBe(98); // exact, not rounded
    expect(page).toContain('<span className="u" data-count="98" data-dec="0">98%</span>');
    expect(page).toContain("50 hard synthetic requests");
  });

  it("says the LLM baseline has not been run exactly while the report says so, with the partial count", () => {
    const bt = report("breaking_test");
    const notRun = bt.systems.llm_single?.status === "not_run";
    expect(page.includes("The LLM-only baseline has not been run")).toBe(notRun);
    const partial = bt.llm_partial;
    expect(page.includes(`(${partial?.requests_scored} of ${partial?.of} requests before a free-tier limit)`)).toBe(
      notRun && partial !== undefined,
    );
  });

  it("100%, 98.5% and 58 trips come from the impact simulation", () => {
    const sim = report("impact_sim");
    const s = sim.policies.surely_repair;
    expect(sim.trips_affected).toBe(58);
    expect(s.trips_retained).toBe(sim.trips_affected); // "kept every trip" is exact, not rounded
    expect(s.pct_gtv_retained).toBe(98.5);
    expect(Math.round((s.gtv_retained / sim.gtv_at_risk) * 1000) / 10).toBe(98.5);
    expect(sim.scenario.description).toContain("Paris closed 15-17 Jun");
    expect(page).toContain('<b data-count="100" data-dec="0">100%</b><span>of trips kept');
    expect(page).toContain('data-count="98.5" data-dec="1">98.5%');
    expect(page).toContain("Across 58 simulated trips");
    expect(page).toContain("kept every trip and 98.5% of booked value");
  });

  it("labels every published figure as not ours and links it to a source verified in docs/CITATIONS.md", () => {
    expect(page.match(/Published, not ours/g)).toHaveLength(3);
    const cited: [figure: string, url: string][] = [
      ["0.6%", CITE.travelPlanner], ["44.4%", CITE.atlas], ["97.9%", CITE.openSymbolic], ["97.0%", CITE.hao]];
    for (const [figure, url] of cited) {
      expect(page).toContain(figure);
      expect(citations).toContain(url);
      expect(citations).toContain(`**${figure}**`);
    }
    expect(page).not.toContain("Best multi-agent LLM system at ICLR 2026"); // not supported by the paper
    expect(page).toContain("self-reported");
  });
});

describe("/story MCP console replays the recorded session", () => {
  const mcp = report("mcp_session");
  const steps = mcp.steps as { tool: string; arguments: Json; is_error: boolean; reply: string }[];
  const shows = (full: string, shown: string) => (shown.endsWith("…") ? full.startsWith(shown.slice(0, -1)) : full === shown);

  it("was recorded, not written by hand, and refused apply_repair without a token", () => {
    expect(mcp.recorded).toBe(true);
    expect(mcp.apply_repair_refused_without_token).toBe(true);
  });

  it("shows each recorded call and reply in order (cut lines end with an ellipsis)", () => {
    expect(LOG).toHaveLength(steps.length * 2);
    steps.forEach((s, i) => {
      const [, , call] = LOG[i * 2];
      const [cls, , reply] = LOG[i * 2 + 1];
      const args = Object.keys(s.arguments).length ? `  ${JSON.stringify(s.arguments)}` : "";
      expect(shows(`${s.tool}${args}`, call)).toBe(true);
      expect(cls).toBe(s.is_error ? "no" : "ok");
      expect(shows(s.reply, reply)).toBe(true);
    });
  });
});

describe("/story links and assets", () => {
  it("sends every planner button to /planner", () => {
    const copilot = page.match(/<Link [^>]*data-copilot[^>]*>/g) ?? [];
    expect(copilot).toHaveLength(3);
    copilot.forEach((tag) => expect(tag).toContain('to="/planner"'));
  });

  it("serves every photo from /images/surely, never inlined", () => {
    Object.values(IMG).forEach((src) => expect(src).toMatch(/^\/images\/surely\/[a-z-]+\.jpg$/));
  });

  it("after-the-booking figures come from the post-booking simulation", () => {
    const w = report("watch_sim");
    const e = w.events;
    expect(e.detected_before_service_date).toBe(113);
    expect(e.supplier_events).toBe(113);
    expect(page).toContain('data-suf="/113">113/113</b>');
    const avoided = (w.fixes.cancel_refund_penalties_avoided - w.fixes.penalties_paid) / 1e5;
    expect(avoided.toFixed(1)).toBe("38.8");
    expect(page).toContain("₹38.8L</b>");
    expect((w.money_found.savings_captured / 1e5).toFixed(1)).toBe("3.1");
    expect(page).toContain("₹3.1L</b>");
    expect(Math.round(w.api_calls.saved_pct)).toBe(76);
    expect(page).toContain('<b data-count="76" data-dec="0">76%</b>');
    expect(w.trips_booked).toBe(60);
  });
});

