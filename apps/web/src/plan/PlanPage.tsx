import { useMemo, useState } from "react";
import { LoadError } from "../components/LoadError";
import { useTranslation } from "react-i18next";
import { useMe } from "../auth/useAuth";
import { EChart, token } from "../charts/EChart";
import { formatNum, formatTime, pctText } from "../components/format";
import { useThemeName } from "../components/theme";
import { TIME_ZONE, locale } from "../i18n";
import { DryRunPanel } from "./DryRunPanel";
import { HolidayPanel } from "./HolidayPanel";
import {
  type HolidayMode,
  type PresetName,
  type Rule,
  type RuleBody,
  type RuleKind,
  type RuleSpec,
  type SitePlan,
  formatTiers,
  parseTiers,
  setpointSteps,
  usePlan,
  useRuleAction,
  useRules,
} from "./api";

const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";
const DAYS = [0, 1, 2, 3, 4, 5, 6];

export function PlanPage() {
  const { t, i18n } = useTranslation();
  const me = useMe();
  const isAdmin = me.data?.role === "admin";
  const [hours, setHours] = useState(48);
  const plan = usePlan(hours);
  const action = useRuleAction();
  const [siteCode, setSiteCode] = useState<string>("");
  const sites = plan.data?.sites ?? [];
  const site = sites.find((s) => s.code === siteCode) ?? sites[0];
  const lang = i18n.language;

  const theme = useThemeName();
  const option = useMemo(() => {
    if (!plan.data) return {};
    const muted = token("--muted", "#94a3b8");
    const tf = new Intl.DateTimeFormat(locale(lang), { timeZone: TIME_ZONE, day: "2-digit", hour: "2-digit", minute: "2-digit" });
    return {
      animation: false,
      legend: { top: 0, textStyle: { color: muted } },
      grid: { left: 64, right: 56, top: 36, bottom: 32 },
      tooltip: { trigger: "axis" },
      xAxis: {
        type: "time",
        min: Date.parse(plan.data.start),
        max: Date.parse(plan.data.end),
        axisLabel: { color: muted, formatter: (v: number) => tf.format(new Date(v)) },
      },
      yAxis: [
        { type: "value", name: "TL/MWh", axisLabel: { color: muted }, splitLine: { lineStyle: { color: token("--border", "#26324d") } } },
        { type: "value", name: "%", min: 0, max: 100, axisLabel: { color: muted }, splitLine: { show: false } },
      ],
      series: [
        {
          type: "bar",
          name: t("plan.ptf"),
          barWidth: "60%",
          data: plan.data.prices.map((p) => [Date.parse(p.ts) + 30 * 60 * 1000, p.price]),
          itemStyle: { color: "#56B4E9" },
        },
        ...(site
          ? [
              {
                type: "line",
                name: t("plan.setpoint", { site: site.code }),
                yAxisIndex: 1,
                step: "end",
                showSymbol: false,
                data: setpointSteps(site, plan.data.start, plan.data.end).map(([ts, v]) => [Date.parse(ts), v]),
                lineStyle: { color: "#E69F00", width: 2 },
                areaStyle: { color: "rgba(230,159,0,0.12)", origin: "end" },
              },
            ]
          : []),
      ],
    };
  }, [plan.data, site, t, lang, theme]);

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("plan.title")}</h1>
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("plan.range")}</span>
          <select className={field} value={hours} onChange={(e) => setHours(Number(e.target.value))}>
            <option value={24}>24 {t("plan.hours")}</option>
            <option value={48}>48 {t("plan.hours")}</option>
          </select>
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("history.site")}</span>
          <select className={field} value={site?.code ?? ""} onChange={(e) => setSiteCode(e.target.value)}>
            {sites.map((s) => (
              <option key={s.site_id} value={s.code}>
                {s.code}
              </option>
            ))}
          </select>
        </label>
      </div>
      {plan.error ? (
        <p role="alert" className="text-fault">
          {plan.error.message}
        </p>
      ) : null}
      {plan.data && plan.data.prices.length === 0 ? <p className="text-sm text-muted">{t("plan.noPrices")}</p> : null}
      {plan.data?.invalid_rules.length ? (
        <p role="alert" className="text-sm text-warn">
          {t("plan.invalid", { names: plan.data.invalid_rules.join(", ") })}
        </p>
      ) : null}
      <section className="card p-2">
        <EChart option={option} height={300} label={t("plan.chart")} />
      </section>
      <section aria-label={t("plan.sites")} className="card p-2 text-sm">
        <table className="w-full">
          <thead className="text-left text-muted">
            <tr>
              <th className="p-1">{t("history.site")}</th>
              <th className="p-1">{t("plan.auto")}</th>
              <th className="p-1">{t("plan.bands")}</th>
            </tr>
          </thead>
          <tbody>
            {sites.map((s) => (
              <SiteRow key={s.site_id} site={s} admin={isAdmin} onAuto={(enabled) => action.mutate({ kind: "auto", siteId: s.site_id, enabled })} />
            ))}
          </tbody>
        </table>
      </section>
      <RuleEditor admin={isAdmin} />
      <HolidayPanel admin={isAdmin} />
      <DryRunPanel />
      {action.error ? (
        <p role="alert" className="text-fault">
          {action.error.message}
        </p>
      ) : null}
    </div>
  );
}

