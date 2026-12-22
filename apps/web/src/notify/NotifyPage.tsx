import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import { useMe } from "../auth/useAuth";
import { ConfirmBox } from "../components/ConfirmBox";
import { LoadError } from "../components/LoadError";
import { useSites } from "../fleet/hooks";

const KEY = ["org-notify"] as const;
const SEVERITIES = ["info", "warning", "critical"] as const;
type Severity = (typeof SEVERITIES)[number];
type Channel = "telegram" | "email" | "fake";

/** NotifyRule (sunowl/core/models.py). */
export interface NotifyRule {
  name: string;
  channel: Channel;
  to: string[];
  min_severity: Severity;
  sites: string[];
  hours: string | null;
  on_clear: boolean;
  summary: boolean;
  escalate_after_min: number | null;
}
interface General {
  quiet_hours: string | null;
  quiet_min_severity: Severity;
  summary_at: string | null;
}
interface Policy extends General {
  version: number;
  rules: NotifyRule[];
  source: "none" | "file" | "web";
  channels: { telegram: boolean; email: boolean };
}
interface TestResult {
  to: string;
  ok: boolean;
  error: string | null;
}

const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";
const btn = "rounded-lg border border-border px-2.5 py-1.5 hover:bg-surface-2 disabled:opacity-50";
const primary = "rounded-lg bg-accent px-3 py-1.5 font-medium text-bg disabled:opacity-50";
const NEW: NotifyRule = { name: "", channel: "telegram", to: [], min_severity: "warning", sites: [], hours: null, on_clear: true, summary: true, escalate_after_min: null };

/** Recipients separated by commas, semicolons, spaces or new lines. */
export const recipients = (s: string) => [...new Set(s.split(/[\s,;]+/).filter(Boolean))];

