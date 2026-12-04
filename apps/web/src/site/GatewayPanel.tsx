import { useTranslation } from "react-i18next";
import type { GatewayHealth } from "../api/types";
import { DataTable } from "../components/DataTable";
import { formatNum, formatTime, pctText } from "../components/format";
import { StatusBadge } from "../components/StatusBadge";

export function GatewayPanel({ gateways }: { gateways: GatewayHealth[] }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  return (
    <DataTable
      caption={t("site.gateways")}
      rows={gateways}
      rowKey={(g) => g.gateway_id}
      columns={[
        { key: "code", header: t("site.gateway"), cell: (g) => g.code, sortValue: (g) => g.code },
        {
          key: "conn",
          header: t("site.connected"),
          cell: (g) => <StatusBadge status={g.connected === null ? "unknown" : g.connected ? "online" : "offline"} />,
        },
        {
          key: "lat",
          header: t("site.latency"),
          cell: (g) => `${formatNum(g.p50_ms, lang, 0)} / ${formatNum(g.p95_ms, lang, 0)} ms`,
          sortValue: (g) => g.p95_ms,
          align: "right",
        },
        {
          key: "err",
          header: t("site.errors"),
          cell: (g) => (g.error_rate === null ? "—" : pctText(formatNum(g.error_rate * 100, lang), lang)),
          sortValue: (g) => g.error_rate,
          align: "right",
        },
        {
          key: "round",
          header: t("site.round"),
          cell: (g) => (g.fast_round_s === null ? "—" : `${formatNum(g.fast_round_s, lang)} s`),
          align: "right",
        },
        { key: "ok", header: t("site.lastOk"), cell: (g) => formatTime(g.last_ok_at, lang) },
      ]}
    />
  );
}
