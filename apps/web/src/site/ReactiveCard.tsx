import { useTranslation } from "react-i18next";
import type { ReactiveKind, SiteReactive } from "../api/types";
import { formatNum, formatSi, pctText } from "../components/format";

const TONE = {
  ok: "text-ok bg-ok/12 border-ok/30",
  near: "text-warn bg-warn/12 border-warn/30",
  over: "text-fault bg-fault/12 border-fault/30",
  insufficient: "text-muted bg-muted/10 border-border",
  no_data: "text-muted bg-muted/10 border-border",
} as const;

const BAR = { ok: "bg-ok", near: "bg-warn", over: "bg-fault", insufficient: "bg-muted", no_data: "bg-muted" } as const;

function Ratio({ label, k, lang }: { label: string; k: ReactiveKind; lang: string }) {
  const { t } = useTranslation();
  const pct = k.pct ?? 0;
  const width = Math.min(100, k.limit_pct > 0 ? (pct / k.limit_pct) * 100 : 0);
  const fmt = new Intl.NumberFormat(lang, { maximumFractionDigits: 1 });
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2 text-sm">
        <span className="font-medium">{label}</span>
        <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${TONE[k.status]}`}>
          {t(`reactive.status.${k.status}`)}
        </span>
      </div>
      <div className="mt-1 flex items-baseline gap-2">
        <span className="text-lg font-semibold tabular-nums">{k.pct == null ? "—" : pctText(fmt.format(k.pct), lang)}</span>
        <span className="text-xs text-muted">
          {t("reactive.limit", { limit: k.limit_pct })} · {formatSi(k.varh, "varh", lang, 1)}
        </span>
      </div>
      <div
        className="mt-1 h-1.5 overflow-hidden rounded-full bg-border"
        role="meter"
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={k.limit_pct}
        aria-valuenow={k.pct ?? 0}
      >
        <div className={`h-full ${BAR[k.status]}`} style={{ width: `${width}%` }} />
      </div>
    </div>
  );
}

/** Month-to-date reactive ratios at the grid meter against the penalty limits (ek/04a2, D-092). */
export function ReactiveCard({
  data,
  cosPhi,
  q,
}: {
  data: SiteReactive | undefined;
  cosPhi?: number | null;
  q?: number | null;
}) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  if (!data || data.days === 0) return <p className="text-muted">{t("reactive.noMeter")}</p>;
  return (
    <div className="space-y-4">
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-muted">{t("reactive.cosPhi")}</dt>
          <dd className="font-semibold tabular-nums">{cosPhi == null ? "—" : formatNum(cosPhi, lang, 3)}</dd>
        </div>
        <div>
          <dt className="text-muted">{t("reactive.q")}</dt>
          <dd className="font-semibold tabular-nums">{formatSi(q, "var", lang, 1)}</dd>
        </div>
      </dl>
      <Ratio label={t("reactive.ind")} k={data.ind} lang={lang} />
      <Ratio label={t("reactive.cap")} k={data.cap} lang={lang} />
      <p className="text-xs text-muted">
        {t("reactive.import", { v: formatSi(data.import_wh, "Wh", lang, 1), days: data.days })} · {t("reactive.note")}
      </p>
    </div>
  );
}
