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

/** UTC instant of local midnight in `tz` for the day containing `now` (DST-safe: offset taken at midnight). */
export function startOfDay(now: Date = new Date(), tz: string = TIME_ZONE): Date {
  const p = parts(now, tz);
  const wall = Date.UTC(p.year!, p.month! - 1, p.day!);
  const guess = wall - tzOffset(now, tz);
  return new Date(wall - tzOffset(new Date(guess), tz));
}
