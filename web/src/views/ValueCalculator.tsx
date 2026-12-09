/* What Surely is worth to TBO, for a book of the size the reader chooses. Every rate is a per-trip total from the
   60-trip watch simulation (FIG.sim, checked against eval/reports by landing.test.ts), scaled by the reader's trip
   count and average trip value. The one number not from the simulation, minutes an agent spends on a change by
   hand, is the reader's own estimate and is labelled so. */
import { animate } from "motion/react";
import { useEffect, useMemo, useState } from "react";

import { FIG } from "../landing/figures";
import { inr, inrCompact } from "../watch/format";

const S = FIG.sim;
const W = FIG.watch;
const PER_TRIP_VALUE = S.bookedValue / W.trips;

/** The yearly figures for a book: plain arithmetic on the simulation's per-trip totals. */
export function valueFor(trips: number, avgValue: number, minutesPerChange: number) {
  const scale = (avgValue / PER_TRIP_VALUE) * (trips / W.trips); // money scales with value and volume
  const per = trips / W.trips; // counts scale with volume only
  return {
    found: S.savingsCaptured * scale,
    platform: S.split.platform * scale,
    agents: S.split.agent * scale,
    markup: S.agentMarkup * scale,
    travellers: S.split.traveller * scale,
    premium: S.upsellValue * scale,
    avoided: (S.cancelRefundPenalties - S.penaltiesPaid) * scale,
    hours: (W.handledAuto * per * minutesPerChange) / 60,
    autoChanges: W.handledAuto * per,
    agentChanges: S.neededAnAgent * per,
    watchCost: S.apiCostSurely * per,
    dailyCost: S.apiCostDaily * per,
  };
}

function Num({ value, fmt }: { value: number; fmt: (n: number) => string }) {
  const [shown, setShown] = useState(value);
  useEffect(() => {
    const c = animate(shown, value, { duration: 0.5, ease: [0.2, 0.7, 0.2, 1], onUpdate: setShown });
    return () => c.stop();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value]);
  return <>{fmt(shown)}</>;
}

const count = (n: number) => Math.round(n).toLocaleString("en-IN");

export function ValueCalculator() {
  const [trips, setTrips] = useState(5000);
  const [avg, setAvg] = useState(Math.round(PER_TRIP_VALUE / 10000) * 10000);
  const [mins, setMins] = useState(20);
  const v = useMemo(() => valueFor(trips, avg, mins), [trips, avg, mins]);

  return (
    <div className="vc">
      <div className="vc-inputs">
        <label><span>Complex trips a year</span><b>{count(trips)}</b>
          <input type="range" min={500} max={100000} step={500} value={trips} onChange={(e) => setTrips(+e.target.value)} /></label>
        <label><span>Average trip value</span><b>{inr(avg)}</b>
          <input type="range" min={100000} max={1000000} step={10000} value={avg} onChange={(e) => setAvg(+e.target.value)} /></label>
        <label><span>Minutes an agent spends on a change by hand <i>your estimate</i></span><b>{mins} min</b>
          <input type="range" min={5} max={60} step={5} value={mins} onChange={(e) => setMins(+e.target.value)} /></label>
      </div>
      <dl className="vc-out">
        <div className="vc-hero"><dt>Penalties customers avoid, against cancel and refund</dt><dd><Num value={v.avoided} fmt={inrCompact} /></dd>
          <p>Trips kept on the platform instead of refunded.</p></div>
        <div><dt>Found in hotel price drops</dt><dd><Num value={v.found} fmt={inrCompact} /></dd>
          <p>TBO <Num value={v.platform} fmt={inrCompact} /> · agents <Num value={v.agents} fmt={inrCompact} /> · travellers <Num value={v.travellers} fmt={inrCompact} /></p></div>
        <div><dt>Premium rooms sold that would have gone unsold</dt><dd><Num value={v.premium} fmt={inrCompact} /></dd>
          <p>Agents earn <Num value={v.markup} fmt={inrCompact} /> in markup on them.</p></div>
        <div><dt>Agent hours freed</dt><dd><Num value={v.hours} fmt={count} /> h</dd>
          <p><Num value={v.autoChanges} fmt={count} /> changes handled with no one; <Num value={v.agentChanges} fmt={count} /> still go to an agent, with a fix ready.</p></div>
        <div><dt>Cost of watching every booking</dt><dd><Num value={v.watchCost} fmt={inrCompact} /></dd>
          <p>Against <Num value={v.dailyCost} fmt={inrCompact} /> for checking every booking daily.</p></div>
      </dl>
      <p className="vc-note">Rates per trip come from the {W.trips}-trip simulation on synthetic inventory with seeded supplier events, scaled
        linearly. API costs use illustrative per-call prices (TBO's are contractual). A forecast needs TBO's real event rates.</p>
    </div>
  );
}
