import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useMe } from "../auth/useAuth";
import { formatTime } from "../components/format";
import { useSites } from "../fleet/hooks";
import { useGateways, useSiteDevices } from "../site/hooks";
import {
  type Maintenance,
  useMaintenance,
  useMaintenanceAction,
} from "./maintenance";

const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";

export function MaintenancePanel({ initialSite }: { initialSite?: number }) {
  const { t } = useTranslation();
  const me = useMe();
  const canAct = me.data?.role === "operator" || me.data?.role === "admin";
  const [showAll, setShowAll] = useState(false);
  const list = useMaintenance(showAll ? "all" : "current");
  return (
    <div className="space-y-4">
      {canAct ? (
        <NewMaintenance initialSite={initialSite} />
      ) : (
        <p className="text-sm text-muted">{t("maint.viewerOnly")}</p>
      )}
      <section aria-label={t("maint.list")} className="card p-2 text-sm">
        <div className="flex items-center justify-between p-2">
          <h2 className="font-semibold">{t("maint.list")}</h2>
          <label className="flex items-center gap-1 text-xs">
            <input
              type="checkbox"
              checked={showAll}
              onChange={(e) => setShowAll(e.target.checked)}
            />
            {t("maint.showEnded")}
          </label>
        </div>
        {list.error ? (
          <p role="alert" className="p-2 text-fault">
            {list.error.message}
          </p>
        ) : (list.data ?? []).length === 0 ? (
          <p className="p-2 text-muted">
            {list.isPending ? t("common.loading") : t("maint.none")}
          </p>
        ) : (
          <ul className="divide-y divide-border">
            {(list.data ?? []).map((m) => (
              <MaintenanceRow key={m.id} m={m} canAct={canAct} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function MaintenanceRow({ m, canAct }: { m: Maintenance; canAct: boolean }) {
  const { t, i18n } = useTranslation();
  const action = useMaintenanceAction();
  const lang = i18n.language;
  const ended =
    !m.active && (m.ended_at !== null || new Date(m.ends_at) <= new Date());
  return (
    <li className="space-y-1 p-2" data-kind={m.kind}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="rounded-full border border-warn/40 bg-warn/10 px-2 py-0.5 text-xs font-medium text-warn">
          {m.kind === "mute"
            ? `🔕 ${t("maint.mute")}: ${m.code}`
            : `🛠 ${t("maint.maintenance")}`}
        </span>
        <span className="font-medium">{m.scope}</span>
        <span className="text-muted">{m.reason}</span>
      </div>
      <div className="flex flex-wrap items-center gap-x-3 text-xs text-muted">
        <span>
          {formatTime(m.starts_at, lang)} →{" "}
          {formatTime(m.ended_at ?? m.ends_at, lang)}
        </span>
        <span>
          {ended
            ? t("maint.ended")
            : m.active
              ? t("maint.active")
              : t("maint.upcoming")}
        </span>
        <span>{m.created_by}</span>
        {canAct && !ended ? (
          <button
            type="button"
            className="rounded-lg border border-border px-2 py-0.5"
            disabled={action.isPending}
            onClick={() => action.mutate({ kind: "end", id: m.id })}
          >
            {t("maint.end")}
          </button>
        ) : null}
      </div>
      {action.error ? (
        <p role="alert" className="text-fault">
          {action.error.message}
        </p>
      ) : null}
    </li>
  );
}

function NewMaintenance({ initialSite }: { initialSite?: number }) {
  const sites = useSites();
  const [siteId, setSiteId] = useState<number | undefined>(initialSite);
  const site = siteId ?? sites.data?.[0]?.id;
  return site === undefined ? null : (
    <MaintenanceForm
      key={site}
      siteId={site}
      onSite={setSiteId}
      sites={(sites.data ?? []).map((s) => [s.id, s.code])}
    />
  );
}

function MaintenanceForm({
  siteId,
  onSite,
  sites,
}: {
  siteId: number;
  onSite: (id: number) => void;
  sites: [number, string][];
}) {
  const { t } = useTranslation();
  const gws = useGateways(siteId);
  const devs = useSiteDevices(siteId);
  const action = useMaintenanceAction();
  const [scope, setScope] = useState("site");
  const [mute, setMute] = useState(false);
  const [code, setCode] = useState("");
  const [hours, setHours] = useState(4);
  const [reason, setReason] = useState("");
  const [done, setDone] = useState(false);
  const submit = () => {
    const [kind, id] = scope.split(":");
    action.mutate(
      {
        kind: "add",
        body: {
          site_id: siteId,
          ...(kind === "gw" ? { gateway_id: Number(id) } : {}),
          ...(kind === "dev" ? { device_id: Number(id) } : {}),
          ...(mute && code.trim() ? { code: code.trim() } : {}),
          hours,
          reason: reason.trim(),
        },
      },
      {
        onSuccess: () => {
          setReason("");
          setDone(true);
        },
      },
    );
  };
  return (
    <form
      className="card grid gap-3 p-4 text-sm sm:grid-cols-2"
      aria-label={t("maint.new")}
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <h2 className="font-semibold sm:col-span-2">{t("maint.new")}</h2>
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("history.site")}</span>
        <select
          className={field}
          value={siteId}
          onChange={(e) => onSite(Number(e.target.value))}
        >
          {sites.map(([id, code]) => (
            <option key={id} value={id}>
              {code}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("maint.scope")}</span>
        <select
          className={field}
          value={scope}
          onChange={(e) => setScope(e.target.value)}
        >
          <option value="site">{t("maint.wholeSite")}</option>
          {(gws.data ?? []).map((g) => (
            <option key={`gw${g.gateway_id}`} value={`gw:${g.gateway_id}`}>
              {g.code}
            </option>
          ))}
          {(devs.data ?? []).map((d) => (
            <option key={`dev${d.id}`} value={`dev:${d.id}`}>
              {d.name}
            </option>
          ))}
        </select>
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("maint.hours")}</span>
        <input
          className={field}
          type="number"
          min={0.25}
          max={744}
          step={0.25}
          value={hours}
          onChange={(e) => setHours(Number(e.target.value))}
        />
      </label>
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("maint.reason")}</span>
        <input
          className={field}
          value={reason}
          maxLength={500}
          required
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <label className="flex items-center gap-2 sm:col-span-2">
        <input
          type="checkbox"
          checked={mute}
          onChange={(e) => setMute(e.target.checked)}
        />
        {t("maint.muteOnly")}
        {mute ? (
          <input
            className={`${field} flex-1`}
            aria-label={t("maint.code")}
            placeholder="string_low"
            value={code}
            maxLength={64}
            onChange={(e) => setCode(e.target.value)}
          />
        ) : null}
      </label>
      <p className="text-xs text-muted sm:col-span-2">{t("maint.help")}</p>
      <div className="flex items-center gap-3 sm:col-span-2">
        <button
          type="submit"
          className="rounded-lg bg-accent px-3 py-1.5 font-medium text-bg disabled:opacity-50"
          disabled={
            action.isPending ||
            !reason.trim() ||
            (mute && !code.trim()) ||
            !(hours > 0)
          }
        >
          {t("maint.start")}
        </button>
        {done && !action.error ? (
          <span role="status">{t("maint.started")}</span>
        ) : null}
        {action.error ? (
          <span role="alert" className="text-fault">
            {action.error.message}
          </span>
        ) : null}
      </div>
    </form>
  );
}
