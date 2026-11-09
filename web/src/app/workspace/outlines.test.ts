import { describe, expect, it } from "vitest";

import { countryRings, outlinePath, type Topology } from "./outlines";

// A tiny topology in the format of Natural Earth's world-atlas file: arcs are delta-encoded integers scaled by
// `transform`, and a negative index means "this arc, backwards".
//   arc 0: (10,40) (10,42) (12,42) (12,40)      arc 1: (12,40) (12,42)
const topo: Topology = {
  transform: { scale: [1, 1], translate: [10, 40] },
  arcs: [
    [[0, 0], [0, 2], [2, 0], [0, -2]],
    [[2, 0], [0, 2]],
  ],
  objects: { countries: { geometries: [
    { type: "Polygon", arcs: [[0, 1]] },
    { type: "MultiPolygon", arcs: [[[0, -2]]] },
  ] } },
};

const keys = (ring: [number, number][]) => ring.map((p) => p.join(","));

describe("country outlines from Natural Earth TopoJSON", () => {
  it("decodes delta-encoded arcs into absolute longitude and latitude", () => {
    const rings = countryRings(topo);
    expect(rings.length).toBe(2);
    expect(keys(rings[0]).slice(0, 4)).toEqual(["10,40", "10,42", "12,42", "12,40"]);
  });

  it("joins arcs without repeating the shared point, forwards and backwards", () => {
    const [forward, backward] = countryRings(topo);
    expect(keys(forward)).toEqual(["10,40", "10,42", "12,42", "12,40", "12,42"]);
    expect(keys(backward)).toEqual(["10,40", "10,42", "12,42", "12,40", "12,40"]);
  });

  it("draws only rings that touch the visible window", () => {
    const rings = countryRings(topo);
    const to = (p: [number, number]) => ({ x: (p[0] - 9) * 100, y: (43 - p[1]) * 100 });
    expect(outlinePath(rings, { minLon: 9, maxLon: 13, minLat: 39, maxLat: 43 }, to)).toMatch(/^M/);
    expect(outlinePath(rings, { minLon: 100, maxLon: 101, minLat: -10, maxLat: -9 }, to)).toBe("");
  });

  it("thins points closer than a pixel apart", () => {
    const dense: [number, number][] = Array.from({ length: 200 }, (_, i) => [10 + i * 0.0001, 40]);
    const d = outlinePath([dense], { minLon: 9, maxLon: 13, minLat: 39, maxLat: 43 }, (p) => ({ x: (p[0] - 9) * 100, y: (43 - p[1]) * 100 }));
    expect((d.match(/L/g) ?? []).length).toBeLessThan(20);
  });
});
