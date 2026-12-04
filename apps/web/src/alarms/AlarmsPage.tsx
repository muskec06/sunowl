import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useMe } from "../auth/useAuth";
import { formatTime } from "../components/format";
import { useSites } from "../fleet/hooks";
import { MaintenancePanel } from "./MaintenancePanel";
import { type Alarm, type AlarmFilter, type AlarmState, SEVERITIES, STATES, type Severity, useAlarmAction, useAlarms } from "./api";

const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";
// Colour + glyph + text (readable without colour vision), like StatusBadge.
const SEV: Record<Severity, { glyph: string; cls: string }> = {
  critical: { glyph: "■", cls: "text-fault border-fault/40 bg-fault/10" },
  warning: { glyph: "▲", cls: "text-warn border-warn/40 bg-warn/10" },
  info: { glyph: "●", cls: "text-muted border-border bg-surface-2" },
};

export function SeverityBadge({ severity }: { severity: Severity }) {
  const { t } = useTranslation();
  const s = SEV[severity] ?? SEV.info;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium ${s.cls}`} data-severity={severity}>
      <span aria-hidden="true">{s.glyph}</span>
      {t(`alarms.severity.${severity}`)}
    </span>
  );
}

export function AlarmsPage({ initialSite }: { initialSite?: number }) {
  const { t } = useTranslation();
  const [tab, setTab] = useState<"alarms" | "maintenance">("alarms");
  const tabCls = (on: boolean) => `rounded-lg px-3 py-1.5 text-sm ${on ? "bg-accent font-medium text-bg" : "border border-border"}`;
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("alarms.title")}</h1>
      <div role="tablist" className="flex gap-2">
        <button type="button" role="tab" aria-selected={tab === "alarms"} className={tabCls(tab === "alarms")} onClick={() => setTab("alarms")}>
          {t("alarms.tab")}
        </button>
        <button type="button" role="tab" aria-selected={tab === "maintenance"} className={tabCls(tab === "maintenance")} onClick={() => setTab("maintenance")}>
          {t("maint.tab")}
        </button>
      </div>
      {tab === "alarms" ? <AlarmList initialSite={initialSite} /> : <MaintenancePanel initialSite={initialSite} />}
    </div>
  );
}

function AlarmList({ initialSite }: { initialSite?: number }) {
  const { t } = useTranslation();
  const sites = useSites();
  const [f, setF] = useState<AlarmFilter>({ site: initialSite, severity: [...SEVERITIES], state: "active" });
  const list = useAlarms(f);
  const items = list.data?.pages.flatMap((p) => p.items) ?? [];
  const toggleSev = (s: Severity) =>
    setF({ ...f, severity: f.severity.includes(s) ? f.severity.filter((x) => x !== s) : [...f.severity, s] });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3 text-sm">
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("history.site")}</span>
          <select
            className={field}
            value={f.site ?? ""}
            onChange={(e) => setF({ ...f, site: e.target.value ? Number(e.target.value) : undefined })}
          >
            <option value="">{t("alarms.allSites")}</option>
            {(sites.data ?? []).map((s) => (
              <option key={s.id} value={s.id}>
                {s.code}
              </option>
            ))}
          </select>
        </label>
        <fieldset className="flex flex-wrap items-center gap-2">
          <legend className="mb-1 text-muted">{t("alarms.severityLabel")}</legend>
          {SEVERITIES.map((s) => (
            <label key={s} className="flex items-center gap-1">
              <input type="checkbox" checked={f.severity.includes(s)} onChange={() => toggleSev(s)} />
              {t(`alarms.severity.${s}`)}
            </label>
          ))}
        </fieldset>
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("alarms.stateLabel")}</span>
          <select className={field} value={f.state} onChange={(e) => setF({ ...f, state: e.target.value as AlarmState })}>
            {STATES.map((s) => (
              <option key={s} value={s}>
                {t(`alarms.state.${s}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <section aria-label={t("alarms.title")} className="card p-2 text-sm">
        {list.error ? (
          <p role="alert" className="p-2 text-fault">
            {list.error.message}
          </p>
        ) : items.length === 0 ? (
          <p className="p-2 text-muted">{list.isPending ? t("common.loading") : t("alarms.none")}</p>
        ) : (
          <ul className="divide-y divide-border">
            {items.map((a) => (
              <AlarmRow key={a.id} alarm={a} />
            ))}
          </ul>
        )}
        {list.hasNextPage ? (
          <button type="button" className="m-2 rounded-lg border border-border px-3 py-1.5" onClick={() => void list.fetchNextPage()}>
            {t("audit.more")}
          </button>
        ) : null}
      </section>
    </div>
  );
}

