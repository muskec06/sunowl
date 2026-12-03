import type { ReactNode } from "react";

interface Props {
  label: string;
  value: string;
  hint?: ReactNode;
  tone?: "default" | "ok" | "warn" | "fault";
  icon?: ReactNode;
}

const TONE = { default: "text-fg", ok: "text-ok", warn: "text-warn", fault: "text-fault" } as const;
const CHIP = {
  default: "text-accent bg-accent/12",
  ok: "text-ok bg-ok/12",
  warn: "text-warn bg-warn/12",
  fault: "text-fault bg-fault/12",
} as const;

export function KpiCard({ label, value, hint, tone = "default", icon }: Props) {
  return (
    <section className="card relative overflow-hidden p-4 sm:p-5" aria-label={label}>
      <div className="flex items-start justify-between gap-2">
        <h3 className="text-sm font-medium text-muted">{label}</h3>
        {icon ? (
          <span aria-hidden className={`inline-flex h-8 w-8 items-center justify-center rounded-lg ${CHIP[tone]}`}>
            {icon}
          </span>
        ) : null}
      </div>
      <p
        className={`tabular mt-2 text-2xl leading-tight font-semibold tracking-tight sm:text-3xl xl:text-kpi ${TONE[tone]}`}
      >
        {value}
      </p>
      {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </section>
  );
}
