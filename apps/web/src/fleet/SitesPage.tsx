import { Link } from "@tanstack/react-router";
import { useTranslation } from "react-i18next";
import type { Site, SiteSummary } from "../api/types";
import { CurtailBadge } from "../components/CurtailBadge";
import { DataTable } from "../components/DataTable";
import { formatSi, pctText } from "../components/format";
import { LoadError, hasFailed } from "../components/LoadError";
import { StatusBadge } from "../components/StatusBadge";
import { LiveIndicator } from "../live/LiveIndicator";
import { type SiteHealth, alarmTone, siteHealth } from "../live/store";
import { useFleet } from "./useFleet";

interface Row {
  site: Site;
  s: SiteSummary | undefined;
}

/** Sorting by status puts what needs attention first. */
const RANK: Record<SiteHealth, number> = { fault: 0, offline: 1, warning: 2, unknown: 3, online: 4 };
const TONE = { default: "", warn: "font-semibold text-warn", fault: "font-semibold text-fault" } as const;

const share = ({ site, s }: Row) => (s && site.installed_kw > 0 ? (s.power_w / (site.installed_kw * 1000)) * 100 : null);
/** Specific yield today (kWh per installed kW): compares sites of different size. */
const specific = ({ site, s }: Row) => (s && site.installed_kw > 0 ? s.energy_today_wh / 1000 / site.installed_kw : null);

export function SitesPage({ socket }: { socket?: (url: string) => WebSocket }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const { sites, list, merged, live, queries, failedSites } = useFleet(socket);
  if (!sites.data && hasFailed(sites)) return <LoadError queries={[sites]} what={t("nav.sites")} />;
  if (!sites.data) return <p className="text-muted">{t("common.loading")}</p>;
  const rows: Row[] = list.map((site, i) => ({ site, s: merged[i] }));
  const num = (v: number, d: number) =>
    new Intl.NumberFormat(lang, { maximumFractionDigits: d, minimumFractionDigits: d }).format(v);
  return (
    <div className="space-y-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">{t("nav.sites")}</h1>
        <LiveIndicator state={live} />
      </header>
      <LoadError queries={queries} what={failedSites} />
      <DataTable
        caption={t("nav.sites")}
        rows={rows}
        rowKey={(r) => r.site.id}
        columns={[
          {
            key: "site",
            header: t("history.site"),
            sortValue: (r) => r.site.code,
            cell: (r) => (
              <Link to="/sites/$siteId" params={{ siteId: String(r.site.id) }} className="group block py-1 whitespace-nowrap">
                <span className="font-medium text-accent group-hover:underline">{r.site.code}</span>
                <span className="block text-xs text-muted">{r.site.name}</span>
              </Link>
            ),
          },
          {
            key: "status",
            header: t("device.stateTitle"),
            sortValue: (r) => RANK[siteHealth(r.s)],
            cell: (r) => (
              <span className="flex flex-wrap gap-1 whitespace-nowrap">
                <StatusBadge status={siteHealth(r.s)} />
                <CurtailBadge summary={r.s} compact />
              </span>
            ),
          },
          {
            key: "power",
            header: t("overview.power"),
            align: "right",
            sortValue: (r) => r.s?.power_w,
            cell: (r) => <span className="whitespace-nowrap">{formatSi(r.s?.power_w, "W", lang, 1, true)}</span>,
          },
          {
            key: "share",
            header: t("sites.share"),
            align: "right",
            sortValue: share,
            cell: (r) => {
              const v = share(r);
              return v === null ? "—" : pctText(num(v, 0), lang);
            },
          },
          {
            key: "energy",
            header: t("overview.energy"),
            align: "right",
            sortValue: (r) => r.s?.energy_today_wh,
            cell: (r) => <span className="whitespace-nowrap">{formatSi(r.s?.energy_today_wh, "Wh", lang, 1, true)}</span>,
          },
          {
            key: "specific",
            header: t("sites.specific"),
            align: "right",
            sortValue: specific,
            cell: (r) => {
              const v = specific(r);
              return v === null ? "—" : num(v, 2);
            },
          },
          {
            key: "devices",
            header: t("overview.devices"),
            align: "right",
            sortValue: (r) => (r.s ? r.s.online - r.s.devices : null), // most missing first
            cell: (r) =>
              r.s ? <span className={r.s.online < r.s.devices ? TONE.warn : ""}>{`${r.s.online}/${r.s.devices}`}</span> : "—",
          },
          {
            key: "alarms",
            header: t("overview.alarms"),
            align: "right",
            sortValue: (r) => r.s?.active_alarms,
            cell: (r) => <span className={TONE[alarmTone(r.s)]}>{r.s?.active_alarms ?? "—"}</span>,
          },
        ]}
      />
    </div>
  );
}
