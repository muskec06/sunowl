import { TIME_ZONE, locale } from "../i18n";

const UNITS: Record<string, [number, string][]> = {
  W: [
    [1e9, "GW"],
    [1e6, "MW"],
    [1e3, "kW"],
    [1, "W"],
  ],
  Wh: [
    [1e9, "GWh"],
    [1e6, "MWh"],
    [1e3, "kWh"],
    [1, "Wh"],
  ],
  var: [
    [1e6, "Mvar"],
    [1e3, "kvar"],
    [1, "var"],
  ],
  varh: [
    [1e6, "Mvarh"],
    [1e3, "kvarh"],
    [1, "varh"],
  ],
};

/** Format an SI value with an auto-scaled prefix: 1234567 W -> "1,23 MW" (tr). `fixed` keeps trailing zeros (table columns). */
export function formatSi(value: number | null | undefined, unit: string, lang: string, digits = 2, fixed = false): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  const scales = UNITS[unit];
  let div = 1;
  let label = unit;
  if (scales) {
    const hit = scales.find(([d]) => Math.abs(value) >= d) ?? scales[scales.length - 1]!;
    [div, label] = hit;
  }
  const n = new Intl.NumberFormat(locale(lang), {
    maximumFractionDigits: digits,
    minimumFractionDigits: fixed ? digits : 0,
  }).format(value / div);
  return `${n} ${label}`;
}

/** Timestamp shown in Europe/Istanbul regardless of the browser's zone. */
export function formatTime(iso: string | null | undefined, lang: string): string {
  if (!iso) return "—";
  return new Intl.DateTimeFormat(locale(lang), {
    timeZone: TIME_ZONE,
    dateStyle: "short",
    timeStyle: "medium",
  }).format(new Date(iso));
}

export function formatNum(value: number | null | undefined, lang: string, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(locale(lang), { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(value);
}

/** Percent sign placement by language: "%60" in Turkish, "60%" otherwise. */
export function pctText(value: string | number, lang: string): string {
  return lang.startsWith("tr") ? `%${value}` : `${value}%`;
}
