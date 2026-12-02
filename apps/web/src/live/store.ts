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

export type SiteHealth = "online" | "warning" | "fault" | "offline" | "unknown";

/** Card status: alarms > all offline > some offline/gateway down > running. */
export function siteHealth(s: SiteSummary | undefined): SiteHealth {
  if (!s || s.devices === 0) return "unknown";
  if (s.active_alarms > 0) return "fault";
  if (s.offline === s.devices) return "offline";
  if (s.offline > 0 || s.gateways_down > 0) return "warning";
  if (s.online === 0) return "unknown";
  return "online";
}
