import { describe, expect, it } from "vitest";

import type { Itinerary } from "../api";
import { boardRows, statusLabel } from "./Board";

const itn = {
  stays: [
    { hotel_id: "H-ROM-3", city: "ROM", check_in: "2027-06-12", check_out: "2027-06-15" },
    { hotel_id: "H-PAR-3", city: "PAR", check_in: "2027-06-10", check_out: "2027-06-12" },
  ],
} as unknown as Itinerary;

describe("departure board rows", () => {
  it("are in date order with city names and nights", () => {
    const rows = boardRows(itn, { ROM: "Rome", PAR: "Paris" });
    expect(rows.map((r) => [r.date, r.city, r.nights])).toEqual([["10 JUN", "Paris", "2"], ["12 JUN", "Rome", "3"]]);
  });

  it("show the booking's real status, so a quote never reads as booked", () => {
    expect(boardRows(itn, {}, new Set(), new Set(), statusLabel("quoted")).map((r) => r.status)).toEqual(["QUOTED", "QUOTED"]);
    expect(statusLabel("held")).toBe("HELD");
    expect(statusLabel("confirmed")).toBe("BOOKED");
  });

  it("mark kept and rerouted stays after a repair", () => {
    const rows = boardRows(itn, {}, new Set(["H-PAR-3"]), new Set(["H-ROM-3"]), "BOOKED");
    expect(rows.map((r) => r.status)).toEqual(["KEPT ✓", "REROUTED"]);
  });
});
