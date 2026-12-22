import { useSyncExternalStore } from "react";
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
  listeners.forEach((f) => f());
}

const listeners = new Set<() => void>();
const subscribe = (f: () => void) => {
  listeners.add(f);
  return () => {
    listeners.delete(f);
  };
};

/** Current theme name; re-renders on change. Charts need it: canvas colours are read once per option. */
export function useThemeName(): string {
  return useSyncExternalStore(subscribe, () => document.documentElement.dataset.theme ?? "dark");
}
