import { describe, expect, it } from "vitest";

import { along, boardDate, daysBetween, inr, inrCompact, shortDate } from "./format";

describe("watch formatting", () => {
  it("groups rupees the Indian way", () => {
    expect(inr(235490)).toBe("₹2,35,490");
    expect(inr(12345678)).toBe("₹1,23,45,678");
    expect(inr(999)).toBe("₹999");
    expect(inr(-6170)).toBe("−₹6,170");
    expect(inr(undefined)).toBe("—");
  });
  it("compacts large amounts", () => {
    expect(inrCompact(3800760)).toBe("₹38.0L");
    expect(inrCompact(29000000)).toBe("₹2.90Cr");
    expect(inrCompact(45200)).toBe("₹45,200");
  });
  it("prints simulated dates", () => {
    expect(boardDate("2026-12-15T09:00:00")).toBe("15 DEC 2026");
    expect(shortDate("2027-06-04")).toBe("4 Jun");
  });
  it("places dates on the trip line", () => {
    expect(daysBetween("2026-12-15", "2027-01-14")).toBe(30);
    expect(along("2027-01-01", "2027-01-11", "2027-01-06")).toBe(0.5);
    expect(along("2027-01-01", "2027-01-11", "2028-01-01")).toBe(1);
  });
});
