import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { formatNum, formatTime } from "../components/format";

export interface LicenseStatus {
  state: "unenforced" | "valid" | "grace" | "readonly";
  writes_allowed: boolean;
  problems: string[];
  warnings: string[];
  grace_until: string | null;
  days_left: number | null;
  usage_mwp: number | null;
  license: { id: string; licensee: string; max_mwp: number; issued_at: string; expires_at: string } | null;
  error: string | null;
}

export const LICENSE_KEY = ["license", "status"] as const;

export function useLicense() {
  return useQuery({
    queryKey: LICENSE_KEY,
    queryFn: () => api<LicenseStatus>("/license/status"),
    refetchInterval: 15 * 60_000,
    retry: false,
  });
}

/** App-wide banner: grace period (writes still allowed), read-only mode, or licence expiring within 30 days. */
export function LicenseBanner() {
  const { t, i18n } = useTranslation();
  const q = useLicense();
  const s = q.data;
  if (!s || s.state === "unenforced" || (s.state === "valid" && !s.warnings.length)) return null;
  const problems = s.problems.map((p) => t(`license.problem.${p}`)).join(", ");
  if (s.state === "readonly")
    return (
      <p role="alert" className="border-b border-fault bg-surface px-4 py-2 text-sm text-fault">
        {t("license.readonly", { problems })}
      </p>
    );
  if (s.state === "grace")
    return (
      <p role="status" className="border-b border-warn bg-surface px-4 py-2 text-sm">
        {t("license.grace", { problems, until: formatTime(s.grace_until, i18n.language) })}
      </p>
    );
  return (
    <p role="status" className="border-b border-warn bg-surface px-4 py-2 text-sm">
      {t("license.expiring", { count: s.days_left ?? 0 })}
    </p>
  );
}

/** Settings panel for admins: who the licence is for, capacity use and expiry. Installing is done with the CLI. */
export function LicenseSection() {
  const { t, i18n } = useTranslation();
  const s = useLicense().data;
  if (!s) return null;
  const l = s.license;
  const lang = i18n.language;
  return (
    <section className="space-y-3 rounded-2xl border border-border bg-surface p-4">
      <h2 className="font-semibold">{t("license.title")}</h2>
      <p className="text-sm">{t(`license.state.${s.state}`)}</p>
      <dl className="grid grid-cols-2 gap-2 text-sm md:grid-cols-3">
        {l ? (
          <>
            <div>
              <dt className="text-muted">{t("license.licensee")}</dt>
              <dd className="font-semibold">{l.licensee}</dd>
            </div>
            <div>
              <dt className="text-muted">{t("license.expires")}</dt>
              <dd className="font-semibold tabular-nums">{l.expires_at}</dd>
            </div>
          </>
        ) : null}
        <div>
          <dt className="text-muted">{t("license.capacity")}</dt>
          <dd className="font-semibold tabular-nums">
            {formatNum(s.usage_mwp, lang, 2)} / {l ? formatNum(l.max_mwp, lang, 2) : "–"} MWp
          </dd>
        </div>
      </dl>
      {s.error ? (
        <p role="alert" className="text-sm text-fault">
          {s.error}
        </p>
      ) : null}
      <p className="text-xs text-muted">{t("license.howto")}</p>
    </section>
  );
}
