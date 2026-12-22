export type Role = "viewer" | "operator" | "admin";

export interface User {
  id: number;
  org_id: string;
  email: string;
  name: string;
  role: Role;
  totp_enabled?: boolean;
  /** The org requires 2FA for this role and it is not set up yet: only the setup flow works. */
  active?: boolean;
  mfa_setup_required?: boolean;
  /** Signed in with a temporary password: only the settings page works until it is replaced. */
  password_change_required?: boolean;
}

export interface MfaChallenge {
  mfa_required: true;
  mfa_token: string;
}

export interface OrgInfo {
  id: string;
  name: string;
  active: boolean;
  require_2fa: boolean;
  sites: { used: number; max: number | null };
  devices: { used: number; max: number | null };
  users: { used: number; max: number | null };
}

export interface Site {
  id: number;
  code: string;
  name: string;
  tz: string;
  installed_kw: number;
  curtail_mode: string;
  locked_gateways?: string[]; // write-locked lines (D-090): commands are refused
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
  worst_alarm?: string | null; // critical | warning | info
  curtailed?: number; // inverters under an active limit below 100 %
  curtail_min_pct?: number | null;
  curtail_max_pct?: number | null;
  gateways_up: number;
  gateways_down: number;
  export_w?: number | null; // grid meter, positive = export
  irradiance_w_m2?: number | null;
  reactive_var?: number | null; // grid meter Q, capacitive > 0
  cos_phi?: number | null;
}

/** Device summary pushed over /ws (snapshot: all fields; delta: only changed ones). */
export interface LiveDevice {
  site_id: number;
  kind?: string; // inverter | meter | weather (Faz 8/05)
  status: string;
  last_seen: string | null;
  ac_power_w: number | null;
  energy_day_wh: number | null;
  state: string | null;
  alarm: string | null;
  temp_inverter_c: number | null;
}

export interface Device {
  id: number;
  site_id: number;
  gateway: string;
  name: string;
  slave_id: number;
  profile: string;
  tags: string[];
  nominal_kw: number;
  enabled: boolean;
  status: string;
  last_seen: string | null;
  last_values?: Record<string, unknown> | null;
  static_info?: Record<string, unknown> | null;
}

export interface GatewayHealth {
  gateway_id: number;
  code: string;
  connected: boolean | null;
  ts: string | null;
  p50_ms: number | null;
  p95_ms: number | null;
  error_rate: number | null;
  fast_round_s: number | null;
  last_ok_at: string | null;
  devices_online: number;
  devices_offline: number;
  devices_unknown: number;
}

export interface SitePower {
  site_id: number;
  bucket: string;
  unit: string;
  points: [string, number | null][];
  reactive?: [string, number | null][]; // grid meter Q (var)
}

export type ReactiveStatus = "ok" | "near" | "over" | "insufficient" | "no_data";

export interface ReactiveKind {
  varh: number;
  pct: number | null;
  limit_pct: number;
  status: ReactiveStatus;
}

export interface SiteReactive {
  site_id: number;
  month: string; // YYYY-MM
  days: number;
  import_wh: number;
  ind: ReactiveKind;
  cap: ReactiveKind;
}

export interface Setpoint {
  device_id: number;
  target_pct: number | null;
  target_status: string | null;
  target_at: string | null;
  actual_pct: number | null;
  actual_at: string | null;
}

export interface EventItem {
  id: number;
  ts: string;
  site_id: number | null;
  device_id: number | null;
  kind: string;
  severity: string;
  code: string | null;
  message: string;
  cleared_at: string | null;
}

export interface EventPage {
  items: EventItem[];
  next_before_id: number | null;
}
