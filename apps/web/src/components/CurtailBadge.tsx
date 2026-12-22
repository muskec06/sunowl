import { useTranslation } from "react-i18next";
import type { SiteSummary } from "../api/types";
import { formatNum, pctText } from "./format";

/** Active power limit on a site, so low output is not mistaken for a fault. */
export function CurtailBadge({ summary: s, compact }: { summary: SiteSummary | undefined; compact?: boolean }) {
  const { t, i18n } = useTranslation();
  if (!s?.curtailed || s.curtail_min_pct == null) return null;
  const n = (v: number) => formatNum(v, i18n.language, Number.isInteger(v) ? 0 : 1);
  const max = s.curtail_max_pct ?? s.curtail_min_pct;
  const range = max === s.curtail_min_pct ? n(max) : `${n(s.curtail_min_pct)}–${n(max)}`;
  return (
    <span
      className="inline-flex items-center gap-1.5 rounded-full border border-accent/40 bg-accent/10 px-2 py-0.5 text-xs font-medium whitespace-nowrap text-accent"
      title={t("overview.curtailedHint", { n: s.curtailed })}
    >
      <span aria-hidden="true">▼</span>
      {t("overview.curtailed", { pct: pctText(range, i18n.language) })}{" "}
      {compact ? null : <span className="font-normal">· {t("overview.curtailedN", { n: s.curtailed })}</span>}
    </span>
  );
}
