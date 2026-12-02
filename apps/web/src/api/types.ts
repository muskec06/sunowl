export type Role = "viewer" | "operator" | "admin";

export interface User {
  id: number;
  org_id: string;
  email: string;
  name: string;
  role: Role;
}

export interface Site {
  id: number;
  code: string;
  name: string;
  tz: string;
  installed_kw: number;
  curtail_mode: string;
}

export interface SiteSummary {
  site_id: number;
  ts: string;
  power_w: number;
  energy_today_wh: number;
  installed_kw: number;
  devices: number;
  online: number;
  offline: number;
  unknown: number;
  active_alarms: number;
  gateways_up: number;
  gateways_down: number;
}

/** Device summary pushed over /ws (snapshot: all fields; delta: only changed ones). */
export interface LiveDevice {
  site_id: number;
  status: string;
  last_seen: string | null;
  ac_power_w: number | null;
  energy_day_wh: number | null;
  state: string | null;
  alarm: string | null;
  temp_inverter_c: number | null;
}
