import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { SiteSummary } from "../api/types";
import { formatSi } from "../components/format";
import { LoadError, hasFailed } from "../components/LoadError";
import { KpiCard } from "../components/KpiCard";
import { LiveIndicator } from "../live/LiveIndicator";
import { aggregate, alarmTone, mergeSummary } from "../live/store";
import { useLive } from "../live/useLive";
import { useAlarmSummary } from "../alarms/api";
import { SiteCard } from "./SiteCard";
import { useSiteSummaries, useSites } from "./hooks";
import { icons } from "../brand/icons";

export function OverviewPage({ socket }: { socket?: (url: string) => WebSocket }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const sites = useSites();
  const ids = useMemo(() => (sites.data ?? []).map((s) => s.id), [sites.data]);
  const summaries = useSiteSummaries(ids);
  const alarmSummary = useAlarmSummary();
  const alarmCounts = new Map((alarmSummary.data ?? []).map((a) => [a.site_id, a]));
  const live = useLive(ids, socket);
  const perSite = useMemo(() => aggregate(live.devices), [live.devices]);

  const merged: (SiteSummary | undefined)[] = ids.map((id, i) => mergeSummary(summaries[i]?.data, perSite.get(id)));
  const known = merged.filter((s): s is SiteSummary => s !== undefined);
  const sum = (f: (s: SiteSummary) => number) => known.reduce((a, s) => a + f(s), 0);
  const installedW = (sites.data ?? []).reduce((a, s) => a + s.installed_kw * 1000, 0);
  const power = sum((s) => s.power_w);
  const devices = sum((s) => s.devices);
  const online = sum((s) => s.online);
  const alarms = sum((s) => s.active_alarms);
  const tones = known.map(alarmTone);
  const failedSites = (sites.data ?? []).filter((_, i) => summaries[i] && hasFailed(summaries[i])).map((s) => s.code);
  const orDash = (v: string) => (known.length ? v : "—"); // no summary at all: a zero would be a lie

  if (!sites.data && hasFailed(sites)) return <LoadError queries={[sites]} what={t("overview.sites")} />;
  if (!sites.data) return <p className="text-muted">{t("common.loading")}</p>;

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
      <LoadError
        queries={[sites, ...summaries, alarmSummary]}
        what={failedSites.length && failedSites.length < ids.length ? failedSites.join(", ") : undefined}
      />
      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="KPI">
        <KpiCard
          icon={icons.bolt}
          label={t("overview.power")}
          value={orDash(formatSi(power, "W", lang))}
          hint={
            known.length
              ? t("overview.capacity", {
                  pct: installedW ? Math.round((power / installedW) * 100) : 0,
                  kw: formatSi(installedW, "W", lang),
                })
              : undefined
          }
        />
        <KpiCard
          icon={icons.sun}
          label={t("overview.energy")}
          value={orDash(formatSi(sum((s) => s.energy_today_wh), "Wh", lang))}
        />
        <KpiCard
          icon={icons.pulse}
          label={t("overview.devices")}
          value={orDash(`${online}/${devices}`)}
          hint={known.length ? t("overview.devicesHint", { offline: devices - online }) : undefined}
          tone={known.length === 0 ? "default" : online < devices ? "warn" : "ok"}
        />
        <KpiCard
          icon={icons.alarms}
          label={t("overview.alarms")}
          value={orDash(String(alarms))}
          tone={tones.includes("fault") ? "fault" : tones.includes("warn") ? "warn" : "default"}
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
