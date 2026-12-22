import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import type { SiteAlarmCount } from "../alarms/api";
import type { Site, SiteSummary } from "../api/types";
import { CurtailBadge } from "../components/CurtailBadge";
import { formatSi } from "../components/format";
import { StatusBadge } from "../components/StatusBadge";
import { alarmTone, siteHealth } from "../live/store";

const ALARM_CLS = { default: "", warn: "font-semibold text-warn", fault: "font-semibold text-fault" } as const;

export function SiteCard({
  site,
  summary,
  alarms,
}: {
  site: Site;
  summary: SiteSummary | undefined;
  alarms?: SiteAlarmCount;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const installedW = site.installed_kw * 1000;
  const pct = summary && installedW > 0 ? Math.min(100, (summary.power_w / installedW) * 100) : 0;
  return (
    <Link
      to="/sites/$siteId"
      params={{ siteId: String(site.id) }}
      className="card block p-4 transition duration-200 hover:-translate-y-0.5 hover:border-accent/60 hover:shadow-[0_12px_32px_-16px_rgba(247,162,27,0.45)] focus-visible:border-accent"
      aria-label={`${site.code} ${site.name}`}
    >
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="font-semibold">{site.code}</p>
          <p className="text-xs text-muted">{site.name}</p>
        </div>
        <StatusBadge status={siteHealth(summary)} />
      </div>
      <p className="tabular mt-3 text-2xl font-semibold">
        {formatSi(summary?.power_w, "W", lang, 1)}
        <span className="text-sm font-normal whitespace-nowrap text-muted"> / {formatSi(installedW, "W", lang, 1)}</span>
      </p>
      {summary?.curtailed ? (
        <p className="mt-1">
          <CurtailBadge summary={summary} />
        </p>
      ) : null}
      <div
        className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2"
        role="meter"
        aria-label={t("overview.power")}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(pct)}
      >
        <div className="h-full rounded-full bg-gradient-to-r from-accent to-accent-2" style={{ width: `${pct}%` }} />
      </div>
      <dl className="tabular mt-3 grid grid-cols-2 gap-x-2 gap-y-1 text-sm">
        <dt className="text-muted">{t("overview.energy")}</dt>
        <dd className="text-right">{formatSi(summary?.energy_today_wh, "Wh", lang, 1)}</dd>
        <dt className="text-muted">{t("overview.devices")}</dt>
        <dd className="text-right">
          {summary ? t("overview.online", { online: summary.online, total: summary.devices }) : "—"}
        </dd>
        <dt className="text-muted">{t("overview.alarms")}</dt>
        <dd className={`text-right ${ALARM_CLS[alarmTone(summary)]}`}>
          {summary?.active_alarms ?? "—"}
          {alarms?.critical ? <span className="ml-1 text-xs">({t("alarms.critical", { n: alarms.critical })})</span> : null}
        </dd>
        {summary && summary.gateways_down > 0 ? (
          <dd className="col-span-2 text-warn">
            {t("overview.gateways", { up: summary.gateways_up, total: summary.gateways_up + summary.gateways_down })}
          </dd>
        ) : null}
      </dl>
    </Link>
  );
}