function SiteRow({ site: s, admin, onAuto }: { site: SitePlan; admin: boolean; onAuto: (v: boolean) => void }) {
  const { t, i18n } = useTranslation();
  return (
    <tr className="border-t border-border align-top" data-site={s.code}>
      <td className="p-1 font-medium">{s.code}</td>
      <td className="p-1">
        <label className="flex items-center gap-1">
          <input type="checkbox" checked={s.auto_curtail} disabled={!admin} onChange={(e) => onAuto(e.target.checked)} aria-label={t("plan.autoFor", { site: s.code })} />
          {s.auto_curtail ? t("plan.on") : t("plan.off")}
        </label>
      </td>
      <td className="p-1 text-xs">
        {s.bands.length === 0
          ? t("plan.noLimit")
          : s.bands.map((b) => (
              <div key={b.start}>
                {formatTime(b.start, i18n.language)} – {formatTime(b.end, i18n.language)}: {pctText(formatNum(b.min_pct, i18n.language, 0), i18n.language)}
                {b.max_pct !== b.min_pct ? `–${formatNum(b.max_pct, i18n.language, 0)}` : ""} · {b.devices}/{s.devices} · {b.rules.join(", ")}
              </div>
            ))}
      </td>
    </tr>
  );
}

interface Draft {
  id?: number;
  kind: RuleKind;
  name: string;
  enabled: boolean;
  days: number[];
  start: string;
  end: string;
  sites: string;
  tags: string;
  level: string; // preset name or a number
  tiers: string;
  hysteresis: number;
  minHold: number;
  priority: number;
  holidays: HolidayMode;
  /** Fields the form does not show (valid_from, except_dates, ...): saved back unchanged. */
  rest: RuleSpec;
}

const EMPTY: Draft = {
  kind: "schedule",
  name: "",
  enabled: true,
  days: [...DAYS],
  start: "11:00",
  end: "15:00",
  sites: "",
  tags: "",
  level: "low",
  tiers: "0:0, 500:low",
  hysteresis: 0,
  minHold: 1,
  priority: 0,
  holidays: "any",
  rest: {},
};

const list = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

export function toBody(d: Draft): RuleBody | null {
  const common = { sites: list(d.sites), tags: list(d.tags), priority: d.priority };
  if (d.kind === "price") {
    const tiers = parseTiers(d.tiers);
    if (!tiers) return null;
    return { kind: "price", name: d.name.trim(), enabled: d.enabled, spec: { ...common, tiers, hysteresis: d.hysteresis, min_hold_h: d.minHold } };
  }
  const lvl = /^\d+(\.\d+)?$/.test(d.level) ? { pct: Number(d.level) } : { preset: d.level as PresetName };
  return { kind: "schedule", name: d.name.trim(), enabled: d.enabled, spec: { ...d.rest, ...common, ...lvl, days: d.days, start: d.start, end: d.end, holidays: d.holidays } };
}

