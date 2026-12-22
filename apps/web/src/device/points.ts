/**
 * Point formatting by naming convention (normalized names and x_ vendor points both end in their SI unit),
 * so no device knowledge lives here: units come from the suffix, labels from i18n `points.*` when present.
 */
const SUFFIX: [RegExp, string][] = [
  [/_wh$/, "Wh"],
  [/_var$/, "var"],
  [/_w$/, "W"],
  [/_v$/, "V"],
  [/_a$/, "A"],
  [/_hz$/, "Hz"],
  [/_c$/, "°C"],
  [/_mohm$/, "MΩ"],
  [/_pct$/, "%"],
];

export function unitOf(name: string): string {
  return SUFFIX.find(([re]) => re.test(name))?.[1] ?? "";
}

export const isVendor = (name: string) => name.startsWith("x_");

/** Point names that belong to a fixed section of the screen (anything else numeric goes to "vendor"). */
export const AC_POINTS = ["ac_power_w", "ac_voltage_v", "ac_current_a", "frequency_hz", "cos_phi", "ac_reactive_power_var"];
export const THERMAL_POINTS = ["temp_inverter_c", "temp_booster_c", "temp_ambient_c", "iso_resistance_mohm"];
export const STATE_POINTS = ["state", "inverter_state", "alarm"];
export const ENERGY_POINTS = ["energy_day_wh", "energy_week_wh", "energy_month_wh", "energy_year_wh", "energy_total_wh"];

export interface DcInput {
  n: number;
  power: number | null;
  voltage: number | null;
  current: number | null;
  state: string | number | null;
}

const num = (v: unknown): number | null => (typeof v === "number" && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | null => (v === null || v === undefined || v === "" ? null : String(v));

/** dcN_* inputs present in the values, ordered by N. */
export function dcInputs(values: Record<string, unknown>): DcInput[] {
  const ns = new Set<number>();
  for (const k of Object.keys(values)) {
    const m = /^dc(\d+)_/.exec(k);
    if (m) ns.add(Number(m[1]));
  }
  return [...ns]
    .sort((a, b) => a - b)
    .map((n) => ({
      n,
      power: num(values[`dc${n}_power_w`]),
      voltage: num(values[`dc${n}_voltage_v`]),
      current: num(values[`dc${n}_current_a`]),
      state: (num(values[`dc${n}_state`]) ?? str(values[`dc${n}_state`])),
    }));
}

/** stringN voltage/current pairs with at least one non-null value. */
export function stringInputs(values: Record<string, unknown>): { n: number; voltage: number | null; current: number | null }[] {
  const ns = new Set<number>();
  for (const k of Object.keys(values)) {
    const m = /^string(\d+)_/.exec(k);
    if (m) ns.add(Number(m[1]));
  }
  return [...ns]
    .sort((a, b) => a - b)
    .map((n) => ({ n, voltage: num(values[`string${n}_voltage_v`]), current: num(values[`string${n}_current_a`]) }))
    .filter((s) => s.voltage !== null || s.current !== null);
}

const DIGITS: Record<string, number> = { V: 1, A: 2, Hz: 2, "°C": 1, "MΩ": 1, "%": 0, var: 0 };

export type Enums = Record<string, Record<string, string>>;

export function formatPoint(
  name: string,
  value: unknown,
  fmt: { si: (v: number, unit: string) => string; num: (v: number, digits: number) => string; pct?: (v: string) => string },
  enums?: Enums,
): string {
  if (value === null || value === undefined || value === "") return "—";
  const table = enums?.[name];
  if (table) return table[String(value)] ?? `? (${String(value)})`;
  if (typeof value !== "number") return String(value);
  if (/^(map_|slave_)/.test(name)) return String(value); // addresses: no thousands separator
  const unit = unitOf(name);
  if (unit === "W" || unit === "Wh") return fmt.si(value, unit);
  if (name === "cos_phi") return fmt.num(value, 3);
  const d = DIGITS[unit] ?? 2;
  if (unit === "%" && fmt.pct) return fmt.pct(fmt.num(value, d));
  return unit ? `${fmt.num(value, d)} ${unit}` : fmt.num(value, Number.isInteger(value) ? 0 : 2);
}
