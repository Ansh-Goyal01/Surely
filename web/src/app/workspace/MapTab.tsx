import { useEffect, useMemo, useState } from "react";

import { Empty, Spinner } from "./Bits";
import { countryRings, outlinePath, type Pos, type Topology, type Window } from "./outlines";
import type { MapData } from "./types";
import { useWorkspace } from "./useWorkspace";

const W = 760;
const H = 460;
const PAD = 70;

type Pt = { x: number; y: number };

type Projection = { to: (p: { lat: number; lon: number }) => Pt; win: Window };

/** Schematic route map, drawn from real city coordinates (equirectangular, so shapes are indicative, not cartographic).
 *  `win` is the longitude/latitude window the picture covers, used to draw only the outlines that are in view. */
function project(points: { lat: number; lon: number }[]): Projection {
  const lats = points.map((p) => p.lat), lons = points.map((p) => p.lon);
  const [minLat, maxLat, minLon, maxLon] = [Math.min(...lats), Math.max(...lats), Math.min(...lons), Math.max(...lons)];
  const k = Math.cos(((minLat + maxLat) / 2) * Math.PI / 180);
  const spanX = Math.max((maxLon - minLon) * k, 0.01), spanY = Math.max(maxLat - minLat, 0.01);
  const scale = Math.min((W - 2 * PAD) / spanX, (H - 2 * PAD) / spanY);
  const offX = (W - spanX * scale) / 2, offY = (H - spanY * scale) / 2;
  const win = { minLon: minLon - offX / (k * scale), maxLon: minLon + (W - offX) / (k * scale),
    minLat: minLat - offY / scale, maxLat: minLat + (H - offY) / scale };
  return { win, to: (p) => ({ x: offX + (p.lon - minLon) * k * scale, y: H - offY - (p.lat - minLat) * scale }) };
}

let outlinesLoad: Promise<Pos[][] | null> | null = null;
/** Natural Earth country outlines, fetched once from the app's own static files (works offline); null if unavailable. */
function useOutlines(): Pos[][] | null {
  const [rings, setRings] = useState<Pos[][] | null>(null);
  useEffect(() => {
    outlinesLoad ??= fetch("/data/countries-50m.topo.json").then((r) => (r.ok ? r.json() : null))
      .then((t: Topology | null) => (t ? countryRings(t) : null)).catch(() => null);
    let live = true;
    void outlinesLoad.then((r) => { if (live) setRings(r); });
    return () => { live = false; };
  }, []);
  return rings;
}

function arc(a: Pt, b: Pt, lift = 0.22): string {
  const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
  const dx = b.x - a.x, dy = b.y - a.y;
  return `M ${a.x} ${a.y} Q ${mx - dy * lift} ${my + dx * lift} ${b.x} ${b.y}`;
}

