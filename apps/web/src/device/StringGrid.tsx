import { useTranslation } from "react-i18next";
import { formatNum, pctText } from "../components/format";
import type { MpptRow, StringLevel } from "./strings";

const CELL: Record<StringLevel, string> = {
  ok: "border-border",
  low: "border-warn text-warn",
  open: "border-fault text-fault font-semibold",
  idle: "border-border text-muted",
};

/** MPPT x string currents, colored against the MPPT median. */
export function StringGrid({ rows }: { rows: MpptRow[] }) {
  const { t, i18n } = useTranslation();
  const n = (v: number | null, d: number) => (v === null ? "—" : formatNum(v, i18n.language, d));
  return (
    <div role="table" aria-label={t("device.stringGrid")} className="space-y-1 text-sm">
      {rows.map((r) => (
        <div role="row" key={r.mppt} className="flex flex-wrap items-center gap-1">
          <span role="rowheader" className="w-24 text-xs text-muted">
            MPPT {r.mppt} · {n(r.median, 1)} A
          </span>
          {r.cells.map((c) => (
            <span
              role="cell"
              key={c.name}
              title={c.pct === null ? undefined : pctText(n(c.pct, 0), i18n.language)}
              aria-label={`${c.name} ${t(`device.string.${c.level}`)}`}
              className={`w-16 rounded-md border px-1 py-0.5 text-center ${CELL[c.level]}`}
            >
              <span className="block text-xs">{c.name}</span>
              {n(c.current, 1)}
            </span>
          ))}
        </div>
      ))}
    </div>
  );
}
