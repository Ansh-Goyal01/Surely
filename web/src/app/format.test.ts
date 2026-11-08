import { describe, expect, it } from "vitest";

import { humanDate, humanLabel } from "./format";

describe("item labels read like a ticket, not like an API", () => {
  it("formats a flight", () => {
    expect(humanLabel("DEL>ROM 2027-06-10T12:35:00")).toBe("DEL → ROM · 10 Jun, 12:35");
  });
  it("formats a stay", () => {
    expect(humanLabel("H-PAR-3 2027-06-17 to 2027-06-19")).toBe("H-PAR-3 · 17 Jun → 19 Jun");
  });
  it("leaves plain text alone", () => {
    expect(humanLabel("arrival transfer PAR")).toBe("arrival transfer PAR");
  });
  it("formats a cancellation date", () => {
    expect(humanDate("2027-06-03")).toBe("3 Jun");
  });
});
