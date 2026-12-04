import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { normalizeStatus } from "../components/StatusBadge";
import { pctText } from "../components/format";
import { type Cell, type HeatRow, RAMP_COLORS, pctColor } from "./heatmap";

type Mode = "power" | "status";

const STATUS_CLS: Record<string, string> = {
  online: "bg-ok text-white",
  warning: "bg-warn text-black",
  fault: "bg-fault text-white",
  offline: "bg-surface-2 text-muted border border-dashed border-offline",
  unknown: "bg-surface-2 text-muted",
};
const STATUS_GLYPH: Record<string, string> = { online: "", warning: "▲", fault: "■", offline: "○", unknown: "?" };

function CellView({ cell, mode }: { cell: Cell; mode: Mode }) {
  const { t, i18n } = useTranslation();
  const status = normalizeStatus(cell.status);
  const value = cell.pct !== null ? pctText(Math.round(cell.pct * 100), i18n.language) : t(`status.${status}`);
  const usePower = mode === "power" && cell.pct !== null;
  const style = usePower ? { background: pctColor(cell.pct!), color: cell.pct! >= 0.67 ? "#111" : "#fff" } : undefined;
  return (
    <Link
      to="/devices/$deviceId"
      params={{ deviceId: String(cell.id) }}
      aria-label={t("site.cell", { name: cell.name, value })}
      title={t("site.cell", { name: cell.name, value })}
      data-outlier={cell.outlier || undefined}
      style={style}
      className={`tabular relative flex h-10 min-w-10 items-center justify-center rounded-md text-xs font-medium ${
        usePower ? "" : STATUS_CLS[status]
      } ${cell.outlier ? "ring-2 ring-fault ring-offset-2 ring-offset-surface" : ""}`}
    >
      {cell.label}
      {!usePower && STATUS_GLYPH[status] ? (
        <span aria-hidden="true" className="absolute top-0 right-0.5 text-[9px]">
          {STATUS_GLYPH[status]}
        </span>
      ) : null}
      {cell.outlier ? (
        <span aria-hidden="true" className="absolute -top-1.5 -left-1 text-[10px] text-fault">
          ▼
        </span>
      ) : null}
    </Link>
  );
}

export function Heatmap({ rows }: { rows: HeatRow[] }) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<Mode>("power");
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-3 text-sm" role="radiogroup" aria-label={t("site.mode")}>
        <span className="text-muted">{t("site.mode")}:</span>
        {(["power", "status"] as const).map((m) => (
          <button
            key={m}
            type="button"
            role="radio"
            aria-checked={mode === m}
            onClick={() => setMode(m)}
            className={`rounded-full border px-3 py-0.5 ${mode === m ? "border-accent text-fg" : "border-border text-muted"}`}
          >
            {t(m === "power" ? "site.modePower" : "site.modeStatus")}
          </button>
        ))}
        {mode === "power" ? (
          <span className="flex items-center gap-1 text-xs text-muted" aria-hidden="true">
            {t("site.legendLow")}
            {RAMP_COLORS.map((c) => (
              <span key={c} className="inline-block h-3 w-4" style={{ background: c }} />
            ))}
            {t("site.legendHigh")}
          </span>
        ) : null}
      </div>
      <div className="space-y-2 overflow-x-auto pb-1">
        {rows.map((r) => (
          <div key={r.group} className="flex items-center gap-2">
            <span className="w-24 shrink-0 truncate text-xs text-muted" title={r.group}>
              {r.group}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {r.cells.map((c) => (
                <CellView key={c.id} cell={c} mode={mode} />
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