function AlarmRow({ alarm: a }: { alarm: Alarm }) {
  const { t, i18n } = useTranslation();
  const me = useMe();
  const canAct = me.data?.role === "operator" || me.data?.role === "admin";
  const action = useAlarmAction();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const lang = i18n.language;
  const state = a.cleared_at ? "closed" : a.ack_at ? "acked" : "open";
  return (
    <li className="space-y-1 p-2" data-state={state}>
      <div className="flex flex-wrap items-center gap-2">
        <SeverityBadge severity={a.severity} />
        <span className={state === "open" ? "font-semibold" : ""}>{a.message}</span>
        {a.repeats > 0 ? <span className="text-xs text-muted">{t("alarms.repeats", { n: a.repeats })}</span> : null}
        {a.maintenance ? (
          <span className="rounded-full border border-warn/40 bg-warn/10 px-2 py-0.5 text-xs text-warn" title={t("maint.silencedHint")}>
            🛠 {t("maint.inMaintenance")}
          </span>
        ) : null}
      </div>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
        <span>{formatTime(a.ts, lang)}</span>
        {a.site ? <span>{a.site}</span> : null}
        {a.device_id !== null ? (
          <Link to="/devices/$deviceId" params={{ deviceId: String(a.device_id) }} className="underline">
            {a.device}
          </Link>
        ) : null}
        <span>{t(`alarms.state.${state}`)}</span>
        {a.ack_at ? <span>{t("alarms.ackedBy", { who: a.ack_by, at: formatTime(a.ack_at, lang) })}</span> : null}
        {a.cleared_at ? <span>{t("alarms.closedAt", { at: formatTime(a.cleared_at, lang) })}</span> : null}
        <button type="button" className="underline" aria-expanded={open} onClick={() => setOpen(!open)}>
          {t("alarms.notes", { n: a.notes.length })}
        </button>
        {canAct && !a.ack_at ? (
          <button
            type="button"
            className="rounded-lg bg-accent px-2 py-0.5 font-medium text-bg"
            disabled={action.isPending}
            onClick={() => action.mutate({ id: a.id, kind: "ack" })}
          >
            {t("alarms.ack")}
          </button>
        ) : null}
      </div>
      {open ? (
        <div className="ml-2 space-y-1 border-l border-border pl-3 text-xs">
          {a.notes.map((n, i) => (
            <p key={i}>
              <span className="text-muted">
                {formatTime(n.ts, lang)} · {n.by}:
              </span>{" "}
              {n.text}
            </p>
          ))}
          {canAct ? (
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (note.trim()) action.mutate({ id: a.id, kind: "note", text: note }, { onSuccess: () => setNote("") });
              }}
            >
              <input
                className={`${field} flex-1`}
                aria-label={t("alarms.addNote")}
                value={note}
                maxLength={1000}
                onChange={(e) => setNote(e.target.value)}
              />
              <button type="submit" className="rounded-lg border border-border px-2">
                {t("alarms.addNote")}
              </button>
            </form>
          ) : null}
        </div>
      ) : null}
      {action.error ? (
        <p role="alert" className="text-fault">
          {action.error.message}
        </p>
      ) : null}
    </li>
  );
}