/** Who gets which alarm messages (admins only); the API enforces the same rules. */
export function NotifyPage() {
  const { t } = useTranslation();
  const me = useMe().data;
  const isAdmin = me?.role === "admin";
  const qc = useQueryClient();
  const q = useQuery({ queryKey: KEY, queryFn: () => api<Policy>("/org/notify"), enabled: isAdmin });
  const [editing, setEditing] = useState<{ rule: NotifyRule; name: string | null } | null>(null);
  // rules are found by name, not by position: the list may change while a form is open
  const [removing, setRemoving] = useState<string | null>(null);
  const opener = useRef<HTMLElement | null>(null);
  const save = useMutation({
    mutationFn: (p: Policy) => {
      const { version, rules, quiet_hours, quiet_min_severity, summary_at } = p;
      return api<Policy>("/org/notify", { method: "PUT", body: { version, rules, quiet_hours, quiet_min_severity, summary_at } });
    },
    onSuccess: (p) => {
      qc.setQueryData(KEY, p);
    },
    onError: () => void qc.invalidateQueries({ queryKey: KEY }), // after a conflict: show what the other admin saved
  });
  const test = useMutation({
    mutationFn: (rule: string) => api<TestResult[]>("/org/notify/test", { method: "POST", body: { rule } }),
  });

  if (me && !isAdmin) return <p role="alert">{t("notify.adminOnly")}</p>;
  const p = q.data;
  const close = () => {
    setEditing(null);
    setRemoving(null);
  };
  const edit = (rule: NotifyRule, name: string | null) => {
    save.reset();
    setRemoving(null);
    setEditing({ rule, name });
  };

  const saveError = save.error ? (
    <p role="alert" className="text-fault">
      {save.error.message}
    </p>
  ) : null;

  return (
    <div className="space-y-4 text-sm">
      <h1 className="text-xl font-semibold">{t("nav.notify")}</h1>
      <LoadError queries={[q]} />
      {p ? (
        <>
          {p.source === "file" && p.rules.length > 0 ? <p className="card p-3 text-muted">{t("notify.fromFile")}</p> : null}
          {(["telegram", "email"] as const)
            .filter((c) => !p.channels[c] && p.rules.some((r) => r.channel === c))
            .map((c) => (
              <p key={c} role="status" className="rounded-lg border border-warn bg-surface p-3">
                {t("notify.notConfigured", { channel: t(`notify.channel.${c}`) })}
              </p>
            ))}
          <section aria-label={t("notify.rules")} className="card space-y-2 p-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-semibold">{t("notify.rules")}</h2>
              <button type="button" className={btn} onClick={() => edit(NEW, null)}>
                {t("notify.add")}
              </button>
            </div>
            {p.rules.length === 0 ? <p className="text-warn">{t("notify.none")}</p> : null}
            <ul className="divide-y divide-border">
              {p.rules.map((r) => (
                <li key={r.name} data-rule={r.name} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <RuleText rule={r} />
                  <span className="flex flex-wrap gap-2">
                    <button type="button" className={btn} disabled={test.isPending || (r.channel !== "fake" && !p.channels[r.channel])} onClick={() => test.mutate(r.name)}>
                      {t("notify.test")}
                    </button>
                    <button type="button" className={btn} onClick={() => edit(r, r.name)}>
                      {t("plan.edit")}
                    </button>
                    <button
                      type="button"
                      className={btn}
                      onClick={(e) => {
                        opener.current = e.currentTarget;
                        save.reset();
                        setEditing(null);
                        setRemoving(r.name);
                      }}
                    >
                      {t("plan.delete")}
                    </button>
                  </span>
                  {test.data && test.variables === r.name ? (
                    <ul role="status" className="w-full text-xs">
                      {test.data.map((x) => (
                        <li key={x.to} className={x.ok ? "text-ok" : "text-fault"}>
                          {x.to}: {x.ok ? t("notify.sent") : x.error}
                        </li>
                      ))}
                    </ul>
                  ) : null}
                </li>
              ))}
            </ul>
            {test.error ? (
              <p role="alert" className="text-fault">
                {test.error.message}
              </p>
            ) : null}
            {removing !== null && p.rules.some((r) => r.name === removing) ? (
              <ConfirmBox key={removing} role="dialog" label={t("notify.remove")} returnTo={opener} onClose={() => setRemoving(null)}>
                <p className="font-semibold">
                  {t("notify.remove")}: {removing}
                </p>
                <p>{t(p.rules.length === 1 ? "notify.removeLast" : "notify.removeHint")}</p>
                <div className="flex gap-2">
                  <button type="button" className={primary} disabled={save.isPending} onClick={() => save.mutate({ ...p, rules: p.rules.filter((r) => r.name !== removing) }, { onSuccess: close })}>
                    {t("notify.remove")}
                  </button>
                  <button type="button" className={btn} onClick={() => setRemoving(null)}>
                    {t("control.back")}
                  </button>
                </div>
              </ConfirmBox>
            ) : null}
            {editing ? (
              <RuleForm
                key={editing.name ?? ""}
                start={editing.rule}
                taken={p.rules.map((r) => r.name).filter((n) => n !== editing.name)}
                pending={save.isPending}
                onCancel={() => setEditing(null)}
                onSave={(r) => {
                  const known = p.rules.some((x) => x.name === editing.name);
                  save.mutate({ ...p, rules: known ? p.rules.map((x) => (x.name === editing.name ? r : x)) : [...p.rules, r] }, { onSuccess: close });
                }}
              />
            ) : null}
            {editing || removing !== null ? saveError : null}
          </section>
          <GeneralForm key={p.version} start={p} pending={save.isPending} onSave={(g) => save.mutate({ ...p, ...g })} />
          {editing || removing !== null ? null : saveError}
        </>
      ) : null}
    </div>
  );
}

