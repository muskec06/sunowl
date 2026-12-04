import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../api/client";

/** Maintenance window (code null) or alarm mute (code set), ek/03. */
export interface Maintenance {
  id: number;
  site_id: number;
  gateway_id: number | null;
  device_id: number | null;
  scope: string;
  code: string | null;
  kind: "maintenance" | "mute";
  starts_at: string;
  ends_at: string;
  ended_at: string | null;
  active: boolean;
  reason: string;
  created_by: string;
  created_at: string;
}

export interface MaintenanceBody {
  site_id: number;
  gateway_id?: number;
  device_id?: number;
  code?: string;
  hours: number;
  reason: string;
}

export function useMaintenance(state: "current" | "all", siteId?: number) {
  const q = new URLSearchParams({ state });
  if (siteId !== undefined) q.set("site_id", String(siteId));
  return useQuery({
    queryKey: ["maintenance", state, siteId ?? null],
    queryFn: () => api<Maintenance[]>(`/maintenance?${q}`),
    refetchInterval: 60_000,
  });
}

export function useMaintenanceAction() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (
      a: { kind: "add"; body: MaintenanceBody } | { kind: "end"; id: number },
    ) =>
      a.kind === "add"
        ? api<Maintenance>("/maintenance", { method: "POST", body: a.body })
        : api<Maintenance>(`/maintenance/${a.id}/end`, { method: "POST" }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ["maintenance"] }),
  });
}

/** Site is under (whole-site or partial) maintenance right now. */
export function siteInMaintenance(
  items: Maintenance[] | undefined,
  siteId: number,
): Maintenance | undefined {
  return items?.find(
    (m) => m.site_id === siteId && m.kind === "maintenance" && m.active,
  );
}
