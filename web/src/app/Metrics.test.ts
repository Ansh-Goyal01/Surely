import { describe, expect, it } from "vitest";

import { targetVerdict } from "./Metrics";

describe("targetVerdict says what the report shows, never a fixed claim", () => {
  it("is met only when the slowest requests also meet it", () => {
    expect(targetVerdict({ median: 0.8, p95: 0.95 }, 1)).toBe("met");
  });
  it("separates the median from the tail", () => {
    expect(targetVerdict({ median: 1.89, p95: 9.72 }, 2)).toBe("met at the median, not at p95");
  });
  it("is not met when even the median misses", () => {
    expect(targetVerdict({ median: 1.075, p95: 1.8 }, 1)).toBe("not met");
  });
});
