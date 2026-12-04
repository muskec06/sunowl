import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Device, GatewayHealth, SitePower, SiteReactive, SiteSummary } from "../api/types";
import { startOfDay } from "../components/time";

export function useSiteSummary(siteId: number) {
  return useQuery({
    queryKey: ["site-summary", siteId],
    queryFn: () => api<SiteSummary>(`/sites/${siteId}/summary`),
    refetchInterval: 30_000,
  });
}

export function useSiteDevices(siteId: number) {
  return useQuery({
    queryKey: ["site-devices", siteId],
    queryFn: () => api<Device[]>(`/sites/${siteId}/devices`),
    staleTime: 5 * 60_000,
  });
}

export function useGateways(siteId: number) {
  return useQuery({
    queryKey: ["site-gateways", siteId],
    queryFn: () => api<GatewayHealth[]>(`/sites/${siteId}/gateways`),
    refetchInterval: 30_000,
  });
}

/** Today's site power curve (Europe/Istanbul day). */
export function useTodayPower(siteId: number) {
  return useQuery({
    queryKey: ["site-power-today", siteId],
    queryFn: () => {
      const now = new Date();
      const q = new URLSearchParams({ from: startOfDay(now).toISOString(), to: now.toISOString() });
      return api<SitePower>(`/sites/${siteId}/power?${q}`);
    },
    refetchInterval: 60_000,
  });
}

/** Month-to-date reactive ratios against the site's penalty limits (ek/04a2). */
export function useSiteReactive(siteId: number) {
  return useQuery({
    queryKey: ["site-reactive", siteId],
    queryFn: () => api<SiteReactive>(`/sites/${siteId}/reactive`),
    refetchInterval: 15 * 60_000,
  });
}
