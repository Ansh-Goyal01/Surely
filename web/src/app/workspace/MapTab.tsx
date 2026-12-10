import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { useEffect, useRef, useState } from "react";

import { Empty, Spinner } from "./Bits";
import { countryRings, type Topology } from "./outlines";
import type { MapData } from "./types";
import { useWorkspace } from "./useWorkspace";

/* The trip on a real map: keyless street tiles (Esri, then OpenStreetMap) over Natural Earth country outlines. The
   outlines come from the app's own files and stay visible offline; the street tiles need the internet. City
   positions are real, named attractions are at their real locations, hotels are illustrative (synthetic inventory). */

// Street maps that need no API key, tried in order: if one cannot be reached from this network (no tile loads,
// several fail), the next takes over; if none can, the Natural Earth outlines below still show the trip.
// CARTO's basemaps now answer "API key required", so they are not used.
const PROVIDERS: { url: string; attribution: string; maxZoom: number }[] = [
  { url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}", maxZoom: 19,
    attribution: 'Tiles &copy; <a href="https://www.esri.com">Esri</a> (HERE, Garmin, OpenStreetMap contributors and others) · outlines: Natural Earth' },
  { url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png", maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors · outlines: Natural Earth' },
];

type LatLon = { lat: number; lon: number };

let outlinesLoad: Promise<L.LatLngExpression[][] | null> | null = null;
function loadOutlines(): Promise<L.LatLngExpression[][] | null> {
  outlinesLoad ??= fetch("/data/countries-50m.topo.json").then((r) => (r.ok ? r.json() : null))
    .then((t: Topology | null) => (t ? countryRings(t).map((ring) => ring.map(([lon, lat]) => [lat, lon] as L.LatLngTuple)) : null))
    .catch(() => null);
  return outlinesLoad;
}

/** A gentle great-circle-looking arc between two places, as a polyline (Leaflet draws straight segments). */
function arc(a: LatLon, b: LatLon, lift = 0.18, steps = 32): L.LatLngTuple[] {
  const mx = (a.lat + b.lat) / 2, my = (a.lon + b.lon) / 2;
  const dx = b.lat - a.lat, dy = b.lon - a.lon;
  const cx = mx + dy * lift, cy = my - dx * lift;
  const out: L.LatLngTuple[] = [];
  for (let i = 0; i <= steps; i++) {
    const t = i / steps, u = 1 - t;
    out.push([u * u * a.lat + 2 * u * t * cx + t * t * b.lat, u * u * a.lon + 2 * u * t * cy + t * t * b.lon]);
  }
  return out;
}

const esc = (s: string) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]!);

