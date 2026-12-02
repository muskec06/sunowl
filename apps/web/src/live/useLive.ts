import { useEffect, useRef, useState } from "react";
import { API_PREFIX } from "../api/client";
import { type LiveMap, type ServerMessage, applyMessage } from "./store";

export type LiveState = "connecting" | "live" | "closed";

export function wsUrl(loc: Pick<Location, "protocol" | "host"> = window.location): string {
  return `${loc.protocol === "https:" ? "wss" : "ws"}://${loc.host}${API_PREFIX}/ws`;
}

/**
 * Subscribe to live device summaries of the given sites. Reconnects with backoff (1 s → 30 s);
 * every (re)connect re-subscribes and gets a fresh snapshot, so missed deltas never accumulate.
 */
export function useLive(siteIds: number[], factory: (url: string) => WebSocket = (u) => new WebSocket(u)) {
  const [devices, setDevices] = useState<LiveMap>(() => new Map());
  const [state, setState] = useState<LiveState>("connecting");
  const key = [...siteIds].sort((a, b) => a - b).join(",");
  const factoryRef = useRef(factory);

  useEffect(() => {
    if (!key) return;
    const sites = key.split(",").map(Number);
    let ws: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let attempt = 0;
    let stopped = false;

    const connect = () => {
      setState("connecting");
      ws = factoryRef.current(wsUrl());
      ws.onopen = () => ws?.send(JSON.stringify({ subscribe: sites }));
      ws.onmessage = (ev: MessageEvent<string>) => {
        const msg = JSON.parse(ev.data) as ServerMessage;
        if (msg.type === "snapshot") {
          attempt = 0;
          setState("live");
        }
        setDevices((prev) => applyMessage(prev, msg));
      };
      ws.onclose = () => {
        setState("closed");
        if (stopped) return;
        const delay = Math.min(30_000, 1000 * 2 ** attempt++);
        timer = setTimeout(connect, delay);
      };
    };
    connect();
    return () => {
      stopped = true;
      clearTimeout(timer);
      ws?.close();
    };
  }, [key]);

  return { devices, state };
}