function TripMap({ map, onCity }: { map: MapData; onCity: (c: string) => void }) {
  const dest = map.cities;
  const { to: proj, win } = useMemo(() => project(dest.length > 1 ? dest : [...dest, { ...dest[0], lat: dest[0].lat + 0.5, lon: dest[0].lon + 0.5 }]), [dest]);
  const rings = useOutlines();
  const land = useMemo(() => (rings ? outlinePath(rings, win, ([lon, lat]) => proj({ lat, lon })) : ""), [rings, win, proj]);
  const at = (code: string) => { const c = dest.find((x) => x.code === code); return c ? proj(c) : null; };
  const grid = [];
  for (let i = 1; i < 6; i++) { grid.push(<line key={"h" + i} x1={0} x2={W} y1={(H / 6) * i} y2={(H / 6) * i} />); grid.push(<line key={"v" + i} y1={0} y2={H} x1={(W / 6) * i} x2={(W / 6) * i} />); }
  const between = map.arcs.filter((a) => at(a.origin) && at(a.dest));
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Route map: ${dest.map((c) => c.name).join(", ")}`} className="trip-map">
      <defs><marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" fill="currentColor" /></marker></defs>
      <g className="grid">{grid}</g>
      {land && <path d={land} className="land" fillRule="evenodd" aria-hidden="true" />}
      {between.map((a) => <path key={a.flight_id} d={arc(at(a.origin)!, at(a.dest)!)} className="flight-arc" markerEnd="url(#arr)" />)}
      {between.map((a) => { const p = at(a.origin)!, q = at(a.dest)!; const nx = (q.y - p.y), ny = -(q.x - p.x), len = Math.hypot(nx, ny) || 1; return <text key={"l" + a.flight_id} x={(p.x + q.x) / 2 - (nx / len) * 46} y={(p.y + q.y) / 2 - (ny / len) * 46} className="arc-label code" textAnchor="middle">DAY {a.day}</text>; })}
      {dest.map((c) => { const p = proj(c); const left = p.x > W * 0.55; const dx = left ? -18 : 18; const anchor = left ? "end" : "start"; return (
        <g key={c.code} className="city-node" transform={`translate(${p.x} ${p.y})`} tabIndex={0} role="button" aria-label={`${c.name}, ${c.nights} nights. Show city detail`}
          onClick={() => onCity(c.code)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") onCity(c.code); }}>
          <circle r={9} /><text x={dx} y={-2} textAnchor={anchor} className="city-label">{c.name}</text>
          <text x={dx} y={14} textAnchor={anchor} className="code city-sub">{c.nights} NIGHTS · FROM DAY {c.first_day}</text>
        </g>); })}
    </svg>
  );
}

function CityMap({ map, code, names }: { map: MapData; code: string; names: Record<string, string> }) {
  const pins = map.pins.filter((p) => p.city === code);
  const { to: proj } = useMemo(() => project(pins.length > 1 ? pins : [...pins, ...(pins[0] ? [{ ...pins[0], lat: pins[0].lat + 0.004, lon: pins[0].lon + 0.004 }] : [])]), [pins]);
  if (!pins.length) return null;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${names[code] ?? code}: hotel and activity pins (illustrative positions)`} className="trip-map city-map">
      <rect x={0} y={0} width={W} height={H} className="city-bg" />
      {pins.map((p) => { const q = proj(p); return (
        <g key={p.id} transform={`translate(${q.x} ${q.y})`} className={`pin pin-${p.kind}`}>
          {p.kind === "hotel" ? <rect x={-9} y={-9} width={18} height={18} /> : <circle r={11} />}
          {p.kind === "activity" && <text textAnchor="middle" y={4} className="pin-n">{p.order}</text>}
          <text y={p.kind === "hotel" ? 26 : 28} textAnchor="middle" className="pin-label">{p.label}{p.day ? ` · day ${p.day}` : ""}</text>
        </g>); })}
    </svg>
  );
}

export function MapTab() {
  const s = useWorkspace();
  const [city, setCity] = useState<string | null>(null);
  if (!s.selected) return <Empty title="Open a trip to see its map">Choose one of the options on the Overview tab.</Empty>;
  if (!s.bundle) return <p className="plan-wait"><Spinner label="Drawing the map…" /></p>;
  const map = s.bundle.map;
  return (
    <div className="map-tab">
      <header className="pane-head"><h2>Map</h2><span className="code">SCHEMATIC · COUNTRY OUTLINES: NATURAL EARTH · WORKS OFFLINE</span></header>
      <TripMap map={map} onCity={setCity} />
      <p className="code note">Arrows are flights between your destinations (flights to and from {map.home.name} are not drawn). Select a city for its hotel and numbered activity pins. {map.note}</p>
      <div className="map-cities" role="group" aria-label="City detail">
        <button type="button" className={`chip ${city === null ? "on" : ""}`} onClick={() => setCity(null)}>Whole trip</button>
        {map.cities.map((c) => <button key={c.code} type="button" className={`chip ${city === c.code ? "on" : ""}`} onClick={() => setCity(c.code)}>{c.name}</button>)}
      </div>
      {city && <CityMap map={map} code={city} names={s.names} />}
      <ol className="route-list">{map.cities.map((c) => <li key={c.code}><b>{c.name}</b> <span className="code">DAY {c.first_day} · {c.nights} NIGHTS</span></li>)}</ol>
    </div>
  );
}
