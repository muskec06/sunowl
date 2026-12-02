import { useState } from "react";
import { useTranslation } from "react-i18next";
import { formatNum } from "../components/format";
import { TIME_ZONE } from "../i18n";
import { type DryRunQuery, type Impact, useDryRun } from "./api";

const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";

function today(): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: TIME_ZONE }).format(new Date());
}

/** Estimated effect of the rules for chosen days; past days = retrospective. Nothing is sent. */
export function DryRunPanel() {
  const { t, i18n } = useTranslation();
  const [form, setForm] = useState<DryRunQuery>({ day: today(), days: 1, autoOnly: false });
  const [q, setQ] = useState<DryRunQuery | null>(null);
  const r = useDryRun(q);
  const n = (v: number, d = 1) => formatNum(v, i18n.language, d);
  const row = (x: Impact, label: string) => (
    <tr key={label} className="border-t border-border">
      <td className="p-1 font-medium">{label}</td>
      <td className="p-1 text-right">{n(x.curtailed_kwh)}</td>
      <td className="p-1 text-right">{n(x.lost_try, 0)}</td>
      <td className="p-1 text-right">{n(x.avoided_try, 0)}</td>
      <td className="p-1 text-right">{n(x.net_try, 0)}</td>
    </tr>
  );
  return (
    <section aria-label={t("dryrun.title")} className="space-y-2 rounded-xl border border-border bg-surface p-2 text-sm">
      <h2 className="font-semibold">{t("dryrun.title")}</h2>
      <p className="text-xs text-muted">{t("dryrun.help")}</p>
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setQ({ ...form });
        }}
      >
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("dryrun.day")}</span>
          <input type="date" className={field} value={form.day} onChange={(e) => setForm({ ...form, day: e.target.value })} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("dryrun.days")}</span>
          <select className={field} value={form.days} onChange={(e) => setForm({ ...form, days: Number(e.target.value) })}>
            {[1, 2, 3, 7].map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-1">
          <input type="checkbox" checked={form.autoOnly} onChange={(e) => setForm({ ...form, autoOnly: e.target.checked })} />
          {t("dryrun.autoOnly")}
        </label>
        <button type="submit" className="rounded-lg bg-accent px-3 py-1.5 font-medium text-bg">
          {t("dryrun.run")}
        </button>
      </form>
      {r.error ? (
        <p role="alert" className="text-fault">
          {r.error.message}
        </p>
      ) : null}
      {r.data ? (
        <>
          <table className="w-full">
            <thead className="text-left text-muted">
              <tr>
                <th className="p-1">{t("history.site")}</th>
                <th className="p-1 text-right">{t("dryrun.kwh")}</th>
                <th className="p-1 text-right">{t("dryrun.lost")}</th>
                <th className="p-1 text-right">{t("dryrun.avoided")}</th>
                <th className="p-1 text-right">{t("dryrun.net")}</th>
              </tr>
            </thead>
            <tbody>
              {r.data.sites.filter((s) => s.curtailed_kwh > 0).map((s) => row(s, s.site))}
              {row(r.data.total, t("dryrun.total"))}
            </tbody>
          </table>
          {r.data.total.unpriced_kwh > 0 ? <p className="text-xs text-warn">{t("dryrun.unpriced", { kwh: n(r.data.total.unpriced_kwh) })}</p> : null}
          {r.data.no_profile.length ? <p className="text-xs text-warn">{t("dryrun.noProfile", { sites: r.data.no_profile.join(", ") })}</p> : null}
        </>
      ) : null}
    </section>
  );
}
