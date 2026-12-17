// "Open this trip": the card is highlighted first, then the trip's day-by-day plan opens on its own.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("./wsApi", () => ({ ws: { workspace: vi.fn(() => new Promise(() => {})) } }));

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
    expect(OPEN_DELAY_MS).toBeGreaterThanOrEqual(1000);
    expect(OPEN_DELAY_MS).toBeLessThanOrEqual(2000);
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
});
