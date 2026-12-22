import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

export type RuleKind = "schedule" | "price";
export type PresetName = "high" | "med" | "low";

export type HolidayMode = "any" | "skip" | "only";

export interface Tier {
  max_price: number;
  preset?: PresetName | null;
  pct?: number | null;
}

/** ScheduleRule / PriceRule fields (sunowl/curtail), name and enabled live on the rule row. */
export interface RuleSpec {
  days?: number[];
  start?: string;
  end?: string;
  sites?: string[];
  tags?: string[];
  preset?: PresetName | null;
  pct?: number | null;
  holidays?: HolidayMode;
  valid_from?: string | null;
  valid_to?: string | null;
  except_dates?: string[];
  tiers?: Tier[];
  hysteresis?: number;
  min_hold_h?: number;
  priority?: number;
}

export interface RuleBody {
  kind: RuleKind;
  name: string;
  enabled: boolean;
  spec: RuleSpec;
}

export interface Rule extends RuleBody {
  id: number;
  updated_at: string;
  updated_by: string;
}

export interface Band {
  start: string;
  end: string;
  min_pct: number;
  max_pct: number;
  devices: number;
  rules: string[];
}

export interface SitePlan {
  site_id: number;
  code: string;
  auto_curtail: boolean;
  devices: number;
  bands: Band[];
}

export interface Plan {
  start: string;
  end: string;
  prices: { ts: string; price: number; source: string }[];
  sites: SitePlan[];
  invalid_rules: string[];
}

export function usePlan(hours: number) {
  return useQuery({ queryKey: ["plan", hours], queryFn: () => api<Plan>(`/curtail/plan?hours=${hours}`) });
}

export interface Holiday {
  day: string; // YYYY-MM-DD
  name: string;
}

export function useHolidays() {
  return useQuery({ queryKey: ["holidays"], queryFn: () => api<Holiday[]>("/holidays") });
}

export function useHolidayAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { add: Holiday[] } | { remove: string }) =>
      "add" in a ? api<Holiday[]>("/holidays", { method: "POST", body: { days: a.add } }) : api<Holiday[]>(`/holidays/${a.remove}`, { method: "DELETE" }),
    onSuccess: (days) => {
      qc.setQueryData(["holidays"], days);
      void qc.invalidateQueries({ queryKey: ["plan"] });
    },
  });
}

export function useRules() {
  return useQuery({ queryKey: ["curtail-rules"], queryFn: () => api<Rule[]>("/curtail/rules") });
}

export type RuleAction =
  | { kind: "create"; body: RuleBody }
  | { kind: "update"; id: number; body: RuleBody }
  | { kind: "delete"; id: number }
  | { kind: "auto"; siteId: number; enabled: boolean };

export function useRuleAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: RuleAction) => {
      switch (a.kind) {
        case "create":
          return api<unknown>("/curtail/rules", { method: "POST", body: a.body });
        case "update":
          return api<unknown>(`/curtail/rules/${a.id}`, { method: "PUT", body: a.body });
        case "delete":
          return api<unknown>(`/curtail/rules/${a.id}`, { method: "DELETE" });
        case "auto":
          return api<unknown>(`/sites/${a.siteId}/auto-curtail`, { method: "PUT", body: { enabled: a.enabled } });
      }
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ["curtail-rules"] });
      void qc.invalidateQueries({ queryKey: ["plan"] });
    },
  });
}

/** "0:0, 500:low, 1000:med" <-> tiers. A number after ':' is a %, a word is a preset. */
export function parseTiers(text: string): Tier[] | null {
  const parts = text.split(",").map((p) => p.trim()).filter(Boolean);
  if (!parts.length) return null;
  const out: Tier[] = [];
  for (const p of parts) {
    const m = /^(-?\d+(?:\.\d+)?)\s*:\s*(high|med|low|\d+(?:\.\d+)?)$/.exec(p);
    if (!m) return null;
    const lvl = m[2]!;
    out.push(/^\d/.test(lvl) ? { max_price: Number(m[1]), pct: Number(lvl) } : { max_price: Number(m[1]), preset: lvl as PresetName });
  }
  return out;
}

export function formatTiers(tiers: Tier[] | undefined): string {
  return (tiers ?? []).map((t) => `${t.max_price}:${t.pct ?? t.preset}`).join(", ");
}

/** Setpoint step series for one site: 100 % outside bands, min % inside. */
export function setpointSteps(site: SitePlan, start: string, end: string): [string, number][] {
  const out: [string, number][] = [[start, 100]];
  for (const b of site.bands) {
    out.push([b.start, b.min_pct], [b.end, 100]);
  }
  out.push([end, 100]);
  return out;
}

export interface Impact {
  site: string;
  curtailed_kwh: number;
  lost_try: number;
  avoided_try: number;
  net_try: number;
  unpriced_kwh: number;
}

export interface DryRunResult {
  start: string;
  end: string;
  total: Impact;
  sites: Impact[];
  hourly: { ts: string; kwh: number; price: number | null }[];
  no_profile: string[];
  auto_only: boolean;
}

export interface DryRunQuery {
  day: string;
  days: number;
  autoOnly: boolean;
}

export function useDryRun(q: DryRunQuery | null) {
  return useQuery({
    queryKey: ["dryrun", q],
    enabled: q !== null,
    queryFn: () => api<DryRunResult>(`/curtail/dryrun?day=${q!.day}&days=${q!.days}&auto_only=${q!.autoOnly}`),
  });
}
