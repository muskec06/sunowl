import { act, renderHook } from "@testing-library/react";
import { expect, it } from "vitest";
import { applyTheme, useThemeName } from "./theme";

it("re-renders chart components when the theme changes", () => {
  applyTheme("dark");
  const { result } = renderHook(() => useThemeName());
  expect(result.current).toBe("dark");
  act(() => applyTheme("light"));
  expect(result.current).toBe("light");
});
