import { useEffect, useState } from "react";

import { Empty, SourceChip, Spinner, dayMonth } from "./Bits";
import type { PackItem } from "./types";
import { getSaved, setPacked, useSavedBookings } from "../../bookingStore";
import { selectedOption, useWorkspace } from "./useWorkspace";

/** Ticks last for this visit; for a trip that has been held or booked they are kept with the saved booking. */
function PackingList({ items, bookingId }: { items: PackItem[]; bookingId: string | null }) {
  const [done, setDone] = useState<string[]>(() => getSaved(bookingId)?.packed ?? []);
  // ticks made while it was still a quote are saved too, the moment it is held
  const isSaved = useSavedBookings().some((x) => x.id === bookingId);
  useEffect(() => { if (bookingId && isSaved) setPacked(bookingId, done); }, [done, bookingId, isSaved]);
  return (
    <ul className="packing">{items.map((p) => (
      <li key={p.item}>
        <label className={`pack ${done.includes(p.item) ? "done" : ""}`}>
          <input type="checkbox" checked={done.includes(p.item)} onChange={() => setDone(done.includes(p.item) ? done.filter((x) => x !== p.item) : [...done, p.item])} />
          <span className="pack-text"><b>{p.item}</b><small>{p.reason}</small></span>
        </label>
        {p.source && <div className="pack-src"><SourceChip source={p.source} /></div>}
      </li>))}
    </ul>
  );
}

export function ByGoTab() {
  const s = useWorkspace();
  if (!s.selected) return <Empty title="Open a trip for its “no Googling” pack">Visa, weather, packing, money, safety and more, each with its source.</Empty>;
  if (!s.bundle) return <p className="plan-wait"><Spinner label="Gathering the facts…" /></p>;
  const b = s.bundle.bygo;
  const bookingId = selectedOption(s)?.bookingId ?? null;
  return (
    <div className="bygo-tab">
      <header className="pane-head"><h2>Before you go</h2><span className="code">Every fact has a source and a date · rules change: confirm official sites</span></header>
      <p className="note-box">{b.passport_note}</p>
      {b.countries.map((c) => (
        <section key={c.code} className="country" aria-label={c.name}>
          <h3>{c.name} <span className="code">{c.cities.join(" · ")}</span></h3>
          {!c.covered && <p className="note-box">{c.note}</p>}
          {c.sections.map((sec) => (
            <details key={sec.key} open={sec.key === "entry_visa"}>
              <summary><b>{sec.title}</b> <span className="code">{sec.items.length}</span></summary>
              <ul className="facts">{sec.items.map((f) => (
                <li key={f.title + f.scope}><b>{f.title}</b><p>{f.text}</p><SourceChip source={f.source} /></li>))}</ul>
            </details>))}
        </section>))}
      {b.weather.length > 0 && (
        <section aria-label="Weather"><h3>Weather on your dates <SourceChip source={b.weather_source} label="NASA POWER" /></h3>
          <div className="table-wrap"><table className="cmp"><thead><tr><th scope="col">City</th><th scope="col">Dates</th><th scope="col">Usual high / low</th><th scope="col">Rainy days</th></tr></thead>
            <tbody>{b.weather.map((w) => <tr key={w.city}><th scope="row">{w.name}</th><td>{w.nights}</td><td>{Math.round(w.high_c)}° / {Math.round(w.low_c)}°C</td><td>{w.rainy_days_pct}%</td></tr>)}</tbody></table></div>
          <p className="code note">What is usual (2015 to 2024 averages for a grid cell near the city), not a forecast.</p></section>)}
      <section aria-label="Packing list"><h3>What to pack</h3><PackingList key={bookingId ?? "none"} items={b.packing} bookingId={bookingId} /></section>
      {b.closures.length > 0 && (
        <section aria-label="Closures and holidays"><h3>Closures and holidays on your dates</h3>
          <ul className="facts">{b.closures.map((c) => <li key={c.date + c.name}><b>{dayMonth(c.date)}: {c.name} ({c.country})</b><p>{c.note}</p><SourceChip source={c.source} label="Nager.Date" /></li>)}</ul></section>)}
      {b.phrases.length > 0 && (
        <section aria-label="Phrases"><h3>Useful phrases</h3>
          <div className="phrases">{b.phrases.map((p) => (
            <details key={p.country}><summary><b>{p.language}</b> ({p.country})</summary>
              <ul>{p.phrases.map((x) => <li key={x.english}><span>{x.english}</span> <b>{x.local}</b></li>)}</ul>
              <SourceChip source={{ name: p.source_name, url: p.source_url, licence: p.licence }} /></details>))}</div></section>)}
      <details className="assume-box"><summary className="code">All sources used ({b.sources.length})</summary>
        <ul>{b.sources.map((x) => <li key={x.url}><SourceChip source={x} /> <span className="code">{x.licence}</span></li>)}</ul></details>
    </div>
  );
}
