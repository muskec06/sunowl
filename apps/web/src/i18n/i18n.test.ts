import { describe, expect, it } from "vitest";
import en from "./en.json";
import tr from "./tr.json";
import { LANG_NAMES, LANGS } from "./index";

function keys(o: object, prefix = ""): string[] {
  return Object.entries(o).flatMap(([k, v]) =>
    v && typeof v === "object" ? keys(v as object, `${prefix}${k}.`) : [`${prefix}${k}`],
  );
}

describe("translations", () => {
  it("every language has exactly the same keys", () => {
    expect(keys(en).sort()).toEqual(keys(tr).sort());
  });
  it("every language has a native name", () => {
    expect(LANGS.every((l) => LANG_NAMES[l])).toBe(true);
  });
});
