import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { ProofCardView } from "../ProofCard";
import { fullMotion, gsap } from "../../motion/gsap";
import { animate } from "motion/react";
import ElectricBorder from "../../vendor/reactbits/ElectricBorder";
import Stack from "../../vendor/reactbits/Stack";
import { CityPhoto, Spinner, inr } from "./Bits";
import { SavedBookings } from "./SavedBookings";
import { markCounted, priceStart } from "./priceCount";
import type { Brief, Chip, OptionCard } from "./types";
import { openOption, proposeEdit, selectedOption, send, titleOf, useWorkspace } from "./useWorkspace";

const INTERESTS = ["museums", "food", "history", "architecture", "nightlife", "beaches", "temples", "nature", "shopping", "cooking"];
const FOODS = ["vegetarian", "vegan", "jain", "halal", "no_beef", "egg_free"];
const ACCESS = ["wheelchair", "limited_mobility"];
const AREAS = [["any", "Any area"], ["central", "Central"], ["near_transport", "Near the station"], ["quiet", "Quiet area"]] as const;
const label = (s: string) => s.replace(/_/g, " ");

// three ways in, each a real request the planner answers from the inventory
const STARTERS = [
  { photo: "florence", title: "Rome, Florence and Barcelona", line: "10 nights · 2 adults · ₹4 lakh · museums and food",
    send: "Rome, Florence and Barcelona, 10 nights, 2 adults, ₹4 lakh, museums and food" },
  { photo: "paris", title: "Paris and Rome", line: "6 nights · 2 adults · ₹3 lakh",
    send: "Paris and Rome, 6 nights, 2 adults, ₹3 lakh" },
  { photo: "amsterdam", title: "Not sure where yet", line: "10 days in Europe in June · food and history · vegetarian · ₹4 lakh for two",
    send: "10 days in Europe in June, food and history, ₹4 lakh for two, vegetarian" },
];

function Welcome({ busy }: { busy: boolean }) {
  return (
    <div className="ws-welcome">
      <h2>Where are they going?</h2>
      <p className="ws-lead">Type the request the way the customer said it. Surely returns three trips that pass every booking rule,
        each with a day-by-day plan, a map, costs and a visa and packing pack.</p>
      <ul className="ws-starters" aria-label="Start from a request">
        {STARTERS.map((st) => (
          <li key={st.title}>
            <button type="button" className="starter" disabled={busy} onClick={() => void send(st.send)}>
              <img src={`/images/surely/${st.photo}.jpg`} alt="" width={480} height={600} decoding="async" />
              <span className="starter-body"><b>{st.title}</b><small>{st.line}</small><i>Plan this trip</i></span>
            </button>
          </li>))}
      </ul>
      <ol className="ws-howto">
        <li><b>Describe it</b><p>Cities, dates, budget, tastes and food needs. Surely shows what it understood and what it assumed.</p></li>
        <li><b>Compare three trips</b><p>A solver builds them and a separate checker re-reads every time and price against twelve rules.</p></li>
        <li><b>Change and book</b><p>Edit by chat or by chip and see the change first. Holds, bookings and repairs each need an approval.</p></li>
      </ol>
      <p className="note">Synthetic inventory and simulated bookings: no real supplier is called.</p>
    </div>
  );
}

function Toggle({ options, value, onChange }: { options: string[]; value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="toggles">{options.map((o) => (
      <label key={o} className={`toggle ${value.includes(o) ? "on" : ""}`}>
        <input type="checkbox" checked={value.includes(o)} onChange={() => onChange(value.includes(o) ? value.filter((x) => x !== o) : [...value, o])} />
        {label(o)}
      </label>))}
    </div>
  );
}

