import { describe, expect, it } from "vitest";
import { rangeFor, shiftDate, zonedMidnight } from "./time";

const iso = (d: Date) => d.toISOString();

describe("calendar ranges (Europe/Istanbul)", () => {
  it("day/week/month/year", () => {
    expect(iso(rangeFor("day", "2026-06-21").from)).toBe("2026-06-20T21:00:00.000Z");
    expect(iso(rangeFor("day", "2026-06-21").to)).toBe("2026-06-21T21:00:00.000Z");
    const w = rangeFor("week", "2026-06-21"); // Sunday -> week starts Monday 15th
    expect(iso(w.from)).toBe("2026-06-14T21:00:00.000Z");
    expect(iso(w.to)).toBe("2026-06-21T21:00:00.000Z");
    expect(iso(rangeFor("month", "2026-12-15").to)).toBe("2026-12-31T21:00:00.000Z");
    expect(iso(rangeFor("year", "2026-03-01").from)).toBe("2025-12-31T21:00:00.000Z");
  });

  it("DST-aware midnight", () => {
    expect(iso(zonedMidnight(2026, 3, 29, "Europe/Berlin"))).toBe("2026-03-28T23:00:00.000Z");
    expect(iso(zonedMidnight(2026, 3, 30, "Europe/Berlin"))).toBe("2026-03-29T22:00:00.000Z");
  });

  it("shifts periods", () => {
    expect(shiftDate("day", "2026-01-01", -1)).toBe("2025-12-31");
    expect(shiftDate("week", "2026-06-21", 1)).toBe("2026-06-28");
    expect(shiftDate("month", "2026-01-31", 1)).toBe("2026-02-28");
    expect(shiftDate("year", "2028-02-29", 1)).toBe("2029-02-28");
  });
});
