import { useQuery } from "@tanstack/react-query";
import type { TFunction } from "i18next";
import { Fragment, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "../api/client";
import type { Device } from "../api/types";
import { useMe } from "../auth/useAuth";
import { ConfirmBox } from "../components/ConfirmBox";
import { formatNum, formatTime, pctText } from "../components/format";
import { LoadError, NoData } from "../components/LoadError";
import { useSites } from "../fleet/hooks";
import {
  CMD_TYPES,
  FINAL,
  PRESETS,
  type CmdType,
  type Command,
  type CommandBody,
  type Curtailment,
  type Excitation,
  type Mode,
  type Preview,
  paramText,
  signed,
  useCommand,
  useCommandAction,
  useCommands,
  useCurtailments,
  usePreview,
} from "./api";

type TargetKind = "site" | "tag" | "devices";
const field = "rounded-lg border border-border bg-surface-2 px-2 py-1.5";
const btn = "rounded-lg border border-border px-3 py-1.5 disabled:opacity-50";
const primary = "rounded-lg bg-accent px-3 py-1.5 font-medium text-bg disabled:opacity-50";

export function ControlPage() {
  const { t } = useTranslation();
  const me = useMe();
  const role = me.data?.role ?? "viewer";
  const sites = useSites();
  const [siteId, setSiteId] = useState<number | undefined>();
  const site = siteId ?? sites.data?.[0]?.id;
  const devices = useQuery({
    queryKey: ["site-devices", site],
    queryFn: () => api<Device[]>(`/sites/${site}/devices`),
    enabled: site !== undefined,
    staleTime: 5 * 60_000,
  });
  const [tracked, setTracked] = useState<number | null>(null);
  const names = new Map((devices.data ?? []).map((d) => [d.id, d.name]));
  const locked = sites.data?.find((s) => s.id === site)?.locked_gateways ?? [];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">{t("control.title")}</h1>
      <label className="flex max-w-xs flex-col gap-1 text-sm">
        <span className="text-muted">{t("history.site")}</span>
        <select className={field} value={site ?? ""} onChange={(e) => setSiteId(Number(e.target.value))}>
          {(sites.data ?? []).map((s) => (
            <option key={s.id} value={s.id}>
              {s.code}
            </option>
          ))}
        </select>
      </label>
      <LoadError queries={[sites, devices]} />
      {locked.length > 0 && (
        <p role="status" className="card border-warn/40 bg-warn/10 p-3 text-sm text-warn">
          {t("control.locked", { gws: locked.join(", ") })}
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-2">
        {role === "viewer" ? (
          <p className="card p-4 text-sm text-muted">{t("control.viewerOnly")}</p>
        ) : site !== undefined ? (
          <NewCommand
            key={site}
            siteId={site}
            defaultMode={(sites.data?.find((s) => s.id === site)?.curtail_mode as Mode | undefined) ?? "dynamic"}
            devices={devices.data ?? []}
            onCreated={setTracked}
          />
        ) : null}
        <Tracker id={tracked} names={names} />
      </div>
      <Pending role={role} email={me.data?.email ?? ""} onTrack={setTracked} />
      <Curtailments siteId={site} />
      <History siteId={site} onTrack={setTracked} />
    </div>
  );
}

function NewCommand({
  siteId,
  defaultMode,
  devices,
  onCreated,
}: {
  siteId: number;
  defaultMode: Mode;
  devices: Device[];
  onCreated: (id: number) => void;
}) {
  const { t, i18n } = useTranslation();
  const [kind, setKind] = useState<TargetKind>("site");
  const [tag, setTag] = useState("");
  const [picked, setPicked] = useState<number[]>([]);
  const [cmdType, setCmdType] = useState<CmdType>("set_power");
  const [pct, setPct] = useState<number>(PRESETS.medium);
  const [mode, setMode] = useState<Mode>(defaultMode);
  const [q, setQ] = useState(10); // % of nominal, magnitude
  const [pf, setPf] = useState(0.95); // magnitude
  const [exc, setExc] = useState<Excitation>("capacitive");
  const [reason, setReason] = useState("");
  const [pending, setPending] = useState<{ body: CommandBody; preview: Preview } | null>(null);
  const preview = usePreview();
  const reviewBtn = useRef<HTMLButtonElement>(null);
  const action = useCommandAction();
  const tags = [...new Set(devices.flatMap((d) => d.tags))].sort();

  const body = (): CommandBody => {
    const target = kind === "site" ? { site_id: siteId } : kind === "tag" ? { site_id: siteId, tag } : { devices: picked };
    return {
      cmd_type: cmdType,
      target,
      ...(cmdType === "set_power" ? { pct, mode } : {}),
      ...(cmdType === "set_reactive" ? { q_pct: signed(q, exc) } : {}),
      ...(cmdType === "set_power_factor" ? { pf: pf === 1 ? 1 : signed(pf, exc) } : {}),
      ...(reason ? { reason } : {}),
    };
  };
  const paramsOk =
    cmdType === "set_reactive"
      ? q >= 0 && q <= 80
      : cmdType === "set_power_factor"
        ? pf >= 0.8 && pf <= 1
        : pct >= 0 && pct <= 100;
  const valid = (kind !== "tag" || tag) && (kind !== "devices" || picked.length > 0) && paramsOk;
  const ask = () => {
    const b = body();
    preview.mutate(b, { onSuccess: (p) => setPending({ body: b, preview: p }) });
  };
  const send = () => {
    if (!pending) return;
    action.mutate(
      { kind: "create", body: pending.body },
      {
        onSuccess: (c) => {
          setPending(null);
          onCreated(c.id);
        },
      },
    );
  };
  const lang = i18n.language;
  const error = preview.error ?? action.error;

  return (
    <section aria-label={t("control.new")} className="space-y-3 card p-4 text-sm">
      <h2 className="font-semibold">{t("control.new")}</h2>
      <fieldset className="flex flex-wrap gap-3">
        <legend className="mb-1 text-muted">{t("control.target")}</legend>
        {(["site", "tag", "devices"] as const).map((k) => (
          <label key={k} className="flex items-center gap-1">
            <input type="radio" name="target" checked={kind === k} onChange={() => setKind(k)} />
            {t(`control.targetKind.${k}`)}
          </label>
        ))}
      </fieldset>
      {kind === "tag" ? (
        <label className="flex flex-col gap-1">
          <span className="text-muted">{t("control.tag")}</span>
          <select className={field} value={tag} onChange={(e) => setTag(e.target.value)}>
            <option value="">—</option>
            {tags.map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        </label>
      ) : null}
      {kind === "devices" ? (
        <div className="flex max-h-40 flex-wrap gap-2 overflow-auto">
          {devices.map((d) => (
            <label key={d.id} className="flex items-center gap-1 rounded-md bg-surface-2 px-2 py-1">
              <input
                type="checkbox"
                checked={picked.includes(d.id)}
                onChange={() => setPicked((p) => (p.includes(d.id) ? p.filter((x) => x !== d.id) : [...p, d.id]))}
              />
              {d.name}
            </label>
          ))}
        </div>
      ) : null}
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("control.type")}</span>
        <select className={field} value={cmdType} onChange={(e) => setCmdType(e.target.value as CmdType)}>
          {CMD_TYPES.map((c) => (
            <option key={c} value={c}>
              {t(`control.cmd.${c}`)}
            </option>
          ))}
        </select>
      </label>
      {cmdType === "set_power" ? (
        <>
          <div className="flex flex-wrap items-end gap-2">
            {(Object.keys(PRESETS) as (keyof typeof PRESETS)[]).map((k) => (
              <button
                key={k}
                type="button"
                aria-pressed={pct === PRESETS[k]}
                className={`${btn} ${pct === PRESETS[k] ? "border-accent text-accent" : ""}`}
                onClick={() => setPct(PRESETS[k])}
              >
                {t(`control.preset.${k}`)} {pctText(PRESETS[k], i18n.language)}
              </button>
            ))}
            <label className="flex flex-col gap-1">
              <span className="text-muted">{t("control.pct")}</span>
              <input
                type="number"
                min={0}
                max={100}
                className={`${field} w-24`}
                value={pct}
                onChange={(e) => setPct(Number(e.target.value))}
              />
            </label>
          </div>
          <fieldset className="flex flex-wrap gap-3">
            <legend className="mb-1 text-muted">{t("control.mode")}</legend>
            {(["dynamic", "permanent"] as const).map((m) => (
              <label key={m} className="flex items-center gap-1">
                <input type="radio" name="mode" checked={mode === m} onChange={() => setMode(m)} />
                {t(`control.modes.${m}`)}
              </label>
            ))}
          </fieldset>
        </>
      ) : null}
      {cmdType === "set_reactive" || cmdType === "set_power_factor" ? (
        <div className="space-y-2">
          <div className="flex flex-wrap items-end gap-3">
            {cmdType === "set_reactive" ? (
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("control.qPct")}</span>
                <input
                  type="number"
                  min={0}
                  max={80}
                  step={1}
                  className={`${field} w-24`}
                  value={q}
                  onChange={(e) => setQ(Number(e.target.value))}
                />
              </label>
            ) : (
              <label className="flex flex-col gap-1">
                <span className="text-muted">{t("control.pf")}</span>
                <input
                  type="number"
                  min={0.8}
                  max={1}
                  step={0.01}
                  className={`${field} w-24`}
                  value={pf}
                  onChange={(e) => setPf(Number(e.target.value))}
                />
              </label>
            )}
            <fieldset className="flex flex-wrap gap-3">
              <legend className="mb-1 text-muted">{t("control.excitation")}</legend>
              {(["capacitive", "inductive"] as const).map((x) => (
                <label key={x} className="flex items-center gap-1">
                  <input type="radio" name="exc" checked={exc === x} onChange={() => setExc(x)} />
                  {t(`control.exc.${x}`)}
                </label>
              ))}
            </fieldset>
          </div>
          <p className="text-xs text-muted">{t("control.reactiveNote")}</p>
        </div>
      ) : null}
      <label className="flex flex-col gap-1">
        <span className="text-muted">{t("control.reason")}</span>
        <input className={field} value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} />
      </label>
      <button ref={reviewBtn} type="button" className={primary} disabled={!valid || preview.isPending} onClick={ask}>
        {t("control.review")}
      </button>
      {error ? (
        <p role="alert" className="text-fault">
          {error.message}
        </p>
      ) : null}
      {pending ? (
        <ConfirmBox role="dialog" label={t("control.confirm")} returnTo={reviewBtn} onClose={() => setPending(null)}>
          <h3 className="font-semibold">{t("control.confirm")}</h3>
          <p>
            {t(`control.cmd.${pending.body.cmd_type}`)}
            {pending.body.pct !== undefined || pending.body.q_pct !== undefined || pending.body.pf !== undefined
              ? ` · ${paramText(pending.body, t, lang)} · ${t(`control.modes.${pending.preview.mode ?? "dynamic"}`)}`
              : ""}
          </p>
          <p>
            {t("control.affects", {
              n: pending.preview.devices,
              kw: formatNum(pending.preview.nominal_kw, lang, 1),
              sites: pending.preview.sites.map((s) => s.code).join(", "),
            })}
          </p>
          {pending.preview.limit_kw !== null ? (
            <p>{t("control.limitKw", { kw: formatNum(pending.preview.limit_kw, lang, 1) })}</p>
          ) : null}
          {pending.preview.needs_approval ? <p className="text-warn">{t("control.needsApproval")}</p> : null}
          <div className="flex gap-2">
            <button type="button" className={primary} disabled={action.isPending} onClick={send}>
              {t("control.send")}
            </button>
            <button type="button" className={btn} onClick={() => setPending(null)}>
              {t("control.back")}
            </button>
          </div>
        </ConfirmBox>
      ) : null}
    </section>
  );
}

