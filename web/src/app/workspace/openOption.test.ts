// "Open this trip": the card is highlighted first, then the trip's day-by-day plan opens on its own.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./wsApi", () => ({ ws: { workspace: vi.fn(() => new Promise(() => {})) } }));

import { ws } from "./wsApi";
import { OPEN_DELAY_MS, _resetForTests, getState, openOption, setTab } from "./useWorkspace";
import type { PlannedOption } from "./useWorkspace";
import type { Brief } from "./types";

const option = (label: string) => ({ label, itinerary: { id: `it-${label}` }, differs: [], bookingId: null }) as unknown as PlannedOption;
const options = [option("cheapest"), option("balanced"), option("best_experience")];

describe("open this trip", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    _resetForTests({ brief: {} as Brief, options, tab: "overview" });
  });
  afterEach(() => { vi.useRealTimers(); });

  it("highlights the card at once and opens the day-by-day plan after the highlight", () => {
    void openOption("balanced");
    expect(getState().selected).toBe("balanced");
    expect(getState().tab).toBe("overview");
    expect(OPEN_DELAY_MS).toBe(1500);
    vi.advanceTimersByTime(OPEN_DELAY_MS - 1);
    expect(getState().tab).toBe("overview");
    vi.advanceTimersByTime(1);
    expect(getState().tab).toBe("day");
  });

  it("opens only the last trip picked when two are clicked during the highlight", () => {
    void openOption("cheapest");
    vi.advanceTimersByTime(500);
    void openOption("best_experience");
    vi.advanceTimersByTime(OPEN_DELAY_MS - 500);
    expect(getState().tab).toBe("overview");
    vi.advanceTimersByTime(500);
    expect(getState()).toMatchObject({ selected: "best_experience", tab: "day" });
  });

  it("does not pull the traveller away from a tab they moved to during the highlight", () => {
    void openOption("cheapest");
    setTab("map");
    vi.advanceTimersByTime(OPEN_DELAY_MS);
    expect(getState().tab).toBe("map");
  });

  it("does not open a trip from an older plan after a new trip starts", () => {
    void openOption("cheapest");
    _resetForTests({ brief: {} as Brief, options: [], tab: "overview" });
    vi.advanceTimersByTime(OPEN_DELAY_MS);
    expect(getState().tab).toBe("overview");
  });
  it("stays on the Overview after a tab change even if the traveller comes back during the highlight", () => {
    void openOption("cheapest");
    setTab("map");
    setTab("overview");
    vi.advanceTimersByTime(OPEN_DELAY_MS);
    expect(getState().tab).toBe("overview");
  });

  it("stays on the Overview when the day-by-day plan fails to load", async () => {
    vi.mocked(ws.workspace).mockRejectedValueOnce(new Error("down"));
    await openOption("cheapest");
    vi.advanceTimersByTime(OPEN_DELAY_MS);
    expect(getState().tab).toBe("overview");
    expect(getState().error).not.toBeNull();
  });

  it("keeps the plan of the last trip picked when an earlier plan arrives late", async () => {
    let first!: (b: unknown) => void;
    let second!: (b: unknown) => void;
    vi.mocked(ws.workspace)
      .mockImplementationOnce(() => new Promise((r) => { first = r; }) as never)
      .mockImplementationOnce(() => new Promise((r) => { second = r; }) as never);
    const a = openOption("cheapest");
    const b = openOption("best_experience");
    second({ id: "plan-best" });
    await b;
    first({ id: "plan-cheap" });
    await a;
    expect(getState()).toMatchObject({ selected: "best_experience", bundle: { id: "plan-best" }, busy: "idle" });
    vi.advanceTimersByTime(OPEN_DELAY_MS);
    expect(getState().tab).toBe("day");
  });

  it("stays busy until the last trip's plan arrives, even if an earlier one comes back first", async () => {
    let first!: (b: unknown) => void;
    vi.mocked(ws.workspace)
      .mockImplementationOnce(() => new Promise((r) => { first = r; }) as never)
      .mockImplementationOnce(() => new Promise(() => {}) as never);
    const a = openOption("cheapest");
    void openOption("balanced");
    first({ id: "plan-cheap" });
    await a;
    expect(getState()).toMatchObject({ selected: "balanced", bundle: null, busy: "workspace" });
  });

  it("ignores an earlier trip's failed load after another trip is picked", async () => {
    let fail1!: (e: unknown) => void;
    vi.mocked(ws.workspace)
      .mockImplementationOnce(() => new Promise((_, j) => { fail1 = j; }) as never)
      .mockImplementationOnce(() => Promise.resolve({ id: "plan-bal" }) as never);
    const a = openOption("cheapest");
    await openOption("balanced");
    fail1(new Error("down"));
    await a;
    expect(getState()).toMatchObject({ selected: "balanced", bundle: { id: "plan-bal" }, error: null });
  });
});
