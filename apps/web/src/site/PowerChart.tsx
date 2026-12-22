import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { SitePower } from "../api/types";
import { EChart, token } from "../charts/EChart";
import { useThemeName } from "../components/theme";
import { formatSi } from "../components/format";
import { TIME_ZONE, locale } from "../i18n";

/** `dayStart`: x axis spans that whole local day so a young curve is not stretched across the chart. */
export function PowerChart({ data, dayStart }: { data: SitePower; dayStart: Date }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const theme = useThemeName();
  const option = useMemo(() => {
    const fmtTime = new Intl.DateTimeFormat(locale(lang), { timeZone: TIME_ZONE, hour: "2-digit", minute: "2-digit" });
    const accent = token("--accent", "#f0b429");
    const muted = token("--muted", "#94a3b8");
    const info = token("--info", "#60a5fa");
    const reactive = data.reactive ?? [];
    return {
      animation: false,
      grid: { left: 64, right: reactive.length ? 64 : 16, top: reactive.length ? 32 : 16, bottom: 32 },
      tooltip: {
        trigger: "axis",
      },
      legend: reactive.length ? { top: 0, textStyle: { color: muted } } : undefined,
      xAxis: {
        type: "time",
        min: dayStart.getTime(),
        max: dayStart.getTime() + 24 * 3600_000,
        axisLabel: { color: muted, formatter: (v: number) => fmtTime.format(new Date(v)) },
      },
      yAxis: [
        {
          type: "value",
          axisLabel: { color: muted, formatter: (v: number) => formatSi(v, "W", lang, 1) },
          splitLine: { lineStyle: { color: token("--border", "#26324d") } },
        },
        ...(reactive.length
          ? [{ type: "value", axisLabel: { color: muted, formatter: (v: number) => formatSi(v, "var", lang, 1) }, splitLine: { show: false } }]
          : []),
      ],
      series: [
        {
          type: "line",
          name: t("overview.power"),
          showSymbol: data.points.length < 3,
          data: data.points.map(([ts, v]) => [Date.parse(ts), v]),
          lineStyle: { color: accent, width: 2 },
          itemStyle: { color: accent },
          areaStyle: { color: accent, opacity: 0.15 },
          tooltip: { valueFormatter: (v: number) => formatSi(v, "W", lang) },
        },
        ...(reactive.length
          ? [
              {
                type: "line",
                name: t("reactive.q_series"),
                yAxisIndex: 1,
                showSymbol: false,
                data: reactive.map(([ts, v]) => [Date.parse(ts), v]),
                lineStyle: { color: info, width: 1.5, type: "dashed" },
                itemStyle: { color: info },
                tooltip: { valueFormatter: (v: number) => formatSi(v, "var", lang) },
              },
            ]
          : []),
      ],
    };
  }, [data, dayStart, lang, t, theme]);
  if (data.points.length === 0) return <p className="text-muted">{t("site.noData")}</p>;
  return <EChart option={option} label={t("site.power")} />;
}
