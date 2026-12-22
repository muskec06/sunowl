import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { type Column, DataTable } from "../components/DataTable";
import { formatNum, formatTime, pctText } from "../components/format";
import { KpiCard } from "../components/KpiCard";

export interface ServiceHealth {
  service: string;
  instance: string;
  version: string;
  started_at: string;
  last_seen: string;
  up: boolean;
  info: Record<string, unknown>;
}

export interface GatewayHealth {
  site: string;
  gateway: string;
  connected: boolean | null;
  p95_ms: number | null;
  error_rate: number | null;
  last_ok_at: string | null;
  online: number;
  offline: number;
}

export interface SystemHealth {
  now: string;
  version: string;
  db_bytes: number;
  services: ServiceHealth[];
  gateways: GatewayHealth[];
  backup: {
    last_at: string | null;
    file: string | null;
    bytes: number | null;
    verify_ok: boolean | null;
    problems: string[];
    count: number;
  } | null;
  devices: Record<string, number>;
}

const BACKUP_STALE_H = 26; // nightly backup + slack

function Dot({ ok, label }: { ok: boolean | null; label: string }) {
  const tone = ok === null ? "bg-offline" : ok ? "bg-ok" : "bg-fault";
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden className={`inline-block h-2.5 w-2.5 rounded-full ${tone}`} />
      {label}
    </span>
  );
}

export function SystemPage() {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const q = useQuery({
    queryKey: ["system", "health"],
    queryFn: () => api<SystemHealth>("/system/health"),
    refetchInterval: 30_000,
  });
  if (q.isPending) return <p className="text-muted">{t("common.loading")}</p>;
  if (q.isError || !q.data) return <p role="alert" className="text-fault">{t("system.error")}</p>;
  const h = q.data;
  const down = h.services.filter((s) => !s.up).length;
  const gwDown = h.gateways.filter((g) => g.connected === false).length;
  const b = h.backup;
  const ageH = b?.last_at ? (Date.parse(h.now) - Date.parse(b.last_at)) / 3_600_000 : null;
  const backupOk = b ? b.verify_ok === true && ageH !== null && ageH < BACKUP_STALE_H : null;
  const online = h.devices.online ?? 0;
  const total = Object.values(h.devices).reduce((a, n) => a + n, 0);

  const svcCols: Column<ServiceHealth>[] = [
    { key: "service", header: t("system.service"), cell: (s) => <Dot ok={s.up} label={s.service} />, sortValue: (s) => s.service },
    { key: "instance", header: t("system.instance"), cell: (s) => <span className="font-mono text-xs">{s.instance}</span> },
    { key: "version", header: t("system.version"), cell: (s) => s.version },
    { key: "started", header: t("system.started"), cell: (s) => formatTime(s.started_at, lang), sortValue: (s) => s.started_at },
    { key: "seen", header: t("system.lastSeen"), cell: (s) => formatTime(s.last_seen, lang), sortValue: (s) => s.last_seen },
  ];
  const gwCols: Column<GatewayHealth>[] = [
    { key: "gw", header: t("system.gateway"), cell: (g) => <Dot ok={g.connected} label={g.gateway} />, sortValue: (g) => g.gateway },
    { key: "site", header: t("system.site"), cell: (g) => g.site, sortValue: (g) => g.site },
    { key: "p95", header: "p95 ms", cell: (g) => formatNum(g.p95_ms, lang, 0), sortValue: (g) => g.p95_ms, align: "right" },
    {
      key: "err",
      header: t("system.errorRate"),
      cell: (g) => (g.error_rate === null ? "–" : pctText(formatNum(g.error_rate * 100, lang, 1), lang)),
      sortValue: (g) => g.error_rate,
      align: "right",
    },
    { key: "dev", header: t("system.devicesOnline"), cell: (g) => `${g.online} / ${g.online + g.offline}`, align: "right" },
    { key: "ok", header: t("system.lastOk"), cell: (g) => formatTime(g.last_ok_at, lang), sortValue: (g) => g.last_ok_at },
  ];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("system.title")}</h1>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <KpiCard
          label={t("system.services")}
          value={`${h.services.length - down} / ${h.services.length}`}
          tone={down ? "fault" : "ok"}
          hint={down ? t("system.down", { count: down }) : undefined}
        />
        <KpiCard label={t("system.gateways")} value={`${h.gateways.length - gwDown} / ${h.gateways.length}`} tone={gwDown ? "warn" : "ok"} />
        <KpiCard label={t("system.devices")} value={`${online} / ${total}`} tone={online < total ? "warn" : "ok"} />
        <KpiCard
          label={t("system.backup")}
          value={ageH === null ? t("system.none") : t("system.hoursAgo", { h: formatNum(ageH, lang, 1) })}
          tone={backupOk === null ? "warn" : backupOk ? "ok" : "fault"}
          hint={b ? (b.verify_ok ? t("system.verified") : t("system.notVerified")) : t("system.noBackupService")}
        />
      </div>
      {b && b.problems.length ? (
        <ul role="alert" className="list-inside list-disc rounded-lg border border-fault p-3 text-sm text-fault">
          {b.problems.map((p) => (
            <li key={p}>{p}</li>
          ))}
        </ul>
      ) : null}
      <DataTable caption={t("system.services")} rows={h.services} columns={svcCols} rowKey={(s) => `${s.service}/${s.instance}`} />
      <DataTable caption={t("system.gateways")} rows={h.gateways} columns={gwCols} rowKey={(g) => g.gateway} />
      <p className="text-xs text-muted">
        {t("system.version")} {h.version} · DB {formatNum(h.db_bytes / 1e6, lang, 1)} MB
        {b?.file ? ` · ${b.file}` : ""}
      </p>
    </div>
  );
}
