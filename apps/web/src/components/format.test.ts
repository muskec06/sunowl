import { describe, expect, it } from "vitest";
import { pctText } from "./format";

describe("pctText", () => {
  it("puts the percent sign by language", () => {
    expect(pctText(60, "tr")).toBe("%60");
    expect(pctText("12,5", "tr-TR")).toBe("%12,5");
    expect(pctText(60, "en")).toBe("60%");
  });
});
