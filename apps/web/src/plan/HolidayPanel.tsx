import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { LoadError } from "../components/LoadError";
import { locale } from "../i18n";
import { type Holiday, useHolidayAction, useHolidays } from "./api";

const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";
const btn = "rounded-lg border border-border px-2.5 py-1.5 hover:bg-surface-2 disabled:opacity-50";
/** Official holidays on a fixed date; the religious ones move every year and are entered by the user. */
const FIXED = ["01-01", "04-23", "05-01", "05-19", "07-15", "08-30", "10-29"] as const;
const MAX_RANGE = 31;
const DAY_MS = 86_400_000;

/** Every day from ``start`` to ``end`` (inclusive); null if the range is reversed or too long. */
export function dayRange(start: string, end: string): string[] | null {
  const a = Date.parse(`${start}T00:00:00Z`);
  const n = (Date.parse(`${end || start}T00:00:00Z`) - a) / DAY_MS + 1;
  if (!(n >= 1 && n <= MAX_RANGE)) return null;
  return Array.from({ length: n }, (_, i) => new Date(a + i * DAY_MS).toISOString().slice(0, 10));
}

export function HolidayPanel({ admin }: { admin: boolean }) {
  const { t, i18n } = useTranslation();
  const list = useHolidays();
  const act = useHolidayAction();
  const years = [...new Set((list.data ?? []).map((h) => h.day.slice(0, 4)))];
  const thisYear = new Date().getFullYear();
  const [picked, setPicked] = useState(String(thisYear));
  const [v, setV] = useState({ start: "", end: "", name: "" });
  const options = [...new Set([...years, String(thisYear), String(thisYear + 1)])].sort();
  const shown = (list.data ?? []).filter((h) => h.day.startsWith(picked));
  const have = new Set(shown.map((h) => h.day));
  const missing: Holiday[] = FIXED.filter((d) => !have.has(`${picked}-${d}`)).map((d) => ({ day: `${picked}-${d}`, name: t(`plan.fixedHoliday.${d}`) }));
  const range = v.start ? dayRange(v.start, v.end) : null;
  const fmt = new Intl.DateTimeFormat(locale(i18n.language), { timeZone: "UTC", day: "numeric", month: "long", weekday: "short" });

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!range) return;
    act.mutate(
      { add: range.map((day) => ({ day, name: v.name.trim() })) },
      {
        onSuccess: () => {
          setPicked(v.start.slice(0, 4));
          setV({ start: "", end: "", name: "" });
        },
      },
    );
  };

  return (
    <section aria-label={t("plan.holidays")} className="card space-y-3 p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">{t("plan.holidays")}</h2>
        <label className="flex items-center gap-2">
          <span className="text-muted">{t("plan.year")}</span>
          <select className={field} value={picked} onChange={(e) => setPicked(e.target.value)}>
            {options.map((y) => (
              <option key={y}>{y}</option>
            ))}
          </select>
        </label>
      </div>
      <p className="text-xs text-muted">{t("plan.holidayHint")}</p>
      <LoadError queries={[list]} />
      {list.data && shown.length === 0 ? <p className="text-muted">{t("plan.noHolidays", { year: picked })}</p> : null}
      <ul className="grid gap-x-6 sm:grid-cols-2">
        {shown.map((h) => (
          <li key={h.day} className="flex items-center justify-between gap-2 border-b border-border py-1.5" data-day={h.day}>
            <span className="min-w-0">
              <span className="font-medium">{fmt.format(new Date(`${h.day}T00:00:00Z`))}</span>
              {h.name ? <span className="text-muted"> · {h.name}</span> : null}
            </span>
            {admin ? (
              <button type="button" className={btn} disabled={act.isPending} aria-label={t("plan.removeHoliday", { day: h.day })} onClick={() => act.mutate({ remove: h.day })}>
                {t("plan.delete")}
              </button>
            ) : null}
          </li>
        ))}
      </ul>
      {admin ? (
        <>
          <form aria-label={t("plan.addHoliday")} onSubmit={submit} className="flex flex-wrap items-end gap-3">
            <label className="flex flex-col gap-1">
              <span className="text-muted">{t("plan.firstDay")}</span>
              <input type="date" required className={field} value={v.start} onChange={(e) => setV({ ...v, start: e.target.value })} />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-muted">{t("plan.lastDay")}</span>
              <input type="date" min={v.start} className={field} value={v.end} onChange={(e) => setV({ ...v, end: e.target.value })} />
            </label>
            <label className="flex min-w-0 grow flex-col gap-1 sm:max-w-xs">
              <span className="text-muted">{t("plan.holidayName")}</span>
              <input className={field} maxLength={64} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
            </label>
            <button type="submit" className="rounded-lg bg-accent px-3 py-1.5 font-medium text-bg disabled:opacity-50" disabled={act.isPending || !range}>
              {t("plan.addHoliday")}
            </button>
          </form>
          {v.start && !range ? <p className="text-warn">{t("plan.badRange", { n: MAX_RANGE })}</p> : null}
          {list.data && missing.length > 0 ? (
            <button type="button" className={btn} disabled={act.isPending} onClick={() => act.mutate({ add: missing })}>
              {t("plan.addFixed", { year: picked, n: missing.length })}
            </button>
          ) : null}
        </>
      ) : null}
      {act.error ? (
        <p role="alert" className="text-fault">
          {act.error.message}
        </p>
      ) : null}
    </section>
  );
}
