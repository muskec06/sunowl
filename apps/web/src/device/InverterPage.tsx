import { Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import type { Severity } from "../alarms/api";
import { SeverityBadge } from "../alarms/SeverityBadge";
import { ApiError } from "../api/client";
import type { Setpoint } from "../api/types";
import { usePageTitle } from "../components/title";
import { formatNum, formatSi, formatTime, pctText } from "../components/format";
import { LoadError, NoData, hasFailed } from "../components/LoadError";
import { KpiCard } from "../components/KpiCard";
import { StatusBadge } from "../components/StatusBadge";
import { useSites } from "../fleet/hooks";
import { LiveIndicator } from "../live/LiveIndicator";
import { useLive } from "../live/useLive";
import { StringGrid } from "./StringGrid";
import { useDevice, useDeviceEvents, useProfileEnums, useProfileStrings, useSetpoint } from "./hooks";
import { openStringAlarms, stringGrid } from "./strings";
import {
  AC_POINTS,
  ENERGY_POINTS,
  STATE_POINTS,
  THERMAL_POINTS,
  dcInputs,
  formatPoint,
  isVendor,
  stringInputs,
} from "./points";

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card min-w-0 p-4" aria-label={title}>
      <h2 className="mb-3 font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function ValueList({ entries }: { entries: [label: string, value: string][] }) {
  return (
    <dl className="tabular grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
      {entries.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted">{k}</dt>
          <dd className="text-right">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function SetpointView({ sp }: { sp: Setpoint }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const pct = (v: number | null) => (v === null ? "—" : pctText(formatNum(v, lang, 0), lang));
  const mismatch = sp.target_pct !== null && sp.actual_pct !== null && Math.abs(sp.target_pct - sp.actual_pct) > 1;
  return (
    <div className="space-y-2">
      <ValueList
        entries={[
          [
            t("device.target"),
            sp.target_pct === null ? t("device.targetNone") : `${pct(sp.target_pct)}${sp.target_status ? ` · ${i18n.exists(`control.status.${sp.target_status}`) ? t(`control.status.${sp.target_status}`) : sp.target_status}` : ""}`,
          ],
          [t("device.actual"), pct(sp.actual_pct)],
        ]}
      />
      {mismatch ? (
        <p role="alert" className="text-sm text-warn">
          <span aria-hidden="true">▲ </span>
          {t("device.mismatch")}
        </p>
      ) : null}
      {sp.target_at ? <p className="text-xs text-muted">{formatTime(sp.target_at, lang)}</p> : null}
    </div>
  );
}

export function InverterPage({ deviceId, socket }: { deviceId: number; socket?: (url: string) => WebSocket }) {
  const { t, i18n } = useTranslation();
  const lang = i18n.language;
  const device = useDevice(deviceId);
  const setpoint = useSetpoint(deviceId);
  const events = useDeviceEvents(deviceId);
  const sites = useSites();
  const siteIds = useMemo(() => (device.data ? [device.data.site_id] : []), [device.data]);
  const live = useLive(siteIds, socket);
  usePageTitle(device.data?.name);
  const enums = useProfileEnums(device.data?.profile, lang).data;
  const stringMap = useProfileStrings(device.data?.profile);

  if (device.error instanceof ApiError && device.error.status === 404) {
    return <p role="alert">{t("device.notFound")}</p>;
  }
  const d = device.data;
  if (!d) return hasFailed(device) ? <LoadError queries={[device]} /> : <p className="text-muted">{t("common.loading")}</p>;

  const l = live.devices.get(d.id);
  const values: Record<string, unknown> = { ...(d.last_values ?? {}) };
  if (l) {
    for (const k of ["ac_power_w", "energy_day_wh", "state", "alarm", "temp_inverter_c"] as const) {
      if (l[k] !== null && l[k] !== undefined) values[k] = l[k];
    }
  }
  const status = l?.status ?? d.status;
  const lastSeen = l?.last_seen ?? d.last_seen;
  const site = sites.data?.find((s) => s.id === d.site_id);
  const fmt = { si: (v: number, u: string) => formatSi(v, u, lang), num: (v: number, n: number) => formatNum(v, lang, n), pct: (v: string) => pctText(v, lang) };
  const label = (name: string) => (i18n.exists(`points.${name}`) ? t(`points.${name}`) : name);
  const show = (names: string[]) =>
    names.filter((n) => n in values).map((n): [string, string] => [label(n), formatPoint(n, values[n], fmt, enums)]);
  /** Board flags are 0/1; anything else (0xFFFF) means the device does not report them. */
  const vendorText = (n: string) =>
    n.endsWith("_present")
      ? values[n] === 1
        ? t("common.yes")
        : values[n] === 0
          ? t("common.no")
          : "—"
      : formatPoint(n, values[n], fmt, enums);
  const power = typeof values.ac_power_w === "number" ? values.ac_power_w : null;
  const dc = dcInputs(values);
  const strings = stringInputs(values);
  const grid = stringGrid(values, stringMap.data ?? {}, openStringAlarms(events.data?.items ?? []));
  const hasGrid = grid.some((r) => r.cells.some((c) => c.current !== null));
  const vendor = Object.keys(values).filter(isVendor).sort();
  const identity = Object.entries(d.static_info ?? {}).map(([k, v]): [string, string] => [
    label(k),
    formatPoint(k, v, fmt, enums),
  ]);

  return (
    <div className="space-y-6">
      <header>
        <Link to="/sites/$siteId" params={{ siteId: String(d.site_id) }} className="text-sm text-muted hover:text-fg">
          {t("device.back", { site: site?.code ?? "…" })}
        </Link>
        <div className="mt-1 flex flex-wrap items-center gap-3">
          <h1 className="text-xl font-semibold">{d.name}</h1>
          <StatusBadge status={status} />
          {live.state === "closed" ? <LiveIndicator state={live.state} /> : null}
        </div>
        <Link
          to="/charts"
          search={{ site: d.site_id, devices: String(d.id) }}
          className="mt-1 inline-block text-sm text-accent hover:underline"
        >
          {t("nav.charts")} →
        </Link>
        <p className="text-sm text-muted">
          {t("device.gateway", { gw: d.gateway, slave: d.slave_id })} ·{" "}
          {t("device.lastSeen", { time: formatTime(lastSeen, lang) })}
        </p>
      </header>
      <LoadError queries={[device, setpoint, events]} />

      <section className="grid grid-cols-2 gap-3 lg:grid-cols-4" aria-label="KPI">
        <KpiCard
          label={label("ac_power_w")}
          value={formatSi(power, "W", lang)}
          hint={t("device.nominal", {
            kw: formatSi(d.nominal_kw * 1000, "W", lang),
            pct: power !== null && d.nominal_kw ? Math.round((power / (d.nominal_kw * 1000)) * 100) : 0,
          })}
        />
        <KpiCard label={label("energy_day_wh")} value={formatPoint("energy_day_wh", values.energy_day_wh, fmt)} />
        <KpiCard label={label("temp_inverter_c")} value={formatPoint("temp_inverter_c", values.temp_inverter_c, fmt)} />
        <KpiCard
          label={label("iso_resistance_mohm")}
          value={formatPoint("iso_resistance_mohm", values.iso_resistance_mohm, fmt)}
        />
      </section>

      <div className="grid gap-6 lg:grid-cols-2 xl:grid-cols-3">
        <Panel title={t("device.ac")}>
          <ValueList entries={show(AC_POINTS)} />
        </Panel>
        <Panel title={t("device.stateTitle")}>
          <ValueList entries={show([...STATE_POINTS, ...THERMAL_POINTS.slice(1)])} />
        </Panel>
        <Panel title={t("device.setpoint")}>
          {setpoint.data ? <SetpointView sp={setpoint.data} /> : <NoData query={setpoint} />}
        </Panel>
        <Panel title={t("device.dc")}>
          <table className="tabular w-full text-sm">
            <thead className="text-muted">
              <tr>
                <th scope="col" className="text-left font-medium">{t("device.input")}</th>
                <th scope="col" className="text-right font-medium">{t("points.power")}</th>
                <th scope="col" className="text-right font-medium">{t("points.voltage")}</th>
                <th scope="col" className="text-right font-medium">{t("points.current")}</th>
                <th scope="col" className="text-right font-medium">{t("points.status")}</th>
              </tr>
            </thead>
            <tbody>
              {dc.map((i) => (
                <tr key={i.n} className="border-t border-border">
                  <th scope="row" className="py-1 text-left font-normal">DC{i.n}</th>
                  <td className="text-right">{formatPoint(`dc${i.n}_power_w`, i.power, fmt)}</td>
                  <td className="text-right">{formatPoint(`dc${i.n}_voltage_v`, i.voltage, fmt)}</td>
                  <td className="text-right">{formatPoint(`dc${i.n}_current_a`, i.current, fmt)}</td>
                  <td className="text-right">{formatPoint(`dc${i.n}_state`, i.state, fmt, enums)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {hasGrid ? (
            <>
              <h3 className="mt-4 mb-2 text-sm font-medium">{t("device.strings")}</h3>
              <StringGrid rows={grid} />
            </>
          ) : strings.length > 0 ? (
            <>
              <h3 className="mt-4 mb-2 text-sm font-medium">{t("device.strings")}</h3>
              <ValueList
                entries={strings.map((s): [string, string] => [
                  `S${s.n}`,
                  `${formatPoint(`string${s.n}_voltage_v`, s.voltage, fmt)} · ${formatPoint(`string${s.n}_current_a`, s.current, fmt)}`,
                ])}
              />
            </>
          ) : null}
        </Panel>
        <Panel title={t("device.identity")}>
          <ValueList entries={[...identity, [t("device.profile"), d.profile]]} />
          <h3 className="mt-4 mb-2 text-sm font-medium">{label("energy_total_wh")}</h3>
          <ValueList entries={show(ENERGY_POINTS)} />
        </Panel>
        <Panel title={t("device.events")}>
          {!events.data ? (
            <NoData query={events} />
          ) : events.data.items.length ? (
            <ul className="space-y-2 text-sm">
              {events.data.items.map((e) => (
                <li key={e.id} className="flex gap-2">
                  <span className={e.cleared_at ? "opacity-60" : ""}>
                    <SeverityBadge severity={e.severity as Severity} />
                  </span>
                  <span>
                    <span className="block">{e.message || e.code}</span>
                    <span className="text-xs text-muted">
                      {formatTime(e.ts, lang)}
                      {e.cleared_at ? ` · ${t("alarms.closedAt", { at: formatTime(e.cleared_at, lang) })}` : ""}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted">{t("device.noEvents")}</p>
          )}
        </Panel>
      </div>

      {vendor.length > 0 ? (
        <details className="card p-4">
          <summary className="cursor-pointer font-semibold">
            {t("device.vendor")} ({vendor.length})
          </summary>
          <div className="mt-3 max-w-xl">
            <ValueList entries={vendor.map((n): [string, string] => [label(n), vendorText(n)])} />
          </div>
        </details>
      ) : null}
    </div>
  );
}
