import type { ReactNode } from "react";

interface Props {
  label: string;
  value: string;
  hint?: ReactNode;
  tone?: "default" | "ok" | "warn" | "fault";
}

const TONE = { default: "text-fg", ok: "text-ok", warn: "text-warn", fault: "text-fault" } as const;

export function KpiCard({ label, value, hint, tone = "default" }: Props) {
  return (
    <section className="rounded-xl border border-border bg-surface p-4 shadow-sm" aria-label={label}>
      <h3 className="text-sm font-medium text-muted">{label}</h3>
      <p className={`tabular mt-1 text-2xl leading-tight sm:text-3xl xl:text-kpi font-semibold ${TONE[tone]}`}>{value}</p>
      {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </section>
  );
}
