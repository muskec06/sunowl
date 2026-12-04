import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

export type CmdType =
  | "set_power"
  | "reset_power"
  | "remote_on"
  | "remote_off"
  | "reset_alarms"
  | "set_reactive"
  | "set_power_factor"
  | "reset_reactive"; // reactive types: listed and labelled; the form comes in ek/04b2
export const CMD_TYPES: CmdType[] = ["set_power", "reset_power", "remote_on", "remote_off", "reset_alarms"];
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
  params: { pct?: number; reason?: string; until?: string };
  status: string;
  approval_required: boolean;
  approved_by: string | null;
  approved_at: string | null;
  expires_at: string | null;
  attempts: number;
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
    queryFn: () => api<Curtailment[]>(`/curtailments${siteId ? `?site_id=${siteId}` : ""}`),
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
