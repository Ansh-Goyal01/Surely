import { useState } from "react";

import { ApiError } from "../../api";
import { SourceChip, Spinner, inr } from "./Bits";
import type { Relaxation } from "./types";
import { selectedOption, useWorkspace } from "./useWorkspace";
import { ws } from "./wsApi";

const stamp = () => new Date().toLocaleTimeString("en-GB");

/** "This trip's proof": every check with its real values, how fresh it is, what is exact and what is estimated. */
function TripProof() {
  const s = useWorkspace();
  const opt = selectedOption(s);
  const [at, setAt] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [sources, setSources] = useState<{ name: string; url: string; licence: string; checked: string; verification: string }[] | null>(null);
  if (!opt || !s.brief) return <p className="note-box">Open a trip in the Planner tab to see its proof: every rule that was checked, with the real values.</p>;
  const checks = opt.itinerary.proof?.checks ?? [];
  const costs = s.bundle?.costs;
  const revalidate = async () => {
    setBusy(true);
    try { await ws.workspace(s.brief!, opt.itinerary, s.today); setAt(stamp()); } catch { setAt("FAILED: re-plan this trip"); } finally { setBusy(false); }
  };
  return (
    <section aria-label="This trip's proof">
      <header className="pane-head"><h2>This trip&apos;s proof</h2><span className="pv-score">{checks.filter((c) => c.passed).length} of {checks.length} checks passed</span></header>
      <ul className="proof-values">{checks.map((c) => (
        <li key={c.id} className={c.passed ? "pv-ok" : "pv-bad"}>
          <span className="pv-mark" aria-label={c.passed ? "passed" : "failed"}>{c.passed ? "✓" : "✗"}</span>
          <span className="pv-id code">{c.id}</span>
          <div className="pv-body"><b>{c.name}</b><p>{c.detail}</p>
            {Object.keys(c.values ?? {}).length > 0 && <details><summary>Show the values</summary><pre className="code">{JSON.stringify(c.values, null, 1)}</pre></details>}</div>
        </li>))}</ul>
      <div className="share-card">
        <h3>Price freshness</h3>
        <p>Prices come from the inventory snapshot the checker verified (rule H12 compares every price with the inventory). {at ? `Re-validated at ${at}.` : "Re-validate to run the checker again now."}</p>
        <button type="button" className="btn" disabled={busy} onClick={revalidate}>{busy ? <Spinner label="Checking…" /> : "Re-validate now"}</button>
      </div>
      {costs && (
        <div className="share-card"><h3>Exact versus estimated</h3>
          <p><b>Exact:</b> {inr(costs.exact_total)} from the (synthetic) inventory. <b>Estimated:</b> {inr(costs.estimate_total)} for food, local transport, visa fees and SIM, each with its basis in the Costs tab. <b>Not priced:</b> {costs.lines.filter((l) => l.kind === "not_priced").map((l) => l.label).join(", ") || "nothing"}.</p></div>)}
      <div className="share-card"><h3>Every source used</h3>
        {!sources && <button type="button" className="btn btn-ghost" onClick={() => ws.sources().then((r) => setSources(r.sources)).catch(() => setSources([]))}>Show sources and licences</button>}
        {sources && <ul>{sources.map((x) => <li key={x.url}><SourceChip source={x} /> <span className="code">{x.licence}</span><br /><small>{x.verification}</small></li>)}</ul>}</div>
    </section>
  );
}

/** "Try to break it": type an impossible request; Surely says exactly why it cannot be done and the smallest changes that work. */
function BreakIt() {
  const s = useWorkspace();
  const [text, setText] = useState("Rome, Florence, Barcelona, Paris and Amsterdam in 5 nights for 2 adults, ₹50,000 total, 5-star hotels");
  const [out, setOut] = useState<{ title: string; body: string; fixes: Relaxation[] } | null>(null);
  const [busy, setBusy] = useState(false);
  const go = async () => {
    setBusy(true);
    setOut(null);
    try {
      const turn = await ws.turn(text, { brief: null, itinerary: null, options: [], today: s.today });
      if (turn.kind !== "plan" || !turn.brief) { setOut({ title: "That is not a trip request", body: turn.reply, fixes: [] }); return; }
      const plan = await ws.planStream(turn.brief, s.today, () => undefined);
      if (plan.status === "ok") {
        const cheapest = Math.min(...plan.options.map((o) => o.itinerary.total_cost));
        setOut({ title: "Surely found valid trips", body: `This request is possible: ${plan.options.length} valid trip${plan.options.length === 1 ? "" : "s"}, the cheapest ${inr(cheapest)}, each checked against all 12 rules. Try asking for something harder.`, fixes: [] });
      } else {
        setOut({ title: plan.status === "infeasible" ? "Proven impossible" : "No answer within the time limit",
          body: plan.status === "infeasible"
            ? "The solver proved that no trip satisfies every hard rule at once (dates, connections, budget, hotel rating, nights per city). It did not invent a plan that bends a rule."
            : "The solver ran out of time without finding or ruling out a plan, so Surely says so instead of guessing.", fixes: plan.relaxations.filter((r) => r.feasible).slice(0, 4) });
      }
    } catch (e) {
      setOut({ title: "Could not run", body: e instanceof ApiError ? e.message : "Something went wrong.", fixes: [] });
    } finally { setBusy(false); }
  };
  return (
    <section aria-label="Try to break it">
      <header className="pane-head"><h2>Try to break it</h2><span className="code">Type anything impossible</span></header>
      <label htmlFor="break" className="code">Your request</label>
      <textarea id="break" rows={3} value={text} onChange={(e) => setText(e.target.value)} className="break-box" />
      <button type="button" className="btn" disabled={busy || !text.trim()} onClick={go}>{busy ? <Spinner label="Asking the solver…" /> : "Try it"}</button>
      {out && (
        <div className="break-out" role="status">
          <h3>{out.title}</h3><p>{out.body}</p>
          {out.fixes.length > 0 && <><p className="code">The smallest changes that would work (each measured):</p>
            <ul>{out.fixes.map((f) => <li key={f.label}>{f.label}{f.min_cost ? ` · the cheapest trip would then cost ${inr(f.min_cost)}` : ""}</li>)}</ul></>}
        </div>)}
    </section>
  );
}

export function Evidence() {
  return (
    <div className="ws-shell evidence-panel">
      <TripProof />
      <BreakIt />
      <header className="pane-head"><h2>How Surely was tested</h2><span className="code">Plain language · full reports below · every number is from a seeded script</span></header>
      <p>The breaking test gives 50 hard requests to Surely and checks every answer with an independent checker. The impact simulation replays one disruption over hundreds of synthetic trips. Both are simulated, with exact model names and honest caveats in the reports below.</p>
    </div>
  );
}
