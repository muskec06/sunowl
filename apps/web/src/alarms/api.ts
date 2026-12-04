import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

export type Severity = "critical" | "warning" | "info";
export const SEVERITIES: Severity[] = ["critical", "warning", "info"];
export type AlarmState = "active" | "open" | "acked" | "closed" | "all";
export const STATES: AlarmState[] = ["active", "open", "acked", "closed", "all"];

export interface Alarm {
  id: number;
  ts: string;
  site_id: number | null;
  site: string | null;
  device_id: number | null;
  device: string | null;
  severity: Severity;
  code: string | null;
  message: string;
  cleared_at: string | null;
  ack_at: string | null;
  ack_by: string | null;
  repeats: number;
  notes: { ts: string; by: string; text: string }[];
  maintenance?: boolean; // opened during maintenance / mute: not notified
}

export interface SiteAlarmCount {
  site_id: number;
  critical: number;
  warning: number;
  info: number;
  unacked: number;
}

export interface AlarmFilter {
  site?: number;
  severity: Severity[];
  state: AlarmState;
}

export function alarmQuery(f: AlarmFilter): URLSearchParams {
  const q = new URLSearchParams({ state: f.state });
  if (f.site !== undefined) q.set("site_id", String(f.site));
  if (f.severity.length && f.severity.length < SEVERITIES.length) q.set("severity", f.severity.join(","));
  return q;
}

export function useAlarms(f: AlarmFilter) {
  const q = alarmQuery(f);
  return useInfiniteQuery({
    queryKey: ["alarms", "list", q.toString()],
    queryFn: ({ pageParam }) => {
      const p = new URLSearchParams(q);
      p.set("limit", "100");
      if (pageParam) p.set("before_id", String(pageParam));
      return api<{ items: Alarm[]; next_before_id: number | null }>(`/alarms?${p}`);
    },
    initialPageParam: 0,
    getNextPageParam: (last) => last.next_before_id ?? undefined,
    refetchInterval: 15_000,
  });
}

export function useAlarmSummary() {
  return useQuery({
    queryKey: ["alarms", "summary"],
    queryFn: () => api<SiteAlarmCount[]>("/alarms/summary"),
    refetchInterval: 30_000,
  });
}

export function useAlarmAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (a: { id: number; kind: "ack" } | { id: number; kind: "note"; text: string }) =>
      a.kind === "ack"
        ? api<Alarm>(`/alarms/${a.id}/ack`, { method: "POST" })
        : api<Alarm>(`/alarms/${a.id}/notes`, { method: "POST", body: { text: a.text } }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["alarms"] }),
  });
}
