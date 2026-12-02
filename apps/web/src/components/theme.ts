import { storage } from "../storage";

export type Theme = "dark" | "light";

export function initialTheme(): Theme {
  const saved = storage.get("sunowl.theme");
  if (saved === "dark" || saved === "light") return saved;
  return typeof matchMedia === "function" && matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  storage.set("sunowl.theme", theme);
}