function RuleText({ rule: r }: { rule: NotifyRule }) {
  const { t } = useTranslation();
  const parts = [
    t(r.min_severity === "critical" ? "notify.only" : "notify.from", { severity: t(`alarms.severity.${r.min_severity}`) }),
    r.sites.length ? r.sites.join(", ") : t("alarms.allSites"),
    r.hours ?? t("notify.allDay"),
    ...(r.escalate_after_min !== null
      ? [t("notify.escalation", { n: r.escalate_after_min })]
      : [...(r.on_clear ? [t("notify.onClear")] : []), ...(r.summary ? [t("notify.summary")] : [])]),
  ];
  return (
    <span className="min-w-0">
      <span className="font-medium">{r.name}</span>{" "}
      <span className="break-words text-muted">
        {r.channel === "fake" ? "test" : t(`notify.channel.${r.channel}`)}: {r.to.join(", ")}
      </span>
      <span className="block text-xs text-muted">{parts.join(" · ")}</span>
    </span>
  );
}

function RuleForm({
  start,
  taken,
  pending,
  onSave,
  onCancel,
}: {
  start: NotifyRule;
  taken: string[];
  pending: boolean;
  onSave: (r: NotifyRule) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const sites = useSites();
  const [r, setR] = useState(start);
  const [to, setTo] = useState(start.to.join(", "));
  const list = recipients(to);
  const name = r.name.trim();
  const dup = taken.includes(name);
  const escalation = r.escalate_after_min !== null;
  // codes that no longer exist stay visible, so they can be unticked
  const codes = [...new Set([...(sites.data ?? []).map((s) => s.code), ...r.sites])].sort();
  const submit = (e: FormEvent) => {
    e.preventDefault();
    onSave({ ...r, name, to: list });
  };
  return (
    <form aria-label={t("notify.form")} onSubmit={submit} className="grid gap-3 rounded-lg border border-accent p-3 sm:grid-cols-2">
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("notify.name")}</span>
        <input required maxLength={64} className={field} value={r.name} onChange={(e) => setR({ ...r, name: e.target.value })} />
        {dup ? <span className="text-warn">{t("notify.nameTaken")}</span> : null}
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("notify.channelLabel")}</span>
        <select className={field} value={r.channel} onChange={(e) => setR({ ...r, channel: e.target.value as Channel })}>
          <option value="telegram">{t("notify.channel.telegram")}</option>
          <option value="email">{t("notify.channel.email")}</option>
          {start.channel === "fake" ? <option value="fake">test</option> : null}
        </select>
      </label>
      <label className="flex flex-col gap-1 sm:col-span-2">
        <span className="text-muted">{t("notify.to")}</span>
        <input required className={field} value={to} placeholder={r.channel === "email" ? "vardiya@firma.com, mudur@firma.com" : "-1001234567890"} onChange={(e) => setTo(e.target.value)} />
        <span className="text-xs text-muted">{t(r.channel === "email" ? "notify.toEmail" : "notify.toTelegram")}</span>
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("notify.minSeverity")}</span>
        <SeveritySelect value={r.min_severity} onChange={(v) => setR({ ...r, min_severity: v })} />
      </label>
      <Hours label={t("notify.hours")} off={t("notify.allDay")} initial="08:00-18:00" value={r.hours} onChange={(hours) => setR({ ...r, hours })} />
      <fieldset className="flex flex-wrap gap-x-3 gap-y-1 sm:col-span-2">
        <legend className="text-muted">{t("notify.sites")}</legend>
        {codes.map((c) => (
          <label key={c} className="flex items-center gap-1">
            <input type="checkbox" checked={r.sites.includes(c)} onChange={() => setR({ ...r, sites: r.sites.includes(c) ? r.sites.filter((x) => x !== c) : [...r.sites, c].sort() })} />
            {c}
          </label>
        ))}
      </fieldset>
      <div className="space-y-2 sm:col-span-2">
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={escalation} onChange={(e) => setR({ ...r, escalate_after_min: e.target.checked ? 30 : null })} />
          {t("notify.isEscalation")}
        </label>
        {escalation ? (
          <>
            <label className="flex items-center gap-2">
              <span className="text-muted">{t("notify.escalateAfter")}</span>
              <input type="number" required min={1} max={10080} className={`${field} w-24`} value={r.escalate_after_min || ""} onChange={(e) => setR({ ...r, escalate_after_min: Number(e.target.value) })} />
            </label>
            <p className="text-xs text-muted">{t("notify.escalationHint")}</p>
          </>
        ) : (
          <>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={r.on_clear} onChange={(e) => setR({ ...r, on_clear: e.target.checked })} />
              {t("notify.onClearLabel")}
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={r.summary} onChange={(e) => setR({ ...r, summary: e.target.checked })} />
              {t("notify.summaryLabel")}
            </label>
          </>
        )}
      </div>
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" className={primary} disabled={pending || dup || !name || list.length === 0}>
          {t("plan.save")}
        </button>
        <button type="button" className={btn} onClick={onCancel}>
          {t("control.back")}
        </button>
      </div>
    </form>
  );
}

