import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FakeWebSocket } from "../test/fakeWs";
import { useLive, wsUrl } from "./useLive";

describe("useLive", () => {
  beforeEach(() => {
    FakeWebSocket.instances = [];
    vi.useFakeTimers();
  });
  afterEach(() => vi.useRealTimers());

  it("builds the ws url behind the /api prefix", () => {
    expect(wsUrl({ protocol: "https:", host: "x.io" })).toBe("wss://x.io/api/ws");
    expect(wsUrl({ protocol: "http:", host: "h:1" })).toBe("ws://h:1/api/ws");
  });

  it("subscribes, follows snapshot + delta, reconnects with backoff and closes on unmount", () => {
    const { result, unmount } = renderHook(() => useLive([2, 1], FakeWebSocket.factory));
    const ws = FakeWebSocket.last();
    act(() => ws.open());
    expect(ws.sent).toEqual([{ subscribe: [1, 2] }]);
    expect(result.current.state).toBe("connecting");
    act(() =>
      ws.push({
        type: "snapshot",
        sites: [1],
        devices: { "7": { site_id: 1, status: "online", ac_power_w: 5, energy_day_wh: 1 } },
      }),
    );
    expect(result.current.state).toBe("live");
    act(() => ws.push({ type: "delta", ts: "", devices: { "7": { ac_power_w: 6 } } }));
    expect(result.current.devices.get(7)?.ac_power_w).toBe(6);

    act(() => ws.close()); // server went away
    expect(result.current.state).toBe("closed");
    act(() => void vi.advanceTimersByTime(999));
    expect(FakeWebSocket.instances).toHaveLength(1);
    act(() => void vi.advanceTimersByTime(1));
    expect(FakeWebSocket.instances).toHaveLength(2);
    const ws2 = FakeWebSocket.last();
    act(() => ws2.open());
    expect(ws2.sent).toEqual([{ subscribe: [1, 2] }]);

    unmount();
    expect(ws2.closed).toBe(true);
    act(() => void vi.advanceTimersByTime(60_000));
    expect(FakeWebSocket.instances).toHaveLength(2); // no reconnect after unmount
  });

  it("does nothing without sites", () => {
    renderHook(() => useLive([], FakeWebSocket.factory));
    expect(FakeWebSocket.instances).toHaveLength(0);
  });
});
