import { describe, expect, it } from "vitest";
import { openStringAlarms, stringGrid } from "./strings";

const MAP = { "1A": "s1", "1B": "s2", "1C": "s3", "1E": "s5", "2A": "s6", "2B": "s7" };

describe("stringGrid", () => {
  it("rates strings against the MPPT median", () => {
    const rows = stringGrid({ s1: 8, s2: 5, s3: 8.2, s5: 0, s6: 0.3, s7: 0.2 }, MAP, new Set());
    expect(rows.map((r) => r.mppt)).toEqual(["1", "2"]);
    const one = Object.fromEntries(rows[0]!.cells.map((c) => [c.name, c.level]));
    expect(one).toEqual({ "1A": "ok", "1B": "low", "1C": "ok", "1E": "idle" });
    expect(rows[0]!.median).toBe(8);
    expect(rows[1]!.cells.map((c) => c.level)).toEqual(["idle", "idle"]); // low sun
  });

  it("marks a 0 A string open only with an active alarm", () => {
    const events = [
      { code: "string_open:1B", cleared_at: null },
      { code: "string_open:1C", cleared_at: "2026-06-21T10:00:00Z" },
      { code: "underperf", cleared_at: null },
    ];
    const open = openStringAlarms(events);
    expect([...open]).toEqual(["1B"]);
    const rows = stringGrid({ s1: 8, s2: 0, s3: 0, s5: 0 }, MAP, open);
    expect(rows[0]!.cells.map((c) => c.level)).toEqual(["ok", "open", "idle", "idle"]);
  });

  it("groups multi-digit MPPTs in numeric order", () => {
    const map = { "2A": "a", "10A": "b", "10B": "c", "1A": "d" };
    const rows = stringGrid({ a: 5, b: 5, c: 5, d: 5 }, map, new Set());
    expect(rows.map((r) => r.mppt)).toEqual(["1", "2", "10"]);
    expect(rows[2]!.cells.map((c) => c.name)).toEqual(["10A", "10B"]);
  });
});
