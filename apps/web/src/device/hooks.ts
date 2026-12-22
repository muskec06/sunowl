import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";
import type { Device, EventPage, Setpoint } from "../api/types";

export function useDevice(id: number) {
  return useQuery({ queryKey: ["device", id], queryFn: () => api<Device>(`/devices/${id}`), refetchInterval: 10_000 });
}

export function useSetpoint(id: number) {
  return useQuery({
    queryKey: ["device-setpoint", id],
    queryFn: () => api<Setpoint>(`/devices/${id}/setpoint`),
    refetchInterval: 30_000,
  });
}

export function useDeviceEvents(id: number) {
  return useQuery({
    queryKey: ["device-events", id],
    queryFn: () => api<EventPage>(`/events?device_id=${id}&limit=20`),
    refetchInterval: 30_000,
  });
}

/** Code -> text tables of the device profile (state, alarm, model …); static per profile. */
export function useProfileEnums(profile: string | undefined, lang: string) {
  const l = lang.startsWith("tr") ? "tr" : "en";
  return useQuery({
    queryKey: ["profile-enums", profile, l],
    queryFn: () => api<Record<string, Record<string, string>>>(`/profiles/${profile}/enums?lang=${l}`),
    enabled: !!profile,
    staleTime: Number.POSITIVE_INFINITY,
  });
}

export function useProfileStrings(profile: string | undefined) {
  return useQuery({
    queryKey: ["profile-strings", profile],
    queryFn: () => api<Record<string, string>>(`/profiles/${profile}/strings`),
    enabled: !!profile,
    staleTime: Number.POSITIVE_INFINITY,
  });
}
