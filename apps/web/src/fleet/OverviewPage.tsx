import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { SiteSummary } from "../api/types";
import { formatSi } from "../components/format";
import { KpiCard } from "../components/KpiCard";
import { aggregate, mergeSummary } from "../live/store";
import { type LiveState, useLive } from "../live/useLive";
import { useAlarmSummary } from "../alarms/api";
import { SiteCard } from "./SiteCard";
import { useSiteSummaries, useSites } from "./hooks";
import { icons } from "../brand/icons";

function LiveIndicator({ state }: { state: LiveState }) {
  const { t } = useTranslation();
  const cls = state === "live" ? "text-ok" : state === "closed" ? "text-warn" : "text-muted";
  return (
    <span className={`text-sm ${cls}`} role="status">
      <span aria-hidden="true">{state === "live" ? "● " : "○ "}</span>
      {t(`overview.${state}`)}
    </span>
  );
}

export function OverviewPage({ socket }: { socket?: (url: string) => WebSocket }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const sites = useSites();
  const ids = useMemo(() => (sites.data ?? []).map((s) => s.id), [sites.data]);
  const summaries = useSiteSummaries(ids);
  const alarmCounts = new Map((useAlarmSummary().data ?? []).map((a) => [a.site_id, a]));
  const live = useLive(ids, socket);
  const perSite = useMemo(() => aggregate(live.devices), [live.devices]);

  const merged: (SiteSummary | undefined)[] = ids.map((id, i) => mergeSummary(summaries[i]?.data, perSite.get(id)));
  const known = merged.filter((s): s is SiteSummary => s !== undefined);
  const sum = (f: (s: SiteSummary) => number) => known.reduce((a, s) => a + f(s), 0);
  const installedW = (sites.data ?? []).reduce((a, s) => a + s.installed_kw * 1000, 0);
  const power = sum((s) => s.power_w);
  const devices = sum((s) => s.devices);
  const alarms = sum((s) => s.active_alarms);

  if (sites.isError)
    return (
      <p role="alert" className="text-fault">
        {t("overview.error")}
      </p>
    );
  if (sites.isPending) return <p className="text-muted">{t("common.loading")}</p>;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight md:text-3xl">{t("overview.title")}</h1>
          <p className="mt-1 text-sm text-muted">
            {t("overview.subtitle", { sites: ids.length, kw: formatSi(installedW, "W", lang) })}
          </p>
        </div>
        <span className="rounded-full border border-border bg-surface px-3 py-1">
          <LiveIndicator state={live.state} />
        </span>
      </header>
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="KPI">
        <KpiCard
          icon={icons.bolt}
          label={t("overview.power")}
          value={formatSi(power, "W", lang)}
          hint={t("overview.capacity", {
            pct: installedW ? Math.round((power / installedW) * 100) : 0,
            kw: formatSi(installedW, "W", lang),
          })}
        />
        <KpiCard
          icon={icons.sun}
          label={t("overview.energy")}
          value={formatSi(
            sum((s) => s.energy_today_wh),
            "Wh",
            lang,
          )}
        />
        <KpiCard
          icon={icons.pulse}
          label={t("overview.devices")}
          value={`${sum((s) => s.online)}/${devices}`}
          hint={t("overview.devicesHint", { offline: sum((s) => s.offline) })}
          tone={sum((s) => s.offline) > 0 ? "warn" : "ok"}
        />
        <KpiCard
          icon={icons.alarms}
          label={t("overview.alarms")}
          value={String(alarms)}
          tone={alarms > 0 ? "fault" : "default"}
        />
      </section>
      <section aria-label={t("overview.sites")}>
        <h2 className="sr-only">{t("overview.sites")}</h2>
        <div className="grid grid-cols-[repeat(auto-fill,minmax(16rem,1fr))] gap-3">
          {(sites.data ?? []).map((site, i) => (
            <SiteCard key={site.id} site={site} summary={merged[i]} alarms={alarmCounts.get(site.id)} />
          ))}
        </div>
      </section>
    </div>
  );
}
