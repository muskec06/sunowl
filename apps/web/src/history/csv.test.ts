import { describe, expect, it } from "vitest";
import { toCsv } from "./csv";

describe("toCsv", () => {
  it("joins series on the union of timestamps", () => {
    const csv = toCsv(
      [
        { device_id: 1, name: "INV1", point: "ac_power_w", unit: "W", bucket: "5m", points: [["2026-06-21T07:00:00Z", 1.5], ["2026-06-21T07:05:00Z", null]] },
        { device_id: 2, name: 'INV,"2"', point: "ac_power_w", unit: "W", bucket: "5m", points: [["2026-06-21T07:05:00Z", 2]] },
      ],
      (t) => `L${t.slice(11, 16)}`,
    );
    expect(csv.split("\n")).toEqual([
      'ts_utc,ts_local,INV1 ac_power_w (W),"INV,""2"" ac_power_w (W)"',
      "2026-06-21T07:00:00.000Z,L07:00,1.5,",
      "2026-06-21T07:05:00.000Z,L07:05,,2",
      "",
    ]);
  });
});
