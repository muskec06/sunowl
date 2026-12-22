import type { LiveDevice, SiteSummary } from "../api/types";

export type LiveMap = ReadonlyMap<number, LiveDevice>;

export type ServerMessage =
  | { type: "snapshot"; sites: number[]; devices: Record<string, LiveDevice> }
  | { type: "delta"; ts: string; devices: Record<string, Partial<LiveDevice>> }
  | { type: "error"; message: string };

/** Pure reducer: snapshot replaces, delta merges changed fields into known devices. */
export function applyMessage(prev: LiveMap, msg: ServerMessage): LiveMap {
  if (msg.type === "snapshot") {
    return new Map(Object.entries(msg.devices).map(([id, d]) => [Number(id), d]));
  }
  if (msg.type !== "delta") return prev;
  const next = new Map(prev);
  for (const [id, fields] of Object.entries(msg.devices)) {
    const old = next.get(Number(id));
    if (old) next.set(Number(id), { ...old, ...fields });
    else if (fields.site_id !== undefined) next.set(Number(id), fields as LiveDevice);
  }
  return next;
}

export interface SiteLive {
  power_w: number;
  energy_today_wh: number;
  devices: number;
  online: number;
  offline: number;
}

/** Per-site totals from live device summaries (power counts online devices only, like the API summary). */
export function aggregate(devices: LiveMap): Map<number, SiteLive> {
  const out = new Map<number, SiteLive>();
  for (const d of devices.values()) {
    if ((d.kind ?? "inverter") !== "inverter") continue; // meters/sensors are not production devices
    const s = out.get(d.site_id) ?? { power_w: 0, energy_today_wh: 0, devices: 0, online: 0, offline: 0 };
    s.devices += 1;
    if (d.status === "online") {
      s.online += 1;
      s.power_w += d.ac_power_w ?? 0;
    } else if (d.status === "offline") s.offline += 1;
    s.energy_today_wh += d.energy_day_wh ?? 0;
    out.set(d.site_id, s);
  }
  return out;
}

/** Live values win over the (periodically refreshed) REST summary. */
export function mergeSummary(summary: SiteSummary | undefined, live: SiteLive | undefined): SiteSummary | undefined {
  if (!summary || !live) return summary;
  return { ...summary, ...live, unknown: live.devices - live.online - live.offline };
}

/** Colour of an alarm count: red only for critical alarms, like the alarm list. */
export function alarmTone(s: SiteSummary | undefined): "default" | "warn" | "fault" {
  if (!s?.active_alarms || s.worst_alarm === "info") return "default";
  return s.worst_alarm === "critical" ? "fault" : "warn";
}

export type SiteHealth = "online" | "warning" | "fault" | "offline" | "unknown";

/** Site status follows the worst alarm: all offline > critical > warning alarm, some offline or gateway down > running. */
export function siteHealth(s: SiteSummary | undefined): SiteHealth {
  if (!s || s.devices === 0) return "unknown";
  // a gateway that never answered leaves its devices "unknown", not "offline": no line is still no connection
  if (s.offline === s.devices || (s.online === 0 && s.gateways_down > 0 && s.gateways_up === 0)) return "offline";
  if (s.worst_alarm === "critical") return "fault";
  if (s.worst_alarm === "warning" || s.offline > 0 || s.gateways_down > 0) return "warning";
  if (s.online === 0) return "unknown";
  return "online";
}