function statusClass(s: string): string {
  if (s === "verified") return "text-ok";
  if (s === "partial") return "text-warn";
  if (FINAL.has(s)) return "text-fault";
  return "text-accent";
}

function Tracker({ id, names }: { id: number | null; names: Map<number, string> }) {
  const { t, i18n } = useTranslation();
  const cmd = useCommand(id);
  const c = cmd.data;
  return (
    <section aria-label={t("control.progress")} className="space-y-2 card p-4 text-sm">
      <h2 className="font-semibold">{t("control.progress")}</h2>
      {!c ? (
        <p className="text-muted">{t("control.noneTracked")}</p>
      ) : (
        <>
          <p>
            #{c.id} · {describe(c, t, i18n.language)} ·{" "}
            <span className={statusClass(c.status)} data-status={c.status}>
              {t(`control.status.${c.status}`)}
            </span>
          </p>
          {c.result ? (
            <>
              <p>{t("control.resultSummary", { ok: c.result.ok, failed: c.result.failed })}</p>
              <ul className="grid grid-cols-1 gap-1 sm:grid-cols-2">
                {Object.entries(c.result.devices).map(([dev, r]) => (
                  <li key={dev} data-ok={r.ok} className={`rounded-md px-2 py-1 ${r.ok ? "bg-ok/10 text-ok" : "bg-fault/10 text-fault"}`}>
                    <span aria-hidden="true">{r.ok ? "✔" : "✖"} </span>
                    {names.get(Number(dev)) ?? `#${dev}`}
                    {r.ok ? "" : ` — ${r.error ?? ""}`}
                  </li>
                ))}
              </ul>
            </>
          ) : null}
        </>
      )}
    </section>
  );
}

