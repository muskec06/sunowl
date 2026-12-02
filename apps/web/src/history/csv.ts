import type { Series } from "./types";

const esc = (s: string) => (/[",\n;]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s);

/**
 * Wide CSV: one row per timestamp (union of all series), one column per series. Timestamps in UTC ISO
 * plus a local (Europe/Istanbul) column; numbers with '.' decimals so spreadsheets parse them in any locale.
 */
export function toCsv(series: Series[], localTime: (iso: string) => string): string {
  const times = [...new Set(series.flatMap((s) => s.points.map(([t]) => t)))].sort();
  const maps = series.map((s) => new Map(s.points));
  const header = ["ts_utc", "ts_local", ...series.map((s) => `${s.name} ${s.point}${s.unit ? ` (${s.unit})` : ""}`)];
  const rows = times.map((t) => [
    new Date(t).toISOString(),
    localTime(t),
    ...maps.map((m) => {
      const v = m.get(t);
      return v === null || v === undefined ? "" : String(v);
    }),
  ]);
  return [header, ...rows].map((r) => r.map(esc).join(",")).join("\n") + "\n";
}

export function downloadText(filename: string, text: string, type = "text/csv;charset=utf-8"): void {
  const url = URL.createObjectURL(new Blob(["﻿", text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
