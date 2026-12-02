import { TIME_ZONE } from "../i18n";

function parts(at: Date, tz: string): Record<string, number> {
  const fmt = new Intl.DateTimeFormat("en-US", {
    timeZone: tz,
    hourCycle: "h23",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
  return Object.fromEntries(fmt.formatToParts(at).map((p) => [p.type, Number(p.value)]));
}

/** Offset of `tz` from UTC at instant `at`, in ms. */
function tzOffset(at: Date, tz: string): number {
  const p = parts(at, tz);
  const asUtc = Date.UTC(p.year!, p.month! - 1, p.day!, p.hour!, p.minute!, p.second!);
  return asUtc - Math.floor(at.getTime() / 1000) * 1000;
}

/** UTC instant of local midnight y-m-d (m: 1..12, overflow allowed) in `tz`; DST-safe. */
export function zonedMidnight(y: number, m: number, d: number, tz: string = TIME_ZONE): Date {
  const wall = Date.UTC(y, m - 1, d);
  const guess = wall - tzOffset(new Date(wall), tz);
  return new Date(wall - tzOffset(new Date(guess), tz));
}

/** Local calendar date (y, m 1..12, d) of an instant in `tz`. */
export function localDate(at: Date, tz: string = TIME_ZONE): { y: number; m: number; d: number } {
  const p = parts(at, tz);
  return { y: p.year!, m: p.month!, d: p.day! };
}

/** UTC instant of local midnight in `tz` for the day containing `now`. */
export function startOfDay(now: Date = new Date(), tz: string = TIME_ZONE): Date {
  const { y, m, d } = localDate(now, tz);
  return zonedMidnight(y, m, d, tz);
}

export type RangeKind = "day" | "week" | "month" | "year";
export const RANGE_KINDS: RangeKind[] = ["day", "week", "month", "year"];

/** ISO date "YYYY-MM-DD" of a calendar date. */
export function isoDate(y: number, m: number, d: number): string {
  const dt = new Date(Date.UTC(y, m - 1, d));
  return dt.toISOString().slice(0, 10);
}

function parseIso(date: string): { y: number; m: number; d: number } {
  const [y, m, d] = date.split("-").map(Number);
  return { y: y!, m: m!, d: d! };
}

/** Calendar period containing `date` (weeks start Monday), as UTC instants of local midnights. */
export function rangeFor(kind: RangeKind, date: string, tz: string = TIME_ZONE): { from: Date; to: Date } {
  const { y, m, d } = parseIso(date);
  switch (kind) {
    case "day":
      return { from: zonedMidnight(y, m, d, tz), to: zonedMidnight(y, m, d + 1, tz) };
    case "week": {
      const dow = (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7; // Monday = 0
      return { from: zonedMidnight(y, m, d - dow, tz), to: zonedMidnight(y, m, d - dow + 7, tz) };
    }
    case "month":
      return { from: zonedMidnight(y, m, 1, tz), to: zonedMidnight(y, m + 1, 1, tz) };
    case "year":
      return { from: zonedMidnight(y, 1, 1, tz), to: zonedMidnight(y + 1, 1, 1, tz) };
  }
}

/** Move `date` by one period. */
export function shiftDate(kind: RangeKind, date: string, step: 1 | -1): string {
  const { y, m, d } = parseIso(date);
  if (kind === "day") return isoDate(y, m, d + step);
  if (kind === "week") return isoDate(y, m, d + 7 * step);
  if (kind === "month") return isoDate(y, m + step, Math.min(d, 28));
  return isoDate(y + step, m, Math.min(d, 28));
}