const WINDOW_END = "2027-06-30"; // the synthetic inventory's last day
/** The latest departure that still gets home by the end of the inventory window. */
function lastDeparture(nights: number): string {
  const d = new Date(`${WINDOW_END}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() - Math.max(1, nights));
  return d.toISOString().slice(0, 10);
}
const dayMonthOf = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", timeZone: "UTC" });

/** The editor for one chip of the Trip Brief. Saving proposes an edit: a re-solve with a diff, applied only on confirm. */
function ChipEditor({ chip, brief, onClose }: { chip: Chip; brief: Brief; onClose: () => void }) {
  const s = useWorkspace();
  const [d, setD] = useState<Brief>(brief);
  const names = s.names;
  const upd = <K extends keyof Brief>(k: K, v: Brief[K]) => setD((x) => ({ ...x, [k]: v }));
  const save = (patch: Partial<Brief>) => { onClose(); void proposeEdit(patch); };
  const numInput = (id: string, v: number, min: number, max: number, on: (n: number) => void, text: string) => (
    <label htmlFor={id}>{text}<input id={id} type="number" min={min} max={max} value={v} onChange={(e) => on(Math.min(max, Math.max(min, Number(e.target.value) || min)))} /></label>);
  const body = (() => {
    switch (chip.key) {
      case "travellers": return (<>{numInput("ed-ad", d.adults, 1, 8, (n) => upd("adults", n), "Adults")}{numInput("ed-ch", d.children, 0, 6, (n) => upd("children", n), "Children")}
        <button className="btn" type="button" onClick={() => save({ adults: d.adults, children: d.children })}>Update</button></>);
      case "dates": return (<>
        <label htmlFor="ed-dep">Leaving<input id="ed-dep" type="date" min="2027-06-01" max={lastDeparture(d.nights)} value={d.depart} onChange={(e) => upd("depart", e.target.value)} /></label>
        {numInput("ed-n", d.nights, 1, 21, (n) => upd("nights", n), "Nights")}{numInput("ed-fx", d.flex_days, 0, 5, (n) => upd("flex_days", n), "Flexible by (days)")}
        <p className="code note">The synthetic inventory runs from 1 to 30 June 2027, so for {d.nights} nights leave by {dayMonthOf(lastDeparture(d.nights))}.
          {d.depart > lastDeparture(d.nights) || d.depart < "2027-06-01" ? " These dates fall outside it." : ""}</p>
        <button className="btn" type="button" onClick={() => save({ depart: d.depart, nights: d.nights, flex_days: d.flex_days })}>Update</button></>);
      case "budget": return (<>
        <label htmlFor="ed-b">{d.budget_per_person ? "Per person (₹)" : "Total (₹)"}
          <input id="ed-b" type="number" min={20000} step={5000} value={d.budget_per_person ? Math.round(d.budget / (d.adults + d.children)) : d.budget}
            onChange={(e) => { const v = Number(e.target.value) || 0; upd("budget", d.budget_per_person ? v * (d.adults + d.children) : v); }} /></label>
        <label className="toggle"><input type="checkbox" checked={d.budget_per_person} onChange={(e) => upd("budget_per_person", e.target.checked)} />show per person</label>
        <button className="btn" type="button" onClick={() => save({ budget: d.budget, budget_per_person: d.budget_per_person })}>Update</button></>);
      case "pace": return (<div className="toggles">{(["relaxed", "moderate", "packed"] as const).map((p) => (
        <button key={p} type="button" className={`chip ${d.pace === p ? "on" : ""}`} onClick={() => save({ pace: p })}>{p === "moderate" ? "Balanced" : p[0].toUpperCase() + p.slice(1)}</button>))}</div>);
      case "hotels": return (<>
        <label htmlFor="ed-st">Hotel rating
          <select id="ed-st" value={d.min_stars} onChange={(e) => upd("min_stars", Number(e.target.value))}>{[0, 3, 4, 5].map((n) => <option key={n} value={n}>{n ? `${n}★ or better` : "Any"}</option>)}</select></label>
        {d.cities.map((c) => (
          <label key={c.code} htmlFor={`ed-a-${c.code}`}>Area in {names[c.code] ?? c.code}
            <select id={`ed-a-${c.code}`} value={d.hotel_areas[c.code] ?? "any"} onChange={(e) => upd("hotel_areas", { ...d.hotel_areas, [c.code]: e.target.value })}>
              {AREAS.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>))}
        <p className="code note">Areas are illustrative labels on synthetic hotels.</p>
        <button className="btn" type="button" onClick={() => save({ min_stars: d.min_stars, hotel_areas: d.hotel_areas })}>Update</button></>);
      case "interests": return (<><Toggle options={INTERESTS} value={d.interests} onChange={(v) => upd("interests", v)} />
        <button className="btn" type="button" onClick={() => save({ interests: d.interests })}>Update</button></>);
      case "food": return (<><Toggle options={FOODS} value={d.food} onChange={(v) => upd("food", v)} />
        <button className="btn" type="button" onClick={() => save({ food: d.food })}>Update</button></>);
      case "accessibility": return (<><Toggle options={ACCESS} value={d.accessibility} onChange={(v) => upd("accessibility", v)} />
        <button className="btn" type="button" onClick={() => save({ accessibility: d.accessibility })}>Update</button></>);
      case "cities": {
        const free = Object.keys(names).filter((c) => c !== d.origin && !d.cities.some((x) => x.code === c));
        return (<>
          <ul className="city-edit">{d.cities.map((c) => (
            <li key={c.code}>{names[c.code] ?? c.code}
              <label className="toggle"><input type="checkbox" checked={c.must} onChange={(e) => upd("cities", d.cities.map((x) => (x.code === c.code ? { ...x, must: e.target.checked } : x)))} />must visit</label>
              <button type="button" className="chip" disabled={d.cities.length === 1} onClick={() => upd("cities", d.cities.filter((x) => x.code !== c.code))}>Remove {names[c.code]}</button></li>))}
          </ul>
          <label htmlFor="ed-add">Add a city
            <select id="ed-add" value="" onChange={(e) => e.target.value && upd("cities", [...d.cities, { code: e.target.value, must: true }])}>
              <option value="">Choose…</option>{free.map((c) => <option key={c} value={c}>{names[c]}</option>)}</select></label>
          <button className="btn" type="button" onClick={() => save({ cities: d.cities })}>Update</button></>);
      }
      case "must_do": return (<><ul>{d.must_do.map((m, i) => (
        <li key={i}>{m.label || m.tag} <button type="button" className="chip" onClick={() => upd("must_do", d.must_do.filter((_, j) => j !== i))}>Remove</button></li>))}</ul>
        <button className="btn" type="button" onClick={() => save({ must_do: d.must_do })}>Update</button></>);
      case "days": return (<><ul>{[...d.light_days.map((x) => ["light", x] as const), ...d.rest_days.map((x) => ["rest", x] as const)].map(([k, x]) => (
        <li key={k + x}>{x} ({k === "light" ? "lighter" : "rest day"}) <button type="button" className="chip"
          onClick={() => (k === "light" ? upd("light_days", d.light_days.filter((y) => y !== x)) : upd("rest_days", d.rest_days.filter((y) => y !== x)))}>Remove</button></li>))}</ul>
        <button className="btn" type="button" onClick={() => save({ light_days: d.light_days, rest_days: d.rest_days })}>Update</button></>);
      default: return <p>{chip.value}</p>;
    }
  })();
  return (
    <div className="chip-editor" role="group" aria-label={`Edit ${chip.label}`}>
      <div className="editor-grid">{body}</div>
      <button type="button" className="btn btn-ghost" onClick={onClose}>Close</button>
    </div>
  );
}

export function BriefCard() {
  const s = useWorkspace();
  const [open, setOpen] = useState<string | null>(null);
  const chips: Chip[] = s.bundle?.chips ?? s.plan?.chips ?? [];
  if (!s.brief || chips.length === 0) return null;
  const assumed = chips.filter((c) => c.assumed);
  const chip = chips.find((c) => c.key === open);
  return (
    <section className="brief-card" aria-label="Trip brief">
      <header className="pane-head"><h2>Your trip brief</h2><span className="code">Edit any chip; you see the change before it applies</span></header>
      <ul className="brief-chips">{chips.map((c) => (
        <li key={c.key}>
          <button type="button" className={`brief-chip ${c.assumed ? "assumed" : ""} ${open === c.key ? "on" : ""}`} aria-expanded={open === c.key} onClick={() => setOpen(open === c.key ? null : c.key)}>
            <span className="code">{c.label}</span><b>{c.value}</b>{c.assumed && <span className="code assumed-tag">I assumed</span>}
          </button>
        </li>))}
      </ul>
      {assumed.length > 0 && <p className="code note">“I assumed” chips are my defaults, not your words: tap one to change it.</p>}
      {chip && <ChipEditor key={chip.key + JSON.stringify(s.brief)} chip={chip} brief={s.brief} onClose={() => setOpen(null)} />}
    </section>
  );
}

function OptionCardView({ c, selected, onOpen, busy }: { c: OptionCard; selected: boolean; onOpen: () => void; busy: boolean }) {
  const tone = c.label === "cheapest" ? "outline" : c.label === "best_experience" ? "rose" : "solid";
  const card = (
    <article className={`opt-card opt-${tone} ${selected ? "is-selected" : ""}`} aria-label={c.title}>
      <header><h3>{c.title}</h3><p className="opt-tag">{c.tagline}</p></header>
      <p className="opt-price"><Price value={c.total} /><span className="code"> · {inr(c.per_person)} per person</span></p>
      <p className="route-line">{c.route.map((r) => `${r.name} ${r.nights}n`).join(" → ")}</p>
      <div className="opt-photos">{c.route.map((r) => <CityPhoto key={r.city} code={r.city} name={r.name} />)}</div>
      <h4>Why this works for you</h4>
      <ul className="why">{c.why.map((w) => <li key={w.text}>{w.text}<span className="code basis"> · {w.basis.toLowerCase().includes("nasa") ? "NASA POWER" : w.basis}</span></li>)}</ul>
      <h4>What you give up</h4>
      <p className="give-up">{c.give_up.replace(/^You give up: /, "")}</p>
      {c.differs.length > 0 && <><h4>How it differs</h4><ul className="differs">{c.differs.map((d) => <li key={d}>{d}</li>)}</ul></>}
      <p className="checks"><span className="seal seal-sm" aria-hidden="true">{c.checks_passed}/{c.checks_total}</span>Every hard rule passed, checked separately</p>
      <button type="button" className="btn" disabled={busy} aria-pressed={selected} onClick={onOpen}>{selected ? "Open ✓" : "Open this trip"}</button>
    </article>
  );
  return selected && !fullMotion() ? card : selected
    ? <ElectricBorder className="opt-electric" color="#c6a15a" borderRadius={22} speed={0.8} chaos={0.6} thickness={2} theme="light">{card}</ElectricBorder>
    : card;
}

/** Rupees with Indian grouping that count up once when a plan arrives. */
function Price({ value }: { value: number }) {
  const [shown, setShown] = useState(() => priceStart(value, fullMotion()));
  useEffect(() => {
    const from = priceStart(value, fullMotion());
    if (from === value) { setShown(value); return; }
    const c = animate(from, value, {
      duration: 1.1, ease: [0.2, 0.7, 0.2, 1], onUpdate: (v) => setShown(Math.round(v / 10) * 10),
      onComplete: () => { markCounted(value); setShown(value); },
    });
    return () => { c.stop(); markCounted(value); };
  }, [value]);
  return <>{inr(shown)}</>;
}

/** The three options as a deck to deal: drag the top card away to bring the next one forward. */
function OptionDeck({ cards, selected, busy }: { cards: OptionCard[]; selected: string | null; busy: boolean }) {
  return (
    <div className="opt-deck">
      <Stack layout="deck" visible={3} spread={18} tilt={3} radius={22} frame={0} sendToBackOnClick={false}
        cards={cards.map((c) => (
          <article key={c.itinerary_id} className={`deck-card deck-${c.label}`}>
            <div className="opt-photos">{c.route.map((r) => <CityPhoto key={r.city} code={r.city} name={r.name} />)}</div>
            <div className="deck-body">
              <div className="deck-top"><h3>{c.title}</h3><span className="seal seal-sm" aria-hidden="true">{c.checks_passed}/{c.checks_total}</span></div>
              <p className="opt-price">{inr(c.total)}<span className="code"> · {inr(c.per_person)} per person</span></p>
              <p className="route-line">{c.route.map((r) => `${r.name} ${r.nights}n`).join(" → ")}</p>
              <p className="opt-tag">{c.tagline}</p>
              <button type="button" className="btn" disabled={busy} onPointerDown={(e) => e.stopPropagation()} onClick={() => void openOption(c.label)}>
                {selected === c.label ? "Open ✓" : "Open this trip"}</button>
            </div>
          </article>))} />
      <p className="code deck-hint">Drag the top card away to deal the next trip.</p>
    </div>
  );
}

export function Overview() {
  const s = useWorkspace();
  const [view, setView] = useState<"grid" | "deck">("grid");
  const root = useRef<HTMLDivElement>(null);
  const planKey = s.options.map((o) => o.itinerary.id).join();
  useLayoutEffect(() => {
    const el = root.current;
    if (!el || !fullMotion() || !planKey) return;
    const t = gsap.from(el.querySelectorAll(".opt-card"), { y: 28, opacity: 0, rotation: () => gsap.utils.random(-2, 2), duration: 0.6, stagger: 0.08, ease: "back.out(1.4)", clearProps: "all" });
    return () => { t.kill(); };
  }, [planKey]);

  const cmp = s.plan?.comparison;
  const sel = selectedOption(s);
  // A trip can be picked again while another trip's plan is loading (the newer pick wins), but not while an edit is being applied.
  const pickBusy = s.busy !== "idle" && !(s.busy === "workspace" && !s.pendingEdit);
  return (
    <div className="overview" ref={root}>
      {!s.brief && !s.plan && <SavedBookings />}
      {!s.brief && !s.plan && <Welcome busy={s.busy !== "idle"} />}
      <BriefCard />
      {s.busy === "plan" && <p className="plan-wait"><Spinner label="Building three trips…" /></p>}
      {s.plan && s.plan.status !== "ok" && (
        <section className="panel" role="status" aria-label="No valid trip">
          <header className="panel-head"><h2>No valid trip with those rules</h2><span className="code">Proven by the solver</span></header>
          <p>{s.plan.note || "No trip satisfies every hard rule."} The nearest changes, each measured:</p>
          <ul>{s.plan.relaxations.filter((r) => r.feasible).map((r) => <li key={r.label}>{r.label}{r.min_cost ? ` · the cheapest trip would then cost ${inr(r.min_cost)}` : ""}</li>)}</ul>
        </section>)}
      {cmp && (
        <>
          <section aria-label="Your options">
            <header className="pane-head"><h2>{cmp.cards.length === 1 ? "Your trip" : `${cmp.cards.length} different trips`}</h2>
              {cmp.cards.length > 1 && (
                <span className="view-toggle" role="group" aria-label="Show the options">
                  <button type="button" aria-pressed={view === "grid"} onClick={() => setView("grid")}>Side by side</button>
                  <button type="button" aria-pressed={view === "deck"} onClick={() => setView("deck")}>As a deck</button>
                </span>)}</header>
            {view === "deck" && cmp.cards.length > 1
              ? <OptionDeck cards={cmp.cards} selected={s.selected} busy={pickBusy} />
              : <div className="opt-grid">{cmp.cards.map((c) => (
                <OptionCardView key={c.itinerary_id} c={c} selected={s.selected === c.label} busy={pickBusy} onOpen={() => void openOption(c.label)} />))}</div>}
          </section>
          {cmp.cards.length > 1 && (
            <section aria-label="Side by side comparison">
              <header className="pane-head"><h2>Side by side</h2></header>
              <div className="table-wrap"><table className="cmp">
                <thead><tr><th scope="col"><span className="sr-only">Measure</span></th>{cmp.cards.map((c) => <th key={c.label} scope="col">{c.title}</th>)}</tr></thead>
                <tbody>{cmp.rows.map((r) => (
                  <tr key={r.key}><th scope="row">{r.label}</th>{r.values.map((v, i) => <td key={i} className={r.best === i ? "best" : ""}>{v}</td>)}</tr>))}</tbody>
              </table></div>
              <p className="code note">{cmp.note}</p>
            </section>)}
        </>)}
      {sel && <ProofCardView proof={sel.itinerary.proof} title={`Proof card · ${titleOf(sel.label)}`} />}
    </div>
  );
}