function TripLeaflet({ map, city, onCity }: { map: MapData; city: string | null; onCity: (c: string | null) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const lmap = useRef<L.Map | null>(null);
  const layer = useRef<L.LayerGroup | null>(null);
  const [offline, setOffline] = useState(false);

  // the map itself, once
  useEffect(() => {
    if (!box.current) return;
    const m = L.map(box.current, { zoomControl: true, scrollWheelZoom: false, worldCopyJump: true, preferCanvas: true, attributionControl: true });
    m.attributionControl.setPrefix(false);
    m.createPane("outlines").style.zIndex = "150"; // under the street tiles, which cover it when they load
    const useProvider = (i: number) => {
      const p = PROVIDERS[i];
      const tiles = L.tileLayer(p.url, { maxZoom: p.maxZoom, attribution: p.attribution, className: "lm-tiles" });
      let loaded = 0, failed = 0;
      tiles.on("tileload", () => { loaded++; setOffline(false); });
      tiles.on("tileerror", () => {
        failed++;
        if (failed < 4 || loaded > 0) return;
        tiles.off(); m.removeLayer(tiles);
        if (i + 1 < PROVIDERS.length) useProvider(i + 1); else setOffline(true);
      });
      tiles.addTo(m);
    };
    useProvider(0);
    let alive = true; // React may mount twice in development: never draw on a removed map
    void loadOutlines().then((rings) => {
      if (!rings || !alive) return;
      L.polygon(rings, { pane: "outlines", color: "#7d8f86", weight: 0.8, fillColor: "#efe9da", fillOpacity: 1, interactive: false, smoothFactor: 1.2 }).addTo(m);
    });
    layer.current = L.layerGroup().addTo(m);
    lmap.current = m;
    return () => { alive = false; m.remove(); lmap.current = null; };
  }, []);

  // what is drawn: the whole trip, or one city's hotel and activities
  useEffect(() => {
    const m = lmap.current, g = layer.current;
    if (!m || !g) return;
    g.clearLayers();
    const byCode = new Map(map.cities.map((c) => [c.code, c]));
    const at = (code: string): LatLon | null => byCode.get(code) ?? (code === map.home.code ? map.home : null);

    if (city === null) {
      for (const a of map.arcs) {
        const p = at(a.origin), q = at(a.dest);
        if (!p || !q) continue;
        const home = a.origin === map.home.code || a.dest === map.home.code;
        L.polyline(arc(p, q), { color: home ? "#7d8f86" : "#9c7633", weight: home ? 1.6 : 2.6, dashArray: home ? "4 6" : undefined, interactive: false }).addTo(g);
      }
      L.marker([map.home.lat, map.home.lon], { icon: L.divIcon({ className: "lm-home", html: "<span></span>", iconSize: [12, 12] }), keyboard: false })
        .bindTooltip(`${esc(map.home.name)} · home`, { permanent: true, direction: "right", offset: [8, 0], className: "lm-tip lm-tip-quiet" }).addTo(g);
      map.cities.forEach((c, i) => {
        L.marker([c.lat, c.lon], { icon: L.divIcon({ className: "lm-city", html: `<span>${i + 1}</span>`, iconSize: [28, 28] }), title: `${c.name}: show its hotel and activities` })
          .bindTooltip(`<b>${esc(c.name)}</b> ${c.nights} nights · from day ${c.first_day}`, { permanent: true, direction: "right", offset: [14, 0], className: "lm-tip" })
          .on("click", () => onCity(c.code)).addTo(g);
      });
      const pts = map.cities.map((c) => [c.lat, c.lon] as L.LatLngTuple);
      if (pts.length === 1) m.setView(pts[0], 8);
      else m.fitBounds(L.latLngBounds(pts), { padding: [70, 70], maxZoom: 8 });
      return;
    }

    const pins = map.pins.filter((p) => p.city === city);
    for (const p of pins) {
      const real = p.kind === "hotel" ? false : !!p.real;
      const icon = p.kind === "hotel"
        ? L.divIcon({ className: "lm-hotel", html: "<span>H</span>", iconSize: [24, 24] })
        : L.divIcon({ className: `lm-act ${real ? "" : "lm-approx"}`, html: `<span>${p.order}</span>`, iconSize: [26, 26] });
      const label = p.kind === "hotel" ? `${esc(p.label)} <i>hotel · approximate position</i>`
        : `${esc(p.label)} <i>day ${p.day}${real ? "" : " · approximate position"}</i>`;
      L.marker([p.lat, p.lon], { icon, keyboard: false }).bindTooltip(label, { permanent: true, direction: "auto", offset: [12, 0], className: "lm-tip" }).addTo(g);
    }
    const pts = pins.map((p) => [p.lat, p.lon] as L.LatLngTuple);
    const c = byCode.get(city);
    if (pts.length > 1) m.fitBounds(L.latLngBounds(pts), { padding: [60, 60], maxZoom: 15 });
    else if (c) m.setView([c.lat, c.lon], 12);
  }, [map, city, onCity]);

  return (
    <div className="lm-wrap">
      <div ref={box} className="lm" role="region" aria-label={city ? `Map of ${map.cities.find((c) => c.code === city)?.name ?? city}` : `Route map: ${map.cities.map((c) => c.name).join(", ")}`} />
      {offline && <p className="lm-offline code">The street map could not load on this network: showing country outlines only.</p>}
    </div>
  );
}

export function MapTab() {
  const s = useWorkspace();
  const [city, setCity] = useState<string | null>(null);
  if (!s.selected) return <Empty title="Open a trip to see its map">Choose one of the options on the Overview tab.</Empty>;
  if (!s.bundle) return <p className="plan-wait"><Spinner label="Drawing the map…" /></p>;
  const map = s.bundle.map;
  const shown = city && map.cities.some((c) => c.code === city) ? city : null;
  return (
    <div className="map-tab">
      <header className="pane-head"><h2>Map</h2><span className="code">Esri · OpenStreetMap · Natural Earth</span></header>
      <div className="map-cities" role="group" aria-label="What the map shows">
        <button type="button" className={`chip ${shown === null ? "on" : ""}`} onClick={() => setCity(null)}>Whole trip</button>
        {map.cities.map((c) => <button key={c.code} type="button" className={`chip ${shown === c.code ? "on" : ""}`} onClick={() => setCity(c.code)}>{c.name}</button>)}
      </div>
      <TripLeaflet map={map} city={shown} onCity={setCity} />
      <p className="code note">{shown === null
        ? `Gold arcs are flights between your destinations; dashed lines are the flights to and from ${map.home.name}. Select a city for its hotel and day-by-day activities.`
        : "Numbered pins are your activities in order; a dashed ring means the position is approximate."} {map.note}</p>
      <ol className="route-list">{map.cities.map((c) => <li key={c.code}><b>{c.name}</b> <span className="code">day {c.first_day} · {c.nights} nights</span></li>)}</ol>
    </div>
  );
}
