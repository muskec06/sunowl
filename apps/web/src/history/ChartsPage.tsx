import { useQueries, useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { Device } from "../api/types";
import { EChart, token } from "../charts/EChart";
import { formatNum, formatSi, formatTime } from "../components/format";
import { RANGE_KINDS, type RangeKind, localDate, isoDate, rangeFor, shiftDate } from "../components/time";
import { unitOf } from "../device/points";
import { useSites } from "../fleet/hooks";
import { TIME_ZONE, locale } from "../i18n";
import { downloadText, toCsv } from "./csv";
import type { Series, SeriesResponse } from "./types";

export const POINTS = [
  "ac_power_w",
  "energy_day_wh",
  "dc1_power_w",
  "dc2_power_w",
  "ac_voltage_v",
  "frequency_hz",
  "temp_inverter_c",
  "iso_resistance_mohm",
] as const;
export const MAX_DEVICES = 8;
// Okabe-Ito, colour-blind safe series colours.
const SERIES_COLORS = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#999999"];

export interface ChartsSearch {
  site?: number;
  devices?: string; // comma separated ids
  point?: string;
  range?: RangeKind;
  date?: string; // YYYY-MM-DD (local)
}

export function parseSearch(raw: Record<string, unknown>): ChartsSearch {
  const out: ChartsSearch = {};
  const site = Number(raw.site);
  if (Number.isInteger(site) && site > 0) out.site = site;
  if (typeof raw.devices === "string" && /^\d+(,\d+)*$/.test(raw.devices)) out.devices = raw.devices;
  if (typeof raw.devices === "number") out.devices = String(raw.devices);
  if (typeof raw.point === "string" && /^[a-z0-9_]+$/.test(raw.point)) out.point = raw.point;
  if (typeof raw.range === "string" && (RANGE_KINDS as string[]).includes(raw.range)) out.range = raw.range as RangeKind;
  if (typeof raw.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(raw.date)) out.date = raw.date;
  return out;
}

function today(): string {
  const { y, m, d } = localDate(new Date());
  return isoDate(y, m, d);
}

export function ChartsPage({ search, onChange }: { search: ChartsSearch; onChange: (s: ChartsSearch) => void }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const sites = useSites();
  const siteId = search.site ?? sites.data?.[0]?.id;
  const point = search.point ?? "ac_power_w";
  const range = search.range ?? "day";
  const date = search.date ?? today();
  const selected = useMemo(() => (search.devices ? search.devices.split(",").map(Number) : []), [search.devices]);
  const set = (patch: Partial<ChartsSearch>) => onChange({ ...search, site: siteId, ...patch });

  const devices = useQuery({
    queryKey: ["site-devices", siteId],
    queryFn: () => api<Device[]>(`/sites/${siteId}/devices`),
    enabled: siteId !== undefined,
    staleTime: 5 * 60_000,
  });
  const ids = selected.length ? selected : devices.data?.[0] ? [devices.data[0].id] : [];
  const { from, to } = rangeFor(range, date);
  const end = new Date(Math.min(to.getTime(), Date.now() + 60_000));
  const queries = useQueries({
    queries: ids.map((id) => ({
      queryKey: ["series", id, point, from.toISOString(), to.toISOString()],
      queryFn: () => {
        const q = new URLSearchParams({ point, from: from.toISOString(), to: (end > from ? end : to).toISOString() });
        return api<SeriesResponse>(`/devices/${id}/series?${q}`);
      },
      staleTime: 30_000,
    })),
  });
  const names = new Map((devices.data ?? []).map((d) => [d.id, d.name]));
  const series: Series[] = queries.flatMap((q, i) =>
    q.data ? [{ ...q.data, name: names.get(ids[i]!) ?? `#${ids[i]}` }] : [],
  );
  const error = queries.find((q) => q.error)?.error;
  const unit = unitOf(point);
  const fmtVal = (v: number) => (unit === "W" || unit === "Wh" ? formatSi(v, unit, lang) : `${formatNum(v, lang, 2)} ${unit}`);

  const muted = token("--muted", "#94a3b8");
  const tf = new Intl.DateTimeFormat(locale(lang), {
    timeZone: TIME_ZONE,
    ...(range === "day" ? { hour: "2-digit", minute: "2-digit" } : { day: "2-digit", month: "2-digit" }),
  } as const);
  const option = {
      animation: false,
      color: SERIES_COLORS,
      legend: { top: 0, textStyle: { color: muted } },
      grid: { left: 72, right: 16, top: 36, bottom: 56 },
      tooltip: { trigger: "axis", valueFormatter: (v: number) => (v === null ? "—" : fmtVal(v)) },
      dataZoom: [{ type: "inside" }, { type: "slider", height: 18, bottom: 8 }],
      xAxis: {
        type: "time",
        min: from.getTime(),
        max: to.getTime(),
        axisLabel: { color: muted, formatter: (v: number) => tf.format(new Date(v)) },
      },
      yAxis: {
        type: "value",
        scale: unit !== "W" && unit !== "Wh",
        axisLabel: { color: muted, formatter: fmtVal },
        splitLine: { lineStyle: { color: token("--border", "#26324d") } },
      },
      series: series.map((s) => ({
        type: "line",
        name: s.name,
        showSymbol: s.points.length < 3,
        connectNulls: false,
        data: s.points.map(([ts, v]) => [Date.parse(ts), v]),
      })),
  };

  const toggle = (id: number) => {
    const cur = new Set(ids);
    if (cur.has(id)) cur.delete(id);
    else if (cur.size < MAX_DEVICES) cur.add(id);
    set({ devices: [...cur].sort((a, b) => a - b).join(",") || undefined });
  };
  const csv = () =>
    downloadText(
      `sunowl_${point}_${range}_${date}.csv`,
      toCsv(series, (iso) => formatTime(iso, "en")),
    );
  const bucket = series[0]?.bucket;

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("history.title")}</h1>
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("history.site")}</span>
          <select
            className="rounded-lg border border-border bg-surface-2 px-2 py-1.5"
            value={siteId ?? ""}
            onChange={(e) => onChange({ ...search, site: Number(e.target.value), devices: undefined })}
          >
            {(sites.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.code}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("history.point")}</span>
          <select
            className="rounded-lg border border-border bg-surface-2 px-2 py-1.5"
            value={point}
            onChange={(e) => set({ point: e.target.value })}
          >
            {POINTS.map((p) => (
              <option key={p} value={p}>
                {t(`points.${p}`)}
              </option>
            ))}
          </select>
        </label>
        <div className="flex flex-col gap-1">
          <span className="text-muted">{t("history.range")}</span>
          <div role="radiogroup" aria-label={t("history.range")} className="flex overflow-hidden rounded-lg border border-border">
            {RANGE_KINDS.map((k) => (
              <button
                key={k}
                type="button"
                role="radio"
                aria-checked={range === k}
                onClick={() => set({ range: k })}
                className={`px-3 py-1.5 ${range === k ? "bg-accent text-bg" : "bg-surface-2 text-muted"}`}
              >
                {t(`history.${k}`)}
              </button>
            ))}
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button type="button" aria-label={t("history.prev")} className="rounded-lg border border-border px-2 py-1.5" onClick={() => set({ date: shiftDate(range, date, -1) })}>
            ‹
          </button>
          <input
            type="date"
            aria-label={t("history.range")}
            className="rounded-lg border border-border bg-surface-2 px-2 py-1"
            value={date}
            onChange={(e) => e.target.value && set({ date: e.target.value })}
          />
          <button type="button" aria-label={t("history.next")} className="rounded-lg border border-border px-2 py-1.5" onClick={() => set({ date: shiftDate(range, date, 1) })}>
            ›
          </button>
          <button type="button" className="rounded-lg border border-border px-2 py-1.5" onClick={() => set({ date: undefined })}>
            {t("history.today")}
          </button>
        </div>
        <button
          type="button"
          className="ml-auto rounded-lg border border-accent px-3 py-1.5 text-accent disabled:opacity-50"
          onClick={csv}
          disabled={series.length === 0}
        >
          {t("history.csv")}
        </button>
      </div>

      <section className="rounded-xl border border-border bg-surface p-4">
        {error ? (
          <p role="alert" className="text-fault">
            {t("history.error", { message: error.message })}
          </p>
        ) : (
          <EChart option={option} height={360} label={t("history.chart")} />
        )}
        {bucket ? (
          <p className="mt-2 text-xs text-muted">
            {t("history.bucket")}: {t(`history.${bucket}`)}
          </p>
        ) : null}
      </section>

      <fieldset className="rounded-xl border border-border bg-surface p-4">
        <legend className="px-1 text-sm text-muted">{t("history.devices", { max: MAX_DEVICES })}</legend>
        <div className="flex flex-wrap gap-2">
          {(devices.data ?? []).map((d) => (
            <label key={d.id} className="flex items-center gap-1 rounded-md bg-surface-2 px-2 py-1 text-sm">
              <input type="checkbox" checked={ids.includes(d.id)} onChange={() => toggle(d.id)} />
              {d.name}
            </label>
          ))}
        </div>
      </fieldset>
    </div>
  );
}
