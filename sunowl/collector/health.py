"""Communication health: per-gateway latency/error metrics and comm events (up/down, online/offline)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sunowl.collector.poller import GatewayPoller
from sunowl.collector.worker import DeviceStatus, GatewayWorker
from sunowl.drivers.profile import Group

EventCode = Literal["gateway_down", "gateway_up", "device_offline", "device_online"]


@dataclass(frozen=True)
class CommEvent:
    ts: datetime
    code: EventCode
    gateway: str
    slave: int | None = None

    @property
    def severity(self) -> str:
        return "warning" if self.code in ("gateway_down", "device_offline") else "info"

    @property
    def message(self) -> str:
        target = self.gateway if self.slave is None else f"{self.gateway}/{self.slave}"
        text = {
            "gateway_down": "gateway erişilemiyor",
            "gateway_up": "gateway tekrar erişilebilir",
            "device_offline": "cihaz cevap vermiyor (offline)",
            "device_online": "cihaz tekrar online",
        }[self.code]
        return f"{target}: {text}"


@dataclass(frozen=True)
class GatewayHealth:
    gateway: str
    ts: datetime
    connected: bool
    p50_ms: float | None
    p95_ms: float | None
    error_rate: float
    fast_round_s: float | None
    last_ok_at: datetime | None
    devices_online: int
    devices_offline: int
    devices_unknown: int
    requests: int


def percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile (q in 0..100)."""
    if not values:
        return None
    s = sorted(values)
    k = max(0, min(len(s) - 1, math.ceil(q / 100 * len(s)) - 1))
    return s[k]


@dataclass(frozen=True)
class DeviceComm:
    gateway: str
    slave: int
    status: str  # online|offline|unknown
    consecutive_failures: int
    last_ok_at: datetime | None


class HealthMonitor:
    """Call ``check()`` periodically; it returns new events and refreshes ``snapshot``."""

    def __init__(self, workers: dict[str, GatewayWorker], pollers: dict[str, GatewayPoller]) -> None:
        self.workers = workers
        self.pollers = pollers
        self._gw_up: dict[str, bool] = {}
        self._dev: dict[tuple[str, int], DeviceStatus] = {}
        self.snapshot: dict[str, GatewayHealth] = {}
        self.devices: list[DeviceComm] = []

    def check(self, now: datetime | None = None) -> list[CommEvent]:
        now = now or datetime.now(UTC)
        events: list[CommEvent] = []
        self.devices = []
        for code, w in self.workers.items():
            st = w.stats
            up = st.connected
            prev = self._gw_up.get(code)
            if prev is not None and prev != up:
                events.append(CommEvent(now, "gateway_up" if up else "gateway_down", code))
            elif prev is None and not up and st.connect_failures > 0:
                events.append(CommEvent(now, "gateway_down", code))
            if prev is not None or up or st.connect_failures > 0:
                self._gw_up[code] = up
            counts = {s: 0 for s in DeviceStatus}
            for slave, h in w.health.items():
                counts[h.status] += 1
                key = (code, slave)
                before = self._dev.get(key, DeviceStatus.UNKNOWN)
                if h.status is DeviceStatus.OFFLINE and before is not DeviceStatus.OFFLINE:
                    events.append(CommEvent(now, "device_offline", code, slave))
                elif h.status is DeviceStatus.ONLINE and before is DeviceStatus.OFFLINE:
                    events.append(CommEvent(now, "device_online", code, slave))
                self._dev[key] = h.status
                self.devices.append(DeviceComm(code, slave, str(h.status), h.consecutive_failures, h.last_ok_at))
            lat_ms = [x * 1000 for x in st.latencies_s]
            results = list(st.results)
            poller = self.pollers.get(code)
            last_fast = poller.metrics.last(Group.FAST) if poller else None
            self.snapshot[code] = GatewayHealth(
                gateway=code,
                ts=now,
                connected=up,
                p50_ms=percentile(lat_ms, 50),
                p95_ms=percentile(lat_ms, 95),
                error_rate=(results.count(False) / len(results)) if results else 0.0,
                fast_round_s=last_fast.duration_s if last_fast else None,
                last_ok_at=st.last_ok_at,
                devices_online=counts[DeviceStatus.ONLINE],
                devices_offline=counts[DeviceStatus.OFFLINE],
                devices_unknown=counts[DeviceStatus.UNKNOWN],
                requests=st.requests,
            )
        return events
