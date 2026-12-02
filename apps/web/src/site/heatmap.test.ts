import { describe, expect, it } from "vitest";
import type { Device, LiveDevice } from "../api/types";
import { startOfDay } from "../components/time";
import { buildHeatmap, median, pctColor } from "./heatmap";

const dev = (id: number, tag: string | null, status = "unknown"): Device => ({
  id,
  site_id: 1,
  gateway: "GW1",
  name: `INV${id}`,
  slave_id: id,
  profile: "p",
  tags: tag ? [tag] : [],
  nominal_kw: 10,
  enabled: true,
  status,
  last_seen: null,
});
const live = (status: string, p: number | null): LiveDevice => ({
  site_id: 1,
  status,
  last_seen: null,
  ac_power_w: p,
  energy_day_wh: 0,
  state: null,
  alarm: null,
  temp_inverter_c: null,
});

describe("heatmap", () => {
  it("median", () => {
    expect(median([])).toBeNull();
    expect(median([3, 1, 2])).toBe(2);
    expect(median([4, 1, 2, 3])).toBe(2.5);
  });

  it("groups by first tag (numeric order) or gateway and flags peers below 85% of the median", () => {
    const devices = [dev(1, "S2"), dev(2, "S10"), dev(3, "S2"), dev(4, null), dev(5, "S2")];
    const m = new Map([
      [1, live("online", 8000)],
      [2, live("online", 8000)],
      [3, live("online", 6000)], // 60% vs median 80% -> outlier
      [4, live("offline", null)],
      [5, live("online", 7000)], // 70% >= 68% -> fine
    ]);
    const { rows, median: med } = buildHeatmap(devices, m);
    expect(rows.map((r) => r.group)).toEqual(["GW1", "S2", "S10"]);
    expect(med).toBe(0.75);
    const cells = rows.flatMap((r) => r.cells);
    expect(cells.filter((c) => c.outlier).map((c) => c.id)).toEqual([3]);
    expect(cells.find((c) => c.id === 4)).toMatchObject({ status: "offline", pct: null, outlier: false });
  });

  it("ignores deviation at low light and falls back to REST status without live data", () => {
    const devices = [dev(1, "A", "online"), dev(2, "A"), dev(3, "A")];
    const m = new Map([
      [2, live("online", 500)],
      [3, live("online", 100)],
    ]);
    const { rows } = buildHeatmap(devices, m);
    const cells = rows[0]!.cells;
    expect(cells.some((c) => c.outlier)).toBe(false); // median 3% < 10%
    expect(cells[0]).toMatchObject({ status: "online", pct: null });
  });

  it("colour ramp clamps", () => {
    expect(pctColor(-1)).toBe(pctColor(0));
    expect(pctColor(1.4)).toBe(pctColor(0.99));
    expect(pctColor(0)).not.toBe(pctColor(0.99));
  });

  it("start of the Istanbul day", () => {
    expect(startOfDay(new Date("2026-06-21T02:00:00Z")).toISOString()).toBe("2026-06-20T21:00:00.000Z");
    expect(startOfDay(new Date("2026-06-20T22:30:00Z")).toISOString()).toBe("2026-06-20T21:00:00.000Z");
    expect(startOfDay(new Date("2026-06-20T20:59:59Z")).toISOString()).toBe("2026-06-19T21:00:00.000Z");
    expect(startOfDay(new Date("2026-03-29T12:00:00Z"), "Europe/Berlin").toISOString()).toBe("2026-03-28T23:00:00.000Z");
  });
});