function fromRule(r: Rule): Draft {
  const s = r.spec;
  const { valid_from, valid_to, except_dates } = s;
  return {
    holidays: s.holidays ?? "any",
    rest: r.kind === "schedule" ? { valid_from, valid_to, except_dates } : {},
    id: r.id,
    kind: r.kind,
    name: r.name,
    enabled: r.enabled,
    days: s.days ?? [...DAYS],
    start: s.start ?? "00:00",
    end: s.end ?? "24:00",
    sites: (s.sites ?? []).join(", "),
    tags: (s.tags ?? []).join(", "),
    level: s.pct != null ? String(s.pct) : (s.preset ?? "low"),
    tiers: formatTiers(s.tiers),
    hysteresis: s.hysteresis ?? 0,
    minHold: s.min_hold_h ?? 1,
    priority: s.priority ?? 0,
  };
}

function RuleEditor({ admin }: { admin: boolean }) {
  const { t, i18n } = useTranslation();
  const rules = useRules();
  const action = useRuleAction();
  const [d, setD] = useState<Draft | null>(null);
  const body = d ? toBody(d) : null;
  const validity = (s: RuleSpec) =>
    (s.valid_from || s.valid_to ? ` · ${s.valid_from ?? "…"} – ${s.valid_to ?? "…"}` : "") +
    (s.except_dates?.length ? ` · ${t("plan.except", { days: s.except_dates.join(", ") })}` : "");
  const summary = (r: Rule) =>
    r.kind === "price"
      ? `PTF ${formatTiers(r.spec.tiers)}`
      : `${(r.spec.days ?? DAYS).map((x) => t(`plan.day.${x}`)).join(" ")} ${r.spec.start ?? "00:00"}–${r.spec.end ?? "24:00"} ${r.spec.pct != null ? pctText(r.spec.pct, i18n.language) : t(`plan.preset.${r.spec.preset}`)}${r.spec.holidays && r.spec.holidays !== "any" ? ` · ${t(`plan.holidayMode.${r.spec.holidays}`)}` : ""}${validity(r.spec)}`;

  return (
    <section aria-label={t("plan.rules")} className="space-y-2 card p-2 text-sm">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold">{t("plan.rules")}</h2>
        {admin ? (
          <button type="button" className="rounded-lg border border-border px-2 py-1" onClick={() => setD({ ...EMPTY })}>
            {t("plan.newRule")}
          </button>
        ) : null}
      </div>
      <LoadError queries={[rules]} />
      <ul className="divide-y divide-border">
        {(rules.data ?? []).map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-2 py-1" data-rule={r.name}>
            <span className="font-medium">{r.name}</span>
            <span className="text-xs text-muted">{t(`plan.kind.${r.kind}`)}</span>
            <span className="text-xs">{summary(r)}</span>
            {!r.enabled ? <span className="text-xs text-warn">{t("plan.disabled")}</span> : null}
            {admin ? (
              <>
                <button type="button" className="underline" onClick={() => setD(fromRule(r))}>
                  {t("plan.edit")}
                </button>
                <button type="button" className="underline text-fault" onClick={() => action.mutate({ kind: "delete", id: r.id })}>
                  {t("plan.delete")}
                </button>
              </>
            ) : null}
          </li>
        ))}
        {rules.data?.length === 0 ? <li className="py-1 text-muted">{t("plan.noRules")}</li> : null}
      </ul>
      {d ? (
        <form
          aria-label={t("plan.ruleForm")}
          className="grid gap-2 rounded-lg border border-border p-2 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (!body || !body.name) return;
            action.mutate(d.id ? { kind: "update", id: d.id, body } : { kind: "create", body }, { onSuccess: () => setD(null) });
          }}
        >
          <label className="flex flex-col gap-1">
            <span className="text-muted">{t("plan.name")}</span>
            <input className={field} value={d.name} maxLength={64} onChange={(e) => setD({ ...d, name: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-muted">{t("plan.kindLabel")}</span>
            <select className={field} value={d.kind} onChange={(e) => setD({ ...d, kind: e.target.value as RuleKind })}>
              <option value="schedule">{t("plan.kind.schedule")}</option>
              <option value="price">{t("plan.kind.price")}</option>
            </select>
          </label>
          {d.kind === "schedule" ? (
            <>
              <fieldset className="flex flex-wrap gap-2 sm:col-span-2">
                <legend className="text-muted">{t("plan.days")}</legend>
                {DAYS.map((x) => (
                  <label key={x} className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={d.days.includes(x)}
                      onChange={() => setD({ ...d, days: d.days.includes(x) ? d.days.filter((y) => y !== x) : [...d.days, x].sort() })}
                    />
                    {t(`plan.day.${x}`)}
                  </label>
                ))}
              </fieldset>
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("plan.start")}</span>
                <input className={field} value={d.start} pattern="\d\d:\d\d" onChange={(e) => setD({ ...d, start: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("plan.end")}</span>
                <input className={field} value={d.end} pattern="\d\d:\d\d" onChange={(e) => setD({ ...d, end: e.target.value })} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("plan.level")}</span>
                <input className={field} value={d.level} onChange={(e) => setD({ ...d, level: e.target.value })} list="plan-levels" />
                <datalist id="plan-levels">
                  <option value="high" />
                  <option value="med" />
                  <option value="low" />
                </datalist>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("plan.holidayLabel")}</span>
                <select className={field} value={d.holidays} onChange={(e) => setD({ ...d, holidays: e.target.value as HolidayMode })}>
                  {(["any", "skip", "only"] as const).map((m) => (
                    <option key={m} value={m}>
                      {t(`plan.holidayMode.${m}`)}
                    </option>
                  ))}
                </select>
              </label>
            </>
          ) : (
            <>
              <label className="flex flex-col gap-1 sm:col-span-2">
                <span className="text-muted">{t("plan.tiers")}</span>
                <input className={field} value={d.tiers} onChange={(e) => setD({ ...d, tiers: e.target.value })} aria-invalid={!parseTiers(d.tiers)} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("plan.hysteresis")}</span>
                <input type="number" min={0} className={field} value={d.hysteresis} onChange={(e) => setD({ ...d, hysteresis: Number(e.target.value) })} />
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("plan.minHold")}</span>
                <input type="number" min={1} max={24} className={field} value={d.minHold} onChange={(e) => setD({ ...d, minHold: Number(e.target.value) })} />
              </label>
            </>
          )}
          <label className="flex flex-col gap-1">
            <span className="text-muted">{t("plan.sitesField")}</span>
            <input className={field} value={d.sites} placeholder="GES01, GES02" onChange={(e) => setD({ ...d, sites: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-muted">{t("plan.tags")}</span>
            <input className={field} value={d.tags} onChange={(e) => setD({ ...d, tags: e.target.value })} />
          </label>
          <label className="flex flex-col gap-1">
            <span className="text-muted">{t("plan.priority")}</span>
            <input type="number" className={field} value={d.priority} onChange={(e) => setD({ ...d, priority: Number(e.target.value) })} />
          </label>
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={d.enabled} onChange={(e) => setD({ ...d, enabled: e.target.checked })} />
            {t("plan.enabled")}
          </label>
          <div className="flex gap-2 sm:col-span-2">
            <button type="submit" disabled={!body || !d.name.trim() || action.isPending} className="rounded-lg bg-accent px-3 py-1.5 font-medium text-bg disabled:opacity-50">
              {t("plan.save")}
            </button>
            <button type="button" className="rounded-lg border border-border px-3 py-1.5" onClick={() => setD(null)}>
              {t("plan.cancel")}
            </button>
          </div>
          {action.error ? (
            <p role="alert" className="text-fault sm:col-span-2">
              {action.error.message}
            </p>
          ) : null}
        </form>
      ) : null}
    </section>
  );
}
