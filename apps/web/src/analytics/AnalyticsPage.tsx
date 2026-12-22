import { useState } from "react";
import { useTranslation } from "react-i18next";
import { API_PREFIX } from "../api/client";
import { formatNum, pctText } from "../components/format";
import { LoadError, NoData } from "../components/LoadError";
import { useSites } from "../fleet/hooks";
import { TIME_ZONE } from "../i18n";
import { type EnergyRow, monthRange, useEnergy, usePerformance } from "./api";

const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";

function localDay(offsetDays = 0): string {
  const d = new Date(Date.now() + offsetDays * 86_400_000);
  return new Intl.DateTimeFormat("en-CA", { timeZone: TIME_ZONE }).format(d);
}

/** Monthly energy per site (daily rollup) and the peer-performance list of weak inverters. */
export function AnalyticsPage() {
  const { t, i18n } = useTranslation();
  const [month, setMonth] = useState(localDay().slice(0, 7));
  const [days, setDays] = useState(7);
  const [all, setAll] = useState(false);
  const energy = useEnergy(month);
  const sites = useSites();
  const [first, last] = monthRange(month);
  const report = (siteId: number, fmt: "pdf" | "xlsx") =>
    `${API_PREFIX}/reports/site/${siteId}?start=${first}&end=${last}&format=${fmt}&lang=${i18n.language === "en" ? "en" : "tr"}`;
  const siteId = (code: string) => sites.data?.find((s) => s.code === code)?.id;
  const perf = usePerformance(localDay(-1), days, all);
  const withPr = (energy.data?.rows ?? []).filter((r) => r.pr !== null);
  const n = (v: number | null, d = 1) => (v === null ? "–" : formatNum(v, i18n.language, d));
  const row = (r: EnergyRow, label: string, id?: number) => (
    <tr key={label} className="border-t border-border">
      <td className="p-1 font-medium">{label}</td>
      <td className="p-1 text-right">{n(r.energy_kwh / 1000, 2)}</td>
      <td className="p-1 text-right">{n(r.curtail_loss_kwh, 0)}</td>
      <td className="p-1 text-right">{n(r.curtailed_h, 1)}</td>
      <td className="p-1 text-right">{n(r.availability_pct, 1)}</td>
      <td className="p-1 text-right whitespace-nowrap">
        {n(r.pr === null ? null : r.pr * 100, 1)}
        {r.pr === null || id === undefined ? null : <span className="text-xs text-muted"> · {t("analytics.prDays", { n: r.pr_days })}</span>}
      </td>
      <td className="p-1 text-right whitespace-nowrap">
        {id === undefined ? null : (
          <>
            <a className="text-accent underline" href={report(id, "pdf")} aria-label={`${label} PDF`}>
              PDF
            </a>{" "}
            <a className="text-accent underline" href={report(id, "xlsx")} aria-label={`${label} Excel`}>
              Excel
            </a>
          </>
        )}
      </td>
    </tr>
  );
  return (
    <div className="space-y-4 text-sm">
      <h1 className="text-xl font-semibold">{t("nav.analytics")}</h1>
      <LoadError queries={[energy, perf, sites]} />
      <section aria-label={t("analytics.energy")} className="space-y-2 card p-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <h2 className="font-semibold">{t("analytics.energy")}</h2>
          <label className="flex flex-col gap-1">
            <span className="text-muted">{t("analytics.month")}</span>
            <input type="month" className={field} value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} />
          </label>
        </div>
        <p className="text-xs text-muted">{t("analytics.energyHelp")}</p>
        {energy.data && energy.data.rows.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead className="text-left text-muted">
                <tr>
                  <th className="p-1">{t("analytics.site")}</th>
                  <th className="p-1 text-right">{t("analytics.mwh")}</th>
                  <th className="p-1 text-right">{t("analytics.lossKwh")}</th>
                  <th className="p-1 text-right">{t("analytics.curtailedH")}</th>
                  <th className="p-1 text-right">{t("analytics.availability")}</th>
                  <th className="p-1 text-right">{t("analytics.pr")}</th>
                  <th className="p-1 text-right">{t("analytics.report")}</th>
                </tr>
              </thead>
              <tbody>
                {energy.data.rows.map((r) => row(r, r.site, siteId(r.site)))}
                {row(energy.data.total, t("analytics.total"))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-muted">
              {withPr.length === 0 ? t("analytics.prNone") : t("analytics.prHelp")}
              {withPr.length > 0 && withPr.length < energy.data.rows.length ? ` ${t("analytics.prPartial", { sites: withPr.map((r) => r.site).join(", ") })}` : ""}
            </p>
          </div>
        ) : energy.data ? (
          <p className="text-muted">{t("analytics.noData")}</p>
        ) : (
          <NoData query={energy} />
        )}
      </section>
      <section aria-label={t("analytics.performance")} className="space-y-2 card p-4">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <h2 className="font-semibold">{t("analytics.performance")}</h2>
          <div className="flex items-end gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-muted">{t("analytics.days")}</span>
              <select className={field} value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {[7, 14, 30].map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-1">
              <input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} />
              {t("analytics.showAll")}
            </label>
          </div>
        </div>
        <p className="text-xs text-muted">{t("analytics.perfHelp", { pct: perf.data ? Math.round(perf.data.threshold * 100) : 95 })}</p>
        {perf.data && perf.data.devices.length > 0 ? (
          <table className="w-full">
            <thead className="text-left text-muted">
              <tr>
                <th className="p-1">{t("analytics.device")}</th>
                <th className="p-1 text-right">{t("analytics.index")}</th>
                <th className="p-1 text-right">{t("analytics.daysBelow")}</th>
              </tr>
            </thead>
            <tbody>
              {perf.data.devices.map((d) => (
                <tr key={d.device} className={`border-t border-border ${d.flagged ? "text-warn" : ""}`}>
                  <td className="p-1 font-medium">
                    {d.device} <span className="text-muted">{d.site}</span>
                  </td>
                  <td className="p-1 text-right">{d.index === null ? "–" : pctText(n(d.index * 100, 1), i18n.language)}</td>
                  <td className="p-1 text-right">
                    {d.days_below}/{d.days}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : perf.data ? (
          <p className="text-muted">{t("analytics.noWeak")}</p>
        ) : (
          <NoData query={perf} />
        )}
      </section>
    </div>
  );
}
