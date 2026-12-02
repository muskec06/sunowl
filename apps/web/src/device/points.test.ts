import { describe, expect, it } from "vitest";
import { dcInputs, formatPoint, isVendor, stringInputs, unitOf } from "./points";

const fmt = { si: (v: number, u: string) => `${v}${u}`, num: (v: number, d: number) => v.toFixed(d) };

describe("points", () => {
  it("derives units from the name suffix", () => {
    expect(unitOf("ac_power_w")).toBe("W");
    expect(unitOf("energy_day_wh")).toBe("Wh");
    expect(unitOf("ac_reactive_power_var")).toBe("var");
    expect(unitOf("x_pt100_c")).toBe("°C");
    expect(unitOf("iso_resistance_mohm")).toBe("MΩ");
    expect(unitOf("x_dynamic_power_pct")).toBe("%");
    expect(unitOf("state")).toBe("");
    expect(isVendor("x_ai1")).toBe(true);
  });

  it("formats values", () => {
    expect(formatPoint("ac_power_w", 1500, fmt)).toBe("1500W");
    expect(formatPoint("ac_voltage_v", 231.26, fmt)).toBe("231.3 V");
    expect(formatPoint("cos_phi", 0.99912, fmt)).toBe("0.999");
    expect(formatPoint("state", "Run", fmt)).toBe("Run");
    expect(formatPoint("map_size", 42, fmt)).toBe("42");
    expect(formatPoint("x", null, fmt)).toBe("—");
    expect(formatPoint("state", 6, fmt, { state: { "6": "Run" } })).toBe("Run");
    expect(formatPoint("state", 9, fmt, { state: { "6": "Run" } })).toBe("? (9)");
  });

  it("collects DC inputs and non-empty strings in order", () => {
    const v = {
      dc2_power_w: 2,
      dc10_voltage_v: 600,
      dc1_power_w: 1,
      dc1_state: 2,
      string1_voltage_v: 500,
      string2_voltage_v: null,
      string2_current_a: null,
      string10_current_a: 3.2,
    };
    expect(dcInputs(v).map((d) => d.n)).toEqual([1, 2, 10]);
    expect(dcInputs(v)[0]).toEqual({ n: 1, power: 1, voltage: null, current: null, state: 2 });
    expect(stringInputs(v)).toEqual([
      { n: 1, voltage: 500, current: null },
      { n: 10, voltage: null, current: 3.2 },
    ]);
  });
});
