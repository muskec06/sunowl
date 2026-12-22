import { useTranslation } from "react-i18next";
import type { Severity } from "./api";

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
