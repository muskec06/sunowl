import { useTranslation } from "react-i18next";

export type DeviceStatus = "online" | "warning" | "fault" | "offline" | "unknown";

// Colour + distinct glyph + text: readable without colour vision.
const STYLE: Record<DeviceStatus, { glyph: string; cls: string }> = {
  online: { glyph: "●", cls: "text-ok border-ok/40 bg-ok/10" },
  warning: { glyph: "▲", cls: "text-warn border-warn/40 bg-warn/10" },
  fault: { glyph: "■", cls: "text-fault border-fault/40 bg-fault/10" },
  offline: { glyph: "○", cls: "text-offline border-offline/40 bg-offline/10" },
  unknown: { glyph: "?", cls: "text-muted border-border bg-surface-2" },
};

export function normalizeStatus(s: string | null | undefined): DeviceStatus {
  return s && s in STYLE ? (s as DeviceStatus) : "unknown";
}

export function StatusBadge({ status }: { status: string | null | undefined }) {
  const { t } = useTranslation();
  const s = normalizeStatus(status);
  const { glyph, cls } = STYLE[s];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-medium ${cls}`}
      data-status={s}
    >
      <span aria-hidden="true">{glyph}</span>
      {t(`status.${s}`)}
    </span>
  );
}
