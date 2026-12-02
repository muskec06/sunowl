import { RANGE_KINDS, type RangeKind } from "../components/time";

export interface ChartsSearch {
  site?: number;
  devices?: string; // comma separated ids
  point?: string;
  range?: RangeKind;
  date?: string; // YYYY-MM-DD (local)
}

export function parseSearch(raw: Record<string, unknown>): ChartsSearch {
  const out: ChartsSearch = {};
  const site = Number(raw.site);
  if (Number.isInteger(site) && site > 0) out.site = site;
  if (typeof raw.devices === "string" && /^\d+(,\d+)*$/.test(raw.devices)) out.devices = raw.devices;
  if (typeof raw.devices === "number") out.devices = String(raw.devices);
  if (typeof raw.point === "string" && /^[a-z0-9_]+$/.test(raw.point)) out.point = raw.point;
  if (typeof raw.range === "string" && (RANGE_KINDS as string[]).includes(raw.range)) out.range = raw.range as RangeKind;
  if (typeof raw.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(raw.date)) out.date = raw.date;
  return out;
}
