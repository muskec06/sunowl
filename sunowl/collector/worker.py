"""Gateway worker: one connection and one prioritized request queue per gateway (D-006).

RS-485 is half duplex, so requests to a gateway are strictly sequential. Commands pre-empt
polling (priority COMMAND < FAST < SLOW < STATIC). Devices that stop answering are marked
offline after ``offline_after`` consecutive failures and then only probed every
``offline_retry_s`` so they do not eat line time.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum, StrEnum

from sunowl.core.models import Gateway, GatewayProtocol
from sunowl.drivers.transport import ModbusException, PymodbusTransport, Transport, TransportError

log = logging.getLogger(__name__)


class Priority(IntEnum):
    COMMAND = 0
    FAST = 1
    SLOW = 2
    STATIC = 3


class DeviceStatus(StrEnum):
    UNKNOWN = "unknown"
    ONLINE = "online"
    OFFLINE = "offline"


class GatewayUnavailable(Exception):
    """Gateway not reachable (connection refused/lost); request was not sent."""


class WritesLocked(Exception):
    """The gateway is write-locked in fleet.yaml (D-090); nothing was sent."""


class DeviceOffline(Exception):
    """Device is offline and not due for a probe; request was not sent."""


@dataclass
class DeviceHealth:
    status: DeviceStatus = DeviceStatus.UNKNOWN
    consecutive_failures: int = 0
    last_ok: float | None = None
    last_ok_at: datetime | None = None  # wall clock (UTC)
    next_probe: float = 0.0
    requests: int = 0
    failures: int = 0


@dataclass
class GatewayStats:
    connected: bool = False
    connects: int = 0
    connect_failures: int = 0
    requests: int = 0
    max_in_flight: int = 0
    last_ok_at: datetime | None = None
    latencies_s: deque[float] = field(default_factory=lambda: deque[float](maxlen=500))
    results: deque[bool] = field(default_factory=lambda: deque[bool](maxlen=500))  # True = answered OK


@dataclass(order=True)
class _Request:
    priority: int
    seq: int
    slave: int = field(compare=False)
    fc: int = field(compare=False)
    address: int = field(compare=False)
    count: int = field(compare=False)
    values: list[int] | None = field(compare=False)
    future: asyncio.Future[list[int]] = field(compare=False)


TransportFactory = Callable[[Gateway], Transport]


def default_transport(gw: Gateway) -> Transport:
    return PymodbusTransport(
        gw.host, gw.port, timeout_s=gw.timeout_s, rtu_over_tcp=gw.protocol is GatewayProtocol.RTU_OVER_TCP
    )


class GatewayWorker:
    def __init__(
        self,
        gateway: Gateway,
        *,
        transport_factory: TransportFactory = default_transport,
        offline_after: int = 3,
        offline_retry_s: float = 60.0,
        min_delay_s: float = 0.0,  # slowest device on the line (profile ``transport.min_interval_ms``)
        backoff_initial_s: float = 0.5,
        backoff_max_s: float = 30.0,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.gateway = gateway
        self._factory = transport_factory
        self._transport: Transport | None = None
        self.offline_after = offline_after
        self.offline_retry_s = offline_retry_s
        self.backoff_initial_s = backoff_initial_s
        self.backoff_max_s = backoff_max_s
        self._backoff = backoff_initial_s
        self._next_connect = 0.0
        self._now = monotonic
        self._queue: asyncio.PriorityQueue[_Request] = asyncio.PriorityQueue()
        self._seq = itertools.count()
        self._task: asyncio.Task[None] | None = None
        self._in_flight = 0
        self.delay_s = max(gateway.inter_request_delay_ms / 1000, min_delay_s)
        self.health: dict[int, DeviceHealth] = {d.slave_id: DeviceHealth() for d in gateway.devices}
        self.stats = GatewayStats()

    # ---- public API ------------------------------------------------------
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name=f"gw-{self.gateway.code}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        while not self._queue.empty():
            req = self._queue.get_nowait()
            if not req.future.done():
                req.future.cancel()
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        self.stats.connected = False

    async def read(
        self, slave: int, fc: int, address: int, count: int, priority: Priority = Priority.FAST
    ) -> list[int]:
        """Read ``count`` registers at protocol ``address``."""
        return await self._submit(_Request(priority, next(self._seq), slave, fc, address, count, None, self._future()))

    async def write(self, slave: int, address: int, values: list[int], fc: int = 6) -> None:
        """Write holding registers (always COMMAND priority). Callers must go through the command table (D-012).

        Refused before queueing when the gateway is write-locked (D-090): the hard stop for real plants."""
        if self.gateway.writes is not True:
            raise WritesLocked(f"{self.gateway.code}: yazma kilitli")
        req = _Request(Priority.COMMAND, next(self._seq), slave, fc, address, len(values), values, self._future())
        await self._submit(req)

    def queue_size(self) -> int:
        return self._queue.qsize()

    # ---- internals -------------------------------------------------------
    @staticmethod
    def _future() -> asyncio.Future[list[int]]:
        return asyncio.get_running_loop().create_future()

    async def _submit(self, req: _Request) -> list[int]:
        h = self.health.setdefault(req.slave, DeviceHealth())
        if h.status is DeviceStatus.OFFLINE and req.priority is not Priority.COMMAND and self._now() < h.next_probe:
            raise DeviceOffline(f"{self.gateway.code}/{req.slave} offline")
        await self._queue.put(req)
        return await req.future

    async def _ensure_connected(self) -> Transport:
        t = self._transport
        if t is not None and t.connected:
            return t
        now = self._now()
        if now < self._next_connect:
            raise GatewayUnavailable(f"{self.gateway.code}: reconnect in {self._next_connect - now:.1f}s")
        if t is not None:
            t.close()
        t = self._factory(self.gateway)
        self._transport = t
        if await t.connect():
            self.stats.connects += 1
            self.stats.connected = True
            self._backoff = self.backoff_initial_s
            return t
        self.stats.connect_failures += 1
        self.stats.connected = False
        self._next_connect = self._now() + self._backoff
        log.warning("%s: connect failed, retry in %.1fs", self.gateway.code, self._backoff)
        self._backoff = min(self._backoff * 2, self.backoff_max_s)
        raise GatewayUnavailable(f"{self.gateway.code}: connect failed")

    async def _run(self) -> None:
        while True:
            req = await self._queue.get()
            if req.future.done():  # caller gave up
                continue
            try:
                result = await self._execute(req)
            except Exception as e:  # delivered to the caller
                if not req.future.done():
                    req.future.set_exception(e)
            else:
                if not req.future.done():
                    req.future.set_result(result)
            if self.delay_s > 0:
                await asyncio.sleep(self.delay_s)

    async def _execute(self, req: _Request) -> list[int]:
        t = await self._ensure_connected()
        h = self.health.setdefault(req.slave, DeviceHealth())
        self._in_flight += 1
        self.stats.max_in_flight = max(self.stats.max_in_flight, self._in_flight)
        self.stats.requests += 1
        h.requests += 1
        t0 = time.perf_counter()
        try:
            if req.values is None:
                result = await t.read(req.slave, req.fc, req.address, req.count)
            else:
                await t.write(req.slave, req.address, req.values, req.fc)
                result = []
        except ModbusException as e:
            self.stats.results.append(False)
            if e.no_response:
                self._device_failed(req.slave, h)
            else:
                self._device_ok(h)  # device answered (with an error)
            raise
        except TransportError:
            self.stats.results.append(False)
            if t.connected:
                self._device_failed(req.slave, h)  # timeout: slave silent, line still up
            else:
                self.stats.connected = False
                t.close()
            raise
        finally:
            self._in_flight -= 1
        self.stats.latencies_s.append(time.perf_counter() - t0)
        self.stats.results.append(True)
        self.stats.last_ok_at = datetime.now(UTC)
        self._device_ok(h)
        return result

    def _device_ok(self, h: DeviceHealth) -> None:
        h.status = DeviceStatus.ONLINE
        h.consecutive_failures = 0
        h.last_ok = self._now()
        h.last_ok_at = datetime.now(UTC)

    def _device_failed(self, slave: int, h: DeviceHealth) -> None:
        h.failures += 1
        h.consecutive_failures += 1
        if h.consecutive_failures >= self.offline_after:
            if h.status is not DeviceStatus.OFFLINE:
                log.warning("%s/%s offline", self.gateway.code, slave)
            h.status = DeviceStatus.OFFLINE
            h.next_probe = self._now() + self.offline_retry_s