function Pending({ role, email, onTrack }: { role: string; email: string; onTrack: (id: number) => void }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const list = useCommands({ status: "requested", limit: "50" });
  const action = useCommandAction();
  const approveBtn = useRef<HTMLButtonElement | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);
  const items = list.data?.items ?? [];
  if (!items.length) return <LoadError queries={[list]} what={t("control.pending")} />;
  return (
    <section aria-label={t("control.pending")} className="space-y-3 rounded-xl border border-warn/50 bg-surface p-4 text-sm">
      <h2 className="font-semibold">{t("control.pending")}</h2>
      <LoadError queries={[list]} />
      <ul className="space-y-3">
        {items.map((c) => (
          <li key={c.id} className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className="underline" onClick={() => onTrack(c.id)}>
                #{c.id}
              </button>
              <span>
                <span className="font-medium">{describe(c, t, lang)}</span> · {c.requested_by} · {formatTime(c.created_at, lang)}
              </span>
              {role === "admin" && c.requested_by !== email ? (
                <>
                  <button
                    type="button"
                    className={primary}
                    aria-expanded={confirming === c.id}
                    onClick={(e) => {
                      approveBtn.current = e.currentTarget;
                      setConfirming(c.id);
                    }}
                  >
                    {t("control.approve")}
                  </button>
                  <button type="button" className={btn} onClick={() => action.mutate({ kind: "reject", id: c.id })}>
                    {t("control.reject")}
                  </button>
                </>
              ) : null}
              {c.requested_by === email || role === "admin" ? (
                <button type="button" className={btn} onClick={() => action.mutate({ kind: "cancel", id: c.id })}>
                  {t("control.cancel")}
                </button>
              ) : null}
            </div>
            {confirming === c.id ? (
              <ConfirmBox key={c.id} role="group" label={t("control.approveTitle", { id: c.id })} returnTo={approveBtn} onClose={() => setConfirming(null)}>
                <p className="font-semibold">{describe(c, t, lang)}</p>
                <p>
                  {t("control.affects", {
                    n: c.scope.devices,
                    kw: formatNum(c.scope.nominal_kw, lang, 1),
                    sites: c.scope.sites.join(", ") || "—",
                  })}
                </p>
                {c.cmd_type === "set_power" && c.params.pct !== undefined ? (
                  <p>{t("control.limitKw", { kw: formatNum((c.scope.nominal_kw * c.params.pct) / 100, lang, 1) })}</p>
                ) : null}
                {c.mode ? (
                  <p>
                    {t("control.mode")}: {t(`control.modes.${c.mode}`)}
                  </p>
                ) : null}
                {c.params.reason ? (
                  <p>
                    {t("control.reasonShort")}: {c.params.reason}
                  </p>
                ) : null}
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    className={primary}
                    disabled={action.isPending}
                    onClick={() => action.mutate({ kind: "approve", id: c.id }, { onSuccess: () => setConfirming(null) })}
                  >
                    {t("control.approveFor", { sites: c.scope.sites.join(", ") || `#${c.id}` })}
                  </button>
                  <button type="button" className={btn} onClick={() => setConfirming(null)}>
                    {t("control.back")}
                  </button>
                </div>
              </ConfirmBox>
            ) : null}
          </li>
        ))}
      </ul>
      {action.error ? (
        <p role="alert" className="text-fault">
          {action.error.message}
        </p>
      ) : null}
    </section>
  );
}

