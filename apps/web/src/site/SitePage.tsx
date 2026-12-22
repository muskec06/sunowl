import { Link } from "@tanstack/react-router";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { siteInMaintenance, useMaintenance } from "../alarms/maintenance";
import { ApiError } from "../api/client";
import { formatSi, formatTime } from "../components/format";
import { CurtailBadge } from "../components/CurtailBadge";
import { LoadError, NoData } from "../components/LoadError";
import { KpiCard } from "../components/KpiCard";
import { usePageTitle } from "../components/title";
import { StatusBadge } from "../components/StatusBadge";
import { startOfDay } from "../components/time";
import { useSites } from "../fleet/hooks";
import { LiveIndicator } from "../live/LiveIndicator";
import { aggregate, alarmTone, mergeSummary, siteHealth } from "../live/store";
import { useLive } from "../live/useLive";
import { GatewayPanel } from "./GatewayPanel";
import { Heatmap } from "./Heatmap";
import { OUTLIER_MIN_MEDIAN, buildHeatmap } from "./heatmap";
import { PowerChart } from "./PowerChart";
import { ReactiveCard } from "./ReactiveCard";
import { useGateways, useSiteDevices, useSiteReactive, useSiteSummary, useTodayPower } from "./hooks";

const MAX_OUTLIERS = 8;

function Panel({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="card min-w-0 p-4" aria-label={title}>
      <h2 className="mb-3 font-semibold">{title}</h2>
      {children}
    </section>
  );
}

export function SitePage({ siteId, socket }: { siteId: number; socket?: (url: string) => WebSocket }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const sites = useSites();
  const summary = useSiteSummary(siteId);
  const maint = siteInMaintenance(useMaintenance("current", siteId).data, siteId);
  const devices = useSiteDevices(siteId);
  const gateways = useGateways(siteId);
  const power = useTodayPower(siteId);
  const reactive = useSiteReactive(siteId);
  const ids = useMemo(() => [siteId], [siteId]);
  const live = useLive(ids, socket);

  const site = sites.data?.find((s) => s.id === siteId);
  const merged = mergeSummary(summary.data, aggregate(live.devices).get(siteId));
  const heat = useMemo(() => buildHeatmap(devices.data ?? [], live.devices), [devices.data, live.devices]);
  usePageTitle(site?.code);
  const outliers = heat.rows.flatMap((r) => r.cells).filter((c) => c.outlier);

  if (summary.error instanceof ApiError && summary.error.status === 404) {
    return <p role="alert">{t("site.notFound")}</p>;
  }

  return (
    <div className="space-y-6">
      <header>
        <Link to="/" className="text-sm text-muted hover:text-fg">
          {t("site.back")}
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold">
            {site?.code ?? "…"} <span className="font-normal text-muted">{site?.name}</span>
          </h1>
          <StatusBadge status={siteHealth(merged)} />
          <CurtailBadge summary={merged} />
          {live.state === "closed" ? <LiveIndicator state={live.state} /> : null}
          {maint ? (
            <span role="status" className="rounded-full border border-warn/40 bg-warn/10 px-2 py-0.5 text-xs font-medium text-warn">
              🛠 {t("maint.siteBadge", { reason: maint.reason, until: formatTime(maint.ended_at ?? maint.ends_at, lang) })}
            </span>
          ) : null}
        </div>
      </header>
      <LoadError queries={[sites, summary, devices, gateways, power, reactive]} />

      {/* 4 cards: one row; 5 (site with a meter): 3 + 2, so no card is left alone */}
      <section
        className="grid grid-cols-2 gap-3 max-lg:[&>*:last-child:nth-child(odd)]:col-span-2 lg:grid-cols-4 lg:has-[>:nth-child(5)]:grid-cols-6 lg:has-[>:nth-child(5)]:[&>*]:col-span-2 lg:has-[>:nth-child(5)]:[&>*:nth-child(n+4)]:col-span-3"
        aria-label="KPI"
      >
        <KpiCard
          label={t("overview.power")}
          value={formatSi(merged?.power_w, "W", lang)}
          hint={site && merged ? t("overview.capacity", {
            kw: formatSi(site.installed_kw * 1000, "W", lang),
            pct: site.installed_kw ? Math.round((merged.power_w / (site.installed_kw * 1000)) * 100) : 0,
          }) : undefined}
        />
        <KpiCard label={t("overview.energy")} value={formatSi(merged?.energy_today_wh, "Wh", lang)} />
        {merged?.export_w != null ? (
          <KpiCard
            label={t("overview.export")}
            value={formatSi(merged.export_w, "W", lang)}
            hint={merged.irradiance_w_m2 != null ? t("overview.irradiance", { v: Math.round(merged.irradiance_w_m2) }) : undefined}
          />
        ) : null}
        <KpiCard
          label={t("overview.devices")}
          value={merged ? `${merged.online}/${merged.devices}` : "—"}
          tone={!merged ? "default" : merged.online < merged.devices ? "warn" : "ok"}
        />
        <KpiCard
          label={t("overview.alarms")}
          value={String(merged?.active_alarms ?? "—")}
          tone={alarmTone(merged)}
        />
      </section>

      <Panel title={t("site.heatmap")}>
        {devices.data ? <Heatmap rows={heat.rows} /> : <NoData query={devices} />}
        <div className="mt-4 text-sm" aria-live="polite">
          {outliers.length === 0 ? (
            devices.data ? (
              <p className="text-muted">
                {t(heat.median !== null && heat.median >= OUTLIER_MIN_MEDIAN ? "site.noOutliers" : "site.noPeerData")}
              </p>
            ) : null
          ) : (
            <>
              <h3 className="font-medium text-fault">
                <span aria-hidden="true">▼ </span>
                {t("site.outliers")}
              </h3>
              <ul className="mt-1 space-y-0.5">
                {outliers.slice(0, MAX_OUTLIERS).map((c) => (
                  <li key={c.id}>
                    {t("site.outlierItem", {
                      name: c.name,
                      pct: Math.round((c.pct ?? 0) * 100),
                      median: Math.round((heat.median ?? 0) * 100),
                    })}
                  </li>
                ))}
                {outliers.length > MAX_OUTLIERS ? (
                  <li className="text-muted">{t("site.more", { count: outliers.length - MAX_OUTLIERS })}</li>
                ) : null}
              </ul>
            </>
          )}
        </div>
      </Panel>

      <div className="grid items-start gap-6 xl:grid-cols-2">
        <Panel title={t("site.power")}>
          {power.data ? <PowerChart data={power.data} dayStart={startOfDay()} /> : <NoData query={power} />}
        </Panel>
        <div className="min-w-0 space-y-6">
          <Panel title={t("site.gateways")}>
            {gateways.data ? <GatewayPanel gateways={gateways.data} /> : <NoData query={gateways} />}
          </Panel>
          <Panel title={t("reactive.title")}>
            {reactive.data ? (
              <ReactiveCard data={reactive.data} cosPhi={summary.data?.cos_phi} q={summary.data?.reactive_var} />
            ) : (
              <NoData query={reactive} />
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}
