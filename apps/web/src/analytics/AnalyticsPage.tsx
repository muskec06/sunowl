import { useState } from "react";
import { useTranslation } from "react-i18next";
import { formatNum } from "../components/format";
import { TIME_ZONE } from "../i18n";
import { type EnergyRow, useEnergy, usePerformance } from "./api";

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
  const perf = usePerformance(localDay(-1), days, all);
  const n = (v: number | null, d = 1) => (v === null ? "–" : formatNum(v, i18n.language, d));
  const row = (r: EnergyRow, label: string) => (
    <tr key={label} className="border-t border-border">
      <td className="p-1 font-medium">{label}</td>
      <td className="p-1 text-right">{n(r.energy_kwh / 1000, 2)}</td>
      <td className="p-1 text-right">{n(r.curtail_loss_kwh, 0)}</td>
      <td className="p-1 text-right">{n(r.curtailed_h, 1)}</td>
      <td className="p-1 text-right">{n(r.availability_pct, 1)}</td>
    </tr>
  );
  return (
    <div className="space-y-4 p-4 text-sm">
      <section aria-label={t("analytics.energy")} className="space-y-2 rounded-xl border border-border bg-surface p-2">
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
                </tr>
              </thead>
              <tbody>
                {energy.data.rows.map((r) => row(r, r.site))}
                {row(energy.data.total, t("analytics.total"))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-muted">{energy.isPending ? t("common.loading") : t("analytics.noData")}</p>
        )}
      </section>
      <section aria-label={t("analytics.performance")} className="space-y-2 rounded-xl border border-border bg-surface p-2">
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
                  <td className="p-1 text-right">{d.index === null ? "–" : `%${n(d.index * 100, 1)}`}</td>
                  <td className="p-1 text-right">
                    {d.days_below}/{d.days}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <p className="text-muted">{perf.isPending ? t("common.loading") : t("analytics.noWeak")}</p>
        )}
      </section>
    </div>
  );
}
