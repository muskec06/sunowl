import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

export interface EnergyRow {
  period: string;
  site: string;
  device: string | null;
  energy_kwh: number;
  curtail_loss_kwh: number;
  curtailed_h: number;
  availability_pct: number | null;
  /** Performance ratio (0..1); null without an irradiance sensor. */
  pr: number | null;
  /** Site-days behind ``pr``. */
  pr_days: number;
}

export interface EnergyReport {
  start: string;
  end: string;
  group: string;
  rows: EnergyRow[];
  total: EnergyRow;
}

export interface DevicePerf {
  site: string;
  device: string;
  index: number | null; // relative to the device's own baseline when it has one
  baseline: number | null;
  days: number;
  days_below: number;
  flagged: boolean;
  daily: { day: string; index: number }[];
}

export interface PerfReport {
  start: string;
  end: string;
  threshold: number;
  devices: DevicePerf[];
}

/** "2026-04" -> ["2026-04-01", "2026-04-30"] */
export function monthRange(month: string): [string, string] {
  const [y, m] = month.split("-").map(Number) as [number, number];
  const last = new Date(Date.UTC(y, m, 0)).getUTCDate();
  return [`${month}-01`, `${month}-${String(last).padStart(2, "0")}`];
}

export function useEnergy(month: string) {
  const [start, end] = monthRange(month);
  return useQuery({
    queryKey: ["energy", month],
    queryFn: () => api<EnergyReport>(`/analytics/energy?start=${start}&end=${end}&group=total`),
  });
}

export function usePerformance(end: string, days: number, all: boolean) {
  return useQuery({
    queryKey: ["performance", end, days, all],
    queryFn: () => api<PerfReport>(`/analytics/performance?end=${end}&days=${days}&flagged_only=${!all}`),
  });
}
