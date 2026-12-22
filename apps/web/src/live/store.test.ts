import { describe, expect, it } from "vitest";
import type { LiveDevice, SiteSummary } from "../api/types";
import { aggregate, alarmTone, applyMessage, mergeSummary, siteHealth } from "./store";

const dev = (site_id: number, status: string, p: number | null, e = 100): LiveDevice => ({
  site_id,
  status,
  last_seen: null,
  ac_power_w: p,
  energy_day_wh: e,
  state: null,
  alarm: null,
  temp_inverter_c: null,
});
const summary = (o: Partial<SiteSummary> = {}): SiteSummary => ({
  site_id: 1,
  ts: "",
  power_w: 0,
  energy_today_wh: 0,
  installed_kw: 100,
  devices: 2,
  online: 2,
  offline: 0,
  unknown: 0,
  active_alarms: 0,
  gateways_up: 1,
  gateways_down: 0,
  ...o,
});

describe("live store", () => {
  it("applies snapshot then merges deltas", () => {
    let m = applyMessage(new Map(), { type: "snapshot", sites: [1], devices: { "5": dev(1, "online", 10) } });
    m = applyMessage(m, { type: "delta", ts: "", devices: { "5": { ac_power_w: 20 } } });
    expect(m.get(5)).toMatchObject({ site_id: 1, status: "online", ac_power_w: 20 });
    // delta for an unknown device without site_id is ignored; errors leave state untouched
    const same = applyMessage(m, { type: "delta", ts: "", devices: { "9": { ac_power_w: 1 } } });
    expect(same.has(9)).toBe(false);
    expect(applyMessage(m, { type: "error", message: "x" })).toBe(m);
  });

  it("aggregates per site; power counts online devices only", () => {
    const m = new Map([
      [1, dev(1, "online", 1000)],
      [2, dev(1, "offline", 500)],
      [3, dev(2, "unknown", null, 0)],
      [4, { ...dev(1, "online", 999_000), kind: "meter" }],
    ]);
    const a = aggregate(m);
    expect(a.get(1)).toEqual({ power_w: 1000, energy_today_wh: 200, devices: 2, online: 1, offline: 1 });
    expect(a.get(2)).toMatchObject({ devices: 1, online: 0, offline: 0 });
    expect(mergeSummary(summary(), a.get(1))).toMatchObject({ power_w: 1000, online: 1, offline: 1, unknown: 0 });
    expect(mergeSummary(undefined, a.get(1))).toBeUndefined();
  });

  it("derives site health", () => {
    expect(siteHealth(undefined)).toBe("unknown");
    expect(siteHealth(summary())).toBe("online");
    expect(siteHealth(summary({ offline: 1, online: 1 }))).toBe("warning");
    expect(siteHealth(summary({ gateways_down: 1 }))).toBe("warning");
    expect(siteHealth(summary({ offline: 2, online: 0 }))).toBe("offline");
    // the badge follows the worst alarm (same wording as the alarm list)
    expect(siteHealth(summary({ active_alarms: 2, worst_alarm: "critical" }))).toBe("fault");
    expect(siteHealth(summary({ active_alarms: 1, worst_alarm: "warning", offline: 1, online: 1 }))).toBe("warning");
    expect(siteHealth(summary({ active_alarms: 1, worst_alarm: "info" }))).toBe("online");
    expect(siteHealth(summary({ active_alarms: 1, worst_alarm: "critical", offline: 2, online: 0 }))).toBe("offline");
    expect(siteHealth(summary({ online: 0, unknown: 2, gateways_up: 0, gateways_down: 1 }))).toBe("offline");
    expect(alarmTone(summary({ active_alarms: 1, worst_alarm: "warning" }))).toBe("warn");
    expect(alarmTone(summary({ active_alarms: 1, worst_alarm: "critical" }))).toBe("fault");
    expect(alarmTone(summary())).toBe("default");
  });
});
