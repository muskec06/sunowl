import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { SitePower } from "../api/types";
import { EChart, token } from "../charts/EChart";
import { formatSi } from "../components/format";
import { TIME_ZONE, locale } from "../i18n";

/** `dayStart`: x axis spans that whole local day so a young curve is not stretched across the chart. */
export function PowerChart({ data, dayStart }: { data: SitePower; dayStart: Date }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const option = useMemo(() => {
    const fmtTime = new Intl.DateTimeFormat(locale(lang), { timeZone: TIME_ZONE, hour: "2-digit", minute: "2-digit" });
    const accent = token("--accent", "#f0b429");
    const muted = token("--muted", "#94a3b8");
    return {
      animation: false,
      grid: { left: 64, right: 16, top: 16, bottom: 32 },
      tooltip: {
        trigger: "axis",
        valueFormatter: (v: number) => formatSi(v, "W", lang),
      },
      xAxis: {
        type: "time",
        min: dayStart.getTime(),
        max: dayStart.getTime() + 24 * 3600_000,
        axisLabel: { color: muted, formatter: (v: number) => fmtTime.format(new Date(v)) },
      },
      yAxis: {
        type: "value",
        axisLabel: { color: muted, formatter: (v: number) => formatSi(v, "W", lang, 1) },
        splitLine: { lineStyle: { color: token("--border", "#26324d") } },
      },
      series: [
        {
          type: "line",
          name: t("overview.power"),
          showSymbol: data.points.length < 3,
          data: data.points.map(([ts, v]) => [Date.parse(ts), v]),
          lineStyle: { color: accent, width: 2 },
          itemStyle: { color: accent },
          areaStyle: { color: accent, opacity: 0.15 },
        },
      ],
    };
  }, [data, dayStart, lang, t]);
  if (data.points.length === 0) return <p className="text-muted">{t("site.noData")}</p>;
  return <EChart option={option} label={t("site.power")} />;
}
