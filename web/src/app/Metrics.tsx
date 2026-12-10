import { useEffect, useState } from "react";

import { api, ApiError, inr } from "../api";

type Counts = { valid: number; correct_infeasible: number; invalid: number; wrong_infeasible: number; no_answer: number };
export type BreakingReport = {
  seed: number; requests: number; claim: string;
  systems: Record<string, { status?: string; reason?: string; model?: string; counts?: Counts; latency_s?: { median: number; p95: number; max: number } }>;
};
type Policy = { trips_retained: number; pct_trips_retained: number; gtv_retained: number; pct_gtv_retained: number;
  penalties_paid: number; penalties_avoided_vs_cancel: number; extra_cost_to_customers: number };
export type ImpactReport = {
  claim: string; trips_total: number; trips_affected: number; gtv_at_risk: number; scenario: { seed: number; description: string };
  policies: Record<"cancel_refund" | "manual_rebook" | "surely_repair", Policy>;
  time_to_proposal_s: { median: number; p95: number }; manual_time_to_quote_min: { assumed: number };
};

type Load<T> = { state: "loading" } | { state: "missing"; detail: string } | { state: "ready"; data: T };

/** Fetch one saved evaluation report. A report that was never generated is shown as missing, never invented. */
export function useReport<T>(name: string): Load<T> {
  const [load, setLoad] = useState<Load<T>>({ state: "loading" });
  useEffect(() => {
    let live = true;
    api.report<T>(name)
      .then((data) => live && setLoad({ state: "ready", data }))
      .catch((e: unknown) => live && setLoad({ state: "missing", detail: e instanceof ApiError ? e.message : "unavailable" }));
    return () => { live = false; };
  }, [name]);
  return load;
}

/** Whether a latency target is met, read from the report so the sentence cannot go stale when the numbers change. */
export function targetVerdict(lat: { median: number; p95: number }, targetS: number): string {
  if (lat.median > targetS) return "not met";
  return lat.p95 <= targetS ? "met" : "met at the median, not at p95";
}

/** Systems with results, plus each distinct "not run" reason once (both LLM rows share it when the baseline did not run). */
function distinctRows(systems: BreakingReport["systems"]) {
  const seen = new Set<string>();
  return Object.entries(systems).filter(([, s]) => {
    if (s.counts) return true;
    const key = s.reason ?? "";
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

const SYSTEM_LABEL: Record<string, string> = { surely: "Surely", llm_single: "LLM only (1 attempt)", llm_corrected: "LLM only (3 self-corrections)" };
const POLICY_LABEL = { cancel_refund: "Cancel and refund", manual_rebook: "Manual rebook (assumed)", surely_repair: "Surely repair" } as const;

export function Metrics() {
  const breaking = useReport<BreakingReport>("breaking_test.json");
  const impact = useReport<ImpactReport>("impact_sim.json");
  return (
    <section className="panel metrics" aria-label="Evidence">
      <header className="panel-head"><h2>Evidence</h2><span className="code">Every number comes from eval/reports · simulated</span></header>

      <h3>Breaking test: {breaking.state === "ready" ? `${breaking.data.requests} hard requests` : "50 hard requests"}</h3>
      {breaking.state === "loading" && <p className="code note">Loading report…</p>}
      {breaking.state === "missing" && <p className="code note" role="status">{breaking.detail}</p>}
      {breaking.state === "ready" && <>
        <p>{breaking.data.claim}</p>
        <table className="compare code">
          <thead><tr><th>SYSTEM</th><th>VALID</th><th>Correctly infeasible</th><th>INVALID</th><th>No answer</th></tr></thead>
          <tbody>{distinctRows(breaking.data.systems).map(([k, s]) => s.counts ? (
            <tr key={k}><td>{SYSTEM_LABEL[k] ?? k}</td><td>{s.counts.valid}</td><td>{s.counts.correct_infeasible}</td><td>{s.counts.invalid}</td><td>{s.counts.no_answer}</td></tr>
          ) : (
            <tr key={k}><td>{k.startsWith("llm") ? "LLM only" : SYSTEM_LABEL[k] ?? k}</td><td colSpan={4}>Not run: {s.reason}</td></tr>))}</tbody>
        </table>
        {breaking.data.systems.surely?.latency_s && (
          <p className="code note">Surely plan latency on this machine: median {breaking.data.systems.surely.latency_s.median}s, p95 {breaking.data.systems.surely.latency_s.p95}s (target 2s: {targetVerdict(breaking.data.systems.surely.latency_s, 2)}).</p>)}
      </>}

      <h3>Impact simulation</h3>
      {impact.state === "loading" && <p className="code note">Loading report…</p>}
      {impact.state === "missing" && <p className="code note" role="status">{impact.detail}</p>}
      {impact.state === "ready" && <>
        <p>{impact.data.claim}</p>
        <table className="compare code">
          <thead><tr><th>POLICY</th><th>Trips kept</th><th>Value kept</th><th>Penalties paid</th><th>Avoided vs cancel</th></tr></thead>
          <tbody>{(Object.keys(POLICY_LABEL) as (keyof typeof POLICY_LABEL)[]).map((k) => {
            const p = impact.data.policies[k];
            return <tr key={k}><td>{POLICY_LABEL[k]}</td><td>{p.pct_trips_retained}%</td><td>{p.pct_gtv_retained}%</td>
              <td>{inr(p.penalties_paid)}</td><td>{inr(p.penalties_avoided_vs_cancel)}</td></tr>;
          })}</tbody>
        </table>
        <p className="code note">Repair proposal time (measured): median {impact.data.time_to_proposal_s.median}s, p95 {impact.data.time_to_proposal_s.p95}s (target 1s: {targetVerdict(impact.data.time_to_proposal_s, 1)}).
          Manual rebook time of {impact.data.manual_time_to_quote_min.assumed} min is an assumption, not a measurement.</p>
      </>}
    </section>
  );
}
