// Country outlines for the schematic map, decoded from Natural Earth's countries (public domain) in the TopoJSON
// format of the `world-atlas` package (ISC licence). Pure functions: the map tab fetches the static file and draws it.
// Everything here is geometry only; no trip data is involved.

export type Pos = [number, number]; // longitude, latitude
export type Geometry = { type: "Polygon"; arcs: number[][] } | { type: "MultiPolygon"; arcs: number[][][] };
export type Topology = {
  transform: { scale: [number, number]; translate: [number, number] };
  arcs: number[][][];
  objects: { countries: { geometries: Geometry[] } };
};
export type Window = { minLon: number; maxLon: number; minLat: number; maxLat: number };

/** Delta-encoded integer arcs to absolute longitude/latitude. */
function decodeArcs(t: Topology): Pos[][] {
  const [sx, sy] = t.transform.scale, [tx, ty] = t.transform.translate;
  return t.arcs.map((arc) => {
    let x = 0, y = 0;
    return arc.map(([dx, dy]) => { x += dx; y += dy; return [x * sx + tx, y * sy + ty] as Pos; });
  });
}

/** One ring from arc references; a negative reference is the arc `~i` read backwards. */
function joinArcs(arcs: Pos[][], refs: number[]): Pos[] {
  const ring: Pos[] = [];
  refs.forEach((ref, i) => {
    const pts = ref < 0 ? [...arcs[~ref]].reverse() : arcs[ref];
    ring.push(...(i === 0 ? pts : pts.slice(1))); // the first point repeats the previous arc's last
  });
  return ring;
}

/** Every ring (outer boundaries and holes) of every country, in longitude/latitude. */
export function countryRings(t: Topology): Pos[][] {
  const arcs = decodeArcs(t);
  const rings: Pos[][] = [];
  for (const g of t.objects.countries.geometries) {
    const polygons = g.type === "Polygon" ? [g.arcs] : g.arcs;
    for (const polygon of polygons) for (const refs of polygon) rings.push(joinArcs(arcs, refs));
  }
  return rings;
}

const MIN_STEP_PX = 0.8;

/** SVG path for the rings that touch `win`; points closer than a pixel to the last drawn one are skipped. */
export function outlinePath(rings: Pos[][], win: Window, to: (p: Pos) => { x: number; y: number }): string {
  const parts: string[] = [];
  for (const ring of rings) {
    let minLon = Infinity, maxLon = -Infinity, minLat = Infinity, maxLat = -Infinity;
    for (const [lon, lat] of ring) {
      if (lon < minLon) minLon = lon;
      if (lon > maxLon) maxLon = lon;
      if (lat < minLat) minLat = lat;
      if (lat > maxLat) maxLat = lat;
    }
    if (maxLon < win.minLon || minLon > win.maxLon || maxLat < win.minLat || minLat > win.maxLat) continue;
    let last: { x: number; y: number } | null = null;
    let d = "";
    for (const p of ring) {
      const q = to(p);
      if (last && Math.hypot(q.x - last.x, q.y - last.y) < MIN_STEP_PX) continue;
      d += `${last ? "L" : "M"}${q.x.toFixed(1)} ${q.y.toFixed(1)}`;
      last = q;
    }
    if (d) parts.push(d + "Z");
  }
  return parts.join("");
}
