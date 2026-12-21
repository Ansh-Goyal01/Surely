import { beforeEach, describe, expect, it } from "vitest";

import { inr } from "./Bits";
import { guardHeadline, markCounted, priceStart, resetCounted } from "./priceCount";

describe("an option card's price", () => {
  beforeEach(() => resetCounted());
  it("counts up the first time with motion on", () => {
    expect(priceStart(345820, true)).toBe(Math.round(345820 * 0.86));
  });
  it("shows the exact total once it has counted, so an opened card matches the comparison table", () => {
    markCounted(345820);
    expect(priceStart(345820, true)).toBe(345820);
  });
  it("never animates with reduced motion", () => {
    expect(priceStart(345820, false)).toBe(345820);
  });
});

describe("money and alerts read plainly", () => {
  it("puts the minus sign before the rupee sign", () => {
    expect(inr(-23750)).toBe("−₹23,750");
    expect(inr(400000)).toBe("₹4,00,000");
  });
  it("names the closed city and counts the items in words", () => {
    expect(guardHeadline("ROM closed 14 Jun-16 Jun breaks 6 booked item(s)", { ROM: "Rome" }))
      .toBe("Rome closed 14 Jun to 16 Jun · 6 booked items affected");
    expect(guardHeadline("hotel overbooked: H-FLR-2 breaks 1 booked item(s)", {}))
      .toBe("Hotel overbooked: H-FLR-2 · 1 booked item affected");
  });
});
