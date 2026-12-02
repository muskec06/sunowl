/** String grid (Faz 7/03b): same thresholds as the alarm engine (AlarmPolicy.string_*). */
export const STRING_MIN_A = 1.0;
export const STRING_LOW_PCT = 75;
export const STRING_OPEN_PCT = 10;
export const STRING_SEEN_A = 0.5;

export type StringLevel = "ok" | "low" | "open" | "idle";

export interface StringCell {
  name: string;
  current: number | null;
  pct: number | null; // of the MPPT median
  level: StringLevel;
}

export interface MpptRow {
  mppt: string;
  median: number | null;
  cells: StringCell[];
}

function median(xs: number[]): number | null {
  if (!xs.length) return null;
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2;
}

/**
 * MPPT rows from the latest values. Strings carrying current set the median; a string at ~0 A is "open" only
 * when an open-string alarm is active (otherwise it may be an unused input: "idle").
 */
export function stringGrid(values: Record<string, unknown>, map: Record<string, string>, openAlarms: Set<string>): MpptRow[] {
  const rows = new Map<string, StringCell[]>();
  for (const [name, point] of Object.entries(map).sort(([a], [b]) => a.localeCompare(b, undefined, { numeric: true }))) {
    const v = values[point];
    const current = typeof v === "number" && Number.isFinite(v) ? v : null;
    const mppt = /^\d+/.exec(name)?.[0] ?? name.slice(0, 1);
    rows.set(mppt, [...(rows.get(mppt) ?? []), { name, current, pct: null, level: "idle" }]);
  }
  return [...rows.entries()].map(([mppt, cells]) => {
    const med = median(cells.flatMap((c) => (c.current !== null && c.current >= STRING_SEEN_A ? [c.current] : [])));
    for (const c of cells) {
      if (med !== null && c.current !== null) c.pct = (c.current / med) * 100;
      if (openAlarms.has(c.name)) c.level = "open";
      else if (c.current === null || c.current < STRING_SEEN_A || med === null || med < STRING_MIN_A) c.level = "idle";
      else if (c.pct !== null && c.pct < STRING_LOW_PCT) c.level = c.pct < STRING_OPEN_PCT ? "open" : "low";
      else c.level = "ok";
    }
    return { mppt, median: med, cells };
  });
}

/** Active string alarms of a device ("string_open:1B" / "string_low:2C" codes, not cleared). */
export function openStringAlarms(events: { code: string | null; cleared_at: string | null }[]): Set<string> {
  return new Set(
    events.flatMap((e) => (e.code?.startsWith("string_open:") && !e.cleared_at ? [e.code.slice("string_open:".length)] : [])),
  );
}
