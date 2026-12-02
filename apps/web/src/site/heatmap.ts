import type { Device, LiveDevice } from "../api/types";

export interface Cell {
  id: number;
  name: string;
  label: string; // short label shown in the cell (slave id)
  status: string;
  powerW: number | null;
  /** AC power / nominal, 0..1+ ; null when unknown or not online. */
  pct: number | null;
  outlier: boolean;
}

export interface HeatRow {
  group: string;
  cells: Cell[];
}

/** Peer check: online device below this share of the site median is highlighted (D-044). */
export const OUTLIER_RATIO = 0.85;
/** Ignore peer deviation when the median is this low (dawn/dusk/clouds: noise dominates). */
export const OUTLIER_MIN_MEDIAN = 0.1;

export function median(values: number[]): number | null {
  if (values.length === 0) return null;
  const s = [...values].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2;
}

/** Rows by first tag (string/group), falling back to gateway; live values override REST status. */
export function buildHeatmap(devices: Device[], live: ReadonlyMap<number, LiveDevice>): { rows: HeatRow[]; median: number | null } {
  const cells = devices.map((d) => {
    const l = live.get(d.id);
    const status = l?.status ?? d.status;
    const powerW = l?.ac_power_w ?? null;
    const pct = status === "online" && powerW !== null && d.nominal_kw > 0 ? powerW / (d.nominal_kw * 1000) : null;
    return { device: d, cell: { id: d.id, name: d.name, label: String(d.slave_id), status, powerW, pct, outlier: false } };
  });
  const med = median(cells.map((c) => c.cell.pct).filter((p): p is number => p !== null));
  if (med !== null && med >= OUTLIER_MIN_MEDIAN) {
    for (const { cell } of cells) cell.outlier = cell.pct !== null && cell.pct < med * OUTLIER_RATIO;
  }
  const groups = new Map<string, Cell[]>();
  for (const { device, cell } of cells) {
    const g = device.tags[0] ?? device.gateway;
    groups.set(g, [...(groups.get(g) ?? []), cell]);
  }
  const rows = [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b, "tr", { numeric: true }))
    .map(([group, cs]) => ({ group, cells: cs }));
  return { rows, median: med };
}

/** Single-hue (amber) luminance ramp for power share: colour-blind safe, no grey that reads as "no data". */
const RAMP = ["#2a2f45", "#4a3f2c", "#7a5a22", "#a8761c", "#d69a1a", "#f8c64a"];

export function pctColor(pct: number): string {
  const i = Math.max(0, Math.min(RAMP.length - 1, Math.floor(pct * RAMP.length)));
  return RAMP[i]!;
}

export const RAMP_COLORS = RAMP;
