import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";
import { pctText } from "../components/format";

export type CmdType =
  | "set_power"
  | "reset_power"
  | "remote_on"
  | "remote_off"
  | "reset_alarms"
  | "set_reactive"
  | "set_power_factor"
  | "reset_reactive";
export const CMD_TYPES: CmdType[] = [
  "set_power",
  "reset_power",
  "remote_on",
  "remote_off",
  "reset_alarms",
  "set_reactive",
  "set_power_factor",
  "reset_reactive",
];
/** Reactive sign (D-095): negative = over-excited (capacitive injection), positive = under-excited (inductive). */
export type Excitation = "capacitive" | "inductive";
export const signed = (v: number, e: Excitation) => (e === "capacitive" ? -Math.abs(v) : Math.abs(v));
export type Mode = "dynamic" | "permanent";
export const FINAL = new Set(["verified", "partial", "failed", "expired", "rejected", "cancelled"]);
/** Preset limits (D-052): high / medium / low. */
export const PRESETS = { high: 100, medium: 60, low: 30 } as const;

export interface Target {
  devices?: number[];
  site_id?: number;
  tag?: string;
}

export interface CommandBody {
  cmd_type: CmdType;
  target: Target;
  pct?: number;
  mode?: Mode;
  q_pct?: number;
  pf?: number;
  reason?: string;
}

export interface DeviceResult {
  ok: boolean;
  attempts: number;
  error?: string;
  broadcast?: boolean;
  readback?: Record<string, number>;
  power_w?: number;
  ceiling_w?: number;
}

export interface Command {
  id: number;
  created_at: string;
  updated_at: string;
  requested_by: string;
  site_id: number | null;
  device_id: number | null;
  cmd_type: CmdType;
  target: Target;
  mode: Mode | null;
  params: { pct?: number; q_pct?: number; pf?: number; reason?: string; until?: string };
  status: string;
  approval_required: boolean;
  approved_by: string | null;
  approved_at: string | null;
  expires_at: string | null;
  attempts: number;
  scope: { sites: string[]; devices: number; nominal_kw: number; names: string[] };
  result: { ok: number; failed: number; devices: Record<string, DeviceResult>; error?: string } | null;
}

export interface CommandPage {
  items: Command[];
  next_before_id: number | null;
}

export interface Preview {
  devices: number;
  nominal_kw: number;
  sites: { id: number; code: string }[];
  needs_approval: boolean;
  mode: Mode | null;
  limit_kw: number | null;
}

export interface Curtailment {
  device_id: number;
  device: string;
  site_id: number;
  command_id: number | null;
  mode: Mode;
  pct: number;
  set_at: string;
  refreshed_at: string;
  until: string | null;
  failures: number;
  last_error: string | null;
}

const KEY = ["commands"] as const;

export function useCommands(params: Record<string, string>, refetchMs = 5_000) {
  const q = new URLSearchParams(params);
  return useQuery({
    queryKey: [...KEY, "list", params],
    queryFn: () => api<CommandPage>(`/commands?${q}`),
    refetchInterval: refetchMs,
  });
}

/** One command; polls every second until it reaches a final state. */
export function useCommand(id: number | null) {
  return useQuery({
    queryKey: [...KEY, "one", id],
    queryFn: () => api<Command>(`/commands/${id}`),
    enabled: id !== null,
    refetchInterval: (q) => (q.state.data && FINAL.has(q.state.data.status) ? false : 1_000),
  });
}

export function useCurtailments(siteId: number | undefined) {
  return useQuery({
    queryKey: [...KEY, "curtailments", siteId],
    queryFn: () => api<Curtailment[]>(`/curtailments?site_id=${siteId}`),
    enabled: siteId !== undefined,
    refetchInterval: 10_000,
  });
}

export function usePreview() {
  return useMutation({ mutationFn: (body: CommandBody) => api<Preview>("/commands/preview", { method: "POST", body }) });
}

export function useCommandAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { kind: "create"; body: CommandBody } | { kind: "approve" | "reject" | "cancel"; id: number }) =>
      a.kind === "create"
        ? api<Command>("/commands", { method: "POST", body: a.body })
        : api<Command>(`/commands/${a.id}/${a.kind}`, { method: "POST", body: a.kind === "reject" ? {} : undefined }),
    onSuccess: (cmd) => {
      qc.setQueryData([...KEY, "one", cmd.id], cmd);
      void qc.invalidateQueries({ queryKey: [...KEY, "list"] });
    },
  });
}

/** Short parameter text of a command: "%60", "Q %20 (kapasitif)", "cos φ 0,95 (endüktif)". */
export function paramText(
  p: { pct?: number; q_pct?: number; pf?: number },
  t: (k: string) => string,
  lang: string,
): string {
  const n = (v: number, d: number) => new Intl.NumberFormat(lang, { maximumFractionDigits: d }).format(v);
  if (p.pct !== undefined) return pctText(p.pct, lang);
  const exc = (v: number) => (v === 0 || Math.abs(v) === 1 ? "" : ` (${t(`control.exc.${v < 0 ? "capacitive" : "inductive"}`)})`);
  if (p.q_pct !== undefined) return `Q ${pctText(n(Math.abs(p.q_pct), 1), lang)}${exc(p.q_pct)}`;
  if (p.pf !== undefined) return `cos φ ${n(Math.abs(p.pf), 3)}${exc(p.pf)}`;
  return "";
}