function GeneralForm({ start, pending, onSave }: { start: General; pending: boolean; onSave: (g: General) => void }) {
  const { t } = useTranslation();
  const [g, setG] = useState<General>({ quiet_hours: start.quiet_hours, quiet_min_severity: start.quiet_min_severity, summary_at: start.summary_at });
  const changed = (["quiet_hours", "quiet_min_severity", "summary_at"] as const).some((k) => g[k] !== start[k]);
  return (
    <form
      aria-label={t("notify.general")}
      className="card space-y-3 p-3"
      onSubmit={(e) => {
        e.preventDefault();
        onSave(g);
      }}
    >
      <h2 className="font-semibold">{t("notify.general")}</h2>
      <div className="flex flex-wrap items-start gap-x-6 gap-y-3">
        <Hours label={t("notify.quiet")} off={t("notify.quietOff")} initial="22:00-07:00" value={g.quiet_hours} onChange={(quiet_hours) => setG({ ...g, quiet_hours })} />
        {g.quiet_hours !== null ? (
          <label className="flex flex-col gap-1">
            <span className="text-muted">{t("notify.quietMin")}</span>
            <SeveritySelect value={g.quiet_min_severity} onChange={(v) => setG({ ...g, quiet_min_severity: v })} />
          </label>
        ) : null}
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 text-muted">{t("notify.summaryAt")}</legend>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={g.summary_at !== null} onChange={(e) => setG({ ...g, summary_at: e.target.checked ? "08:00" : null })} />
            {t("notify.summaryOn")}
          </label>
          {g.summary_at !== null ? (
            <input type="time" required aria-label={t("notify.summaryAt")} className={field} value={g.summary_at} onChange={(e) => setG({ ...g, summary_at: e.target.value })} />
          ) : null}
        </fieldset>
      </div>
      <p className="text-xs text-muted">{t("notify.quietHint")}</p>
      <button type="submit" className={primary} disabled={pending || !changed}>
        {t("plan.save")}
      </button>
    </form>
  );
}

function SeveritySelect({ value, onChange }: { value: Severity; onChange: (v: Severity) => void }) {
  const { t } = useTranslation();
  return (
    <select className={field} value={value} onChange={(e) => onChange(e.target.value as Severity)}>
      {SEVERITIES.map((s) => (
        <option key={s} value={s}>
          {t(s === "critical" ? "notify.only" : "notify.from", { severity: t(`alarms.severity.${s}`) })}
        </option>
      ))}
    </select>
  );
}

/** "HH:MM-HH:MM" or null (= ``off``). */
function Hours({ label, off, initial, value, onChange }: { label: string; off: string; initial: string; value: string | null; onChange: (v: string | null) => void }) {
  const { t } = useTranslation();
  const [a = "", b = ""] = (value ?? "").split("-");
  return (
    <fieldset className="flex flex-col gap-1">
      <legend className="mb-1 text-muted">{label}</legend>
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={value === null} onChange={(e) => onChange(e.target.checked ? null : initial)} />
        {off}
      </label>
      {value !== null ? (
        <span className="flex items-center gap-2">
          <input type="time" required aria-label={`${label}: ${t("plan.start")}`} className={field} value={a} onChange={(e) => onChange(`${e.target.value}-${b}`)} />–
          <input type="time" required aria-label={`${label}: ${t("plan.end")}`} className={field} value={b} onChange={(e) => onChange(`${a}-${e.target.value}`)} />
        </span>
      ) : null}
    </fieldset>
  );
}