/** "Güç limiti %60 → GES06 · tüm saha": the site always comes first. */
function describe(c: Command, t: TFunction, lang: string): string {
  const { sites, names, devices } = c.scope;
  const more = devices - names.length;
  const what =
    c.target.tag !== undefined
      ? `${t("control.targetKind.tag")}: ${c.target.tag}`
      : c.target.site_id !== undefined
        ? t("control.wholeSite")
        : names.length
          ? `${names.join(", ")}${more > 0 ? ` +${more}` : ""}`
          : t("control.nDevices", { n: c.target.devices?.length ?? 0 });
  const p = paramText(c.params, t, lang);
  return `${t(`control.cmd.${c.cmd_type}`)}${p ? ` ${p}` : ""} → ${[sites.join(", "), what].filter(Boolean).join(" · ")}`;
}

/** Equal limits together (35 inverters of a site usually share one); failing refreshes stay on their own. */
export function groupCurtailments(rows: Curtailment[]): { key: string; rows: Curtailment[] }[] {
  const groups = new Map<string, Curtailment[]>();
  for (const r of rows) {
    const key = r.failures ? `d${r.device_id}` : `${r.site_id}|${r.mode}|${r.pct}`;
    groups.set(key, [...(groups.get(key) ?? []), r]);
  }
  return [...groups].map(([key, g]) => ({ key, rows: g }));
}

