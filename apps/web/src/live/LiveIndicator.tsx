import { useTranslation } from "react-i18next";
import type { LiveState } from "./useLive";

export function LiveIndicator({ state }: { state: LiveState }) {
  const { t } = useTranslation();
  const cls = state === "live" ? "text-ok" : state === "closed" ? "text-warn" : "text-muted";
  return (
    <span className={`text-sm ${cls}`} role="status">
      <span aria-hidden="true">{state === "live" ? "● " : "○ "}</span>
      {t(`overview.${state}`)}
    </span>
  );
}
