import { useMemo } from "react";
import { useAlarmSummary } from "../alarms/api";
import type { Site, SiteSummary } from "../api/types";
import { hasFailed } from "../components/LoadError";
import { aggregate, mergeSummary } from "../live/store";
import { useLive } from "../live/useLive";
import { useSiteSummaries, useSites } from "./hooks";

/** All sites with their live-merged summaries (overview cards and the site list). */
export function useFleet(socket?: (url: string) => WebSocket) {
  const sites = useSites();
  const list: Site[] = sites.data ?? [];
  const ids = useMemo(() => (sites.data ?? []).map((s) => s.id), [sites.data]);
  const summaries = useSiteSummaries(ids);
  const alarms = useAlarmSummary();
  const live = useLive(ids, socket);
  const perSite = useMemo(() => aggregate(live.devices), [live.devices]);
  const merged: (SiteSummary | undefined)[] = ids.map((id, i) => mergeSummary(summaries[i]?.data, perSite.get(id)));
  const failed = list.filter((_, i) => summaries[i] && hasFailed(summaries[i])).map((s) => s.code);
  return {
    sites,
    list,
    merged,
    alarmCounts: new Map((alarms.data ?? []).map((a) => [a.site_id, a])),
    live: live.state,
    queries: [sites, ...summaries, alarms],
    /** Site codes for the error banner; undefined when all of them failed. */
    failedSites: failed.length && failed.length < list.length ? failed.join(", ") : undefined,
  };
}