const oldest = (rows: Curtailment[]) => rows.map((r) => r.refreshed_at).reduce((a, b) => (Date.parse(a) < Date.parse(b) ? a : b));

function Curtailments({ siteId }: { siteId: number | undefined }) {
  const { t, i18n } = useTranslation();
  const list = useCurtailments(siteId);
  const [open, setOpen] = useState<string | null>(null);
  const groups = groupCurtailments(list.data ?? []);
  const lang = i18n.language;
  const cells = (r: Curtailment, at: string) => (
    <>
      <td className="py-1">{pctText(formatNum(r.pct, lang, 0), lang)}</td>
      <td className="py-1">{t(`control.modes.${r.mode}`)}</td>
      <td className="py-1">{formatTime(at, lang)}</td>
    </>
  );
  return (
    <section aria-label={t("control.active")} className="card p-4 text-sm">
      <h2 className="mb-2 font-semibold">{t("control.active")}</h2>
      <LoadError queries={list.data ? [list] : []} />
      {!list.data ? (
        <NoData query={list} />
      ) : groups.length === 0 ? (
        <p className="text-muted">{t("control.noActive")}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="tabular w-full text-left">
            <thead className="text-muted">
              <tr>
                <th>{t("control.device")}</th>
                <th>{t("device.setpoint")}</th>
                <th>{t("control.mode")}</th>
                <th>{t("control.refreshed")}</th>
              </tr>
            </thead>
            <tbody>
              {groups.map(({ key, rows }) => (
                <Fragment key={key}>
                  {rows.length > 1 ? (
                    <tr className="border-t border-border">
                      <td className="py-1">
                        <button type="button" className="underline" aria-expanded={open === key} onClick={() => setOpen(open === key ? null : key)}>
                          <span aria-hidden="true">{open === key ? "▾ " : "▸ "}</span>
                          {t("control.nDevices", { n: rows.length })}
                        </button>
                      </td>
                      {cells(rows[0]!, oldest(rows))}
                    </tr>
                  ) : null}
                  {rows.length === 1 || open === key
                    ? rows.map((r) => (
                        <tr key={r.device_id} className={`border-t border-border ${r.failures ? "text-fault" : ""}`}>
                          <td className={`py-1 ${rows.length > 1 ? "pl-5" : ""}`}>{r.device}</td>
                          {cells(r, r.refreshed_at)}
                        </tr>
                      ))
                    : null}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function History({ siteId, onTrack }: { siteId: number | undefined; onTrack: (id: number) => void }) {
  const { t, i18n } = useTranslation();
  const list = useCommands(siteId ? { site_id: String(siteId), limit: "20" } : { limit: "20" }, 15_000);
  const items = list.data?.items ?? [];
  return (
    <section aria-label={t("control.history")} className="card p-4 text-sm">
      <h2 className="mb-2 font-semibold">{t("control.history")}</h2>
      {!list.data ? (
        <NoData query={list} />
      ) : items.length === 0 ? (
        <p className="text-muted">{t("common.empty")}</p>
      ) : (
        <ul className="divide-y divide-border">
          {items.map((c) => (
            <li key={c.id} className="flex flex-wrap gap-2 py-1">
              <button type="button" className="underline" onClick={() => onTrack(c.id)}>
                #{c.id}
              </button>
              <span>{formatTime(c.created_at, i18n.language)}</span>
              <span>{describe(c, t, i18n.language)}</span>
              <span className={statusClass(c.status)}>{t(`control.status.${c.status}`)}</span>
              <span className="text-muted">{c.requested_by}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
