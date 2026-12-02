import { useQueries, useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Site, SiteSummary } from "../api/types";

export function useSites() {
  return useQuery({ queryKey: ["sites"], queryFn: () => api<Site[]>("/sites"), staleTime: 5 * 60_000 });
}

/** REST summaries (alarms, gateways); live power/energy come from the WebSocket. */
export function useSiteSummaries(siteIds: number[]) {
  return useQueries({
    queries: siteIds.map((id) => ({
      queryKey: ["site-summary", id],
      queryFn: () => api<SiteSummary>(`/sites/${id}/summary`),
      refetchInterval: 30_000,
    })),
  });
}
