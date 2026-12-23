import asyncio
from datetime import UTC, datetime

import pytest

from sunowl.collector.worker import (
    DeviceOffline,
    DeviceStatus,
    GatewayUnavailable,
    GatewayWorker,
    Priority,
)
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Gateway
from sunowl.drivers.transport import ModbusException, TransportError
from sunowl.sim.clock import ManualClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"


async def _setup(inverters: int = 3) -> tuple[SimFleet, Gateway]:
    fleet = sim_fleet(1, inverters)
    sf = SimFleet(fleet, ManualClock(NOON), seed=1, delay_ms=1)
    ports = await sf.start(port_override=0)
    sf.gateways[GW].absent_timeout_s = 0.02
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.5, "inter_request_delay_ms": 0})
    )
    return sf, gw


async def test_reads_and_identity() -> None:
    sf, gw = await _setup()
    w = GatewayWorker(gw)
    w.start()
    try:
        assert await w.read(11, 4, 99, 2) == [4370, 72]
        assert w.health[11].status is DeviceStatus.ONLINE
        with pytest.raises(ModbusException) as ei:
            await w.read(11, 4, 5000, 2)
        assert ei.value.code == 2 and w.health[11].status is DeviceStatus.ONLINE
    finally:
        await w.stop()
        await sf.stop()


async def test_unresponsive_device_goes_offline_others_unaffected() -> None:
    sf, gw = await _setup()
    fc = FaultController(sf)
    t = [0.0]
    w = GatewayWorker(gw, offline_retry_s=60, monotonic=lambda: t[0])
    w.start()
    try:
        await fc.inject("unresponsive", GW, 12)
        for _ in range(3):
            with pytest.raises(ModbusException):
                await w.read(12, 4, 123, 8)
            assert await w.read(11, 4, 123, 8)
            assert await w.read(13, 4, 123, 8)
        assert w.health[12].status is DeviceStatus.OFFLINE
        assert w.health[11].status is DeviceStatus.ONLINE
        before = sf.gateways[GW].stats.requests
        with pytest.raises(DeviceOffline):  # not sent: saves line time
            await w.read(12, 4, 123, 8)
        assert sf.gateways[GW].stats.requests == before
        await fc.clear(GW, 12)
        t[0] = 61  # probe due
        assert await w.read(12, 4, 123, 8)
        assert w.health[12].status is DeviceStatus.ONLINE
    finally:
        await w.stop()
        await sf.stop()


async def test_gateway_down_and_recovery() -> None:
    sf, gw = await _setup()
    fc = FaultController(sf)
    t = [0.0]
    w = GatewayWorker(gw, backoff_initial_s=1, backoff_max_s=4, monotonic=lambda: t[0])
    w.start()
    try:
        assert await w.read(11, 4, 99, 2)
        await fc.inject("gateway_down", GW)
        with pytest.raises((TransportError, GatewayUnavailable)):  # connection lost mid-session
            await w.read(11, 4, 99, 2)
        with pytest.raises(GatewayUnavailable):
            await w.read(11, 4, 99, 2)
        with pytest.raises(GatewayUnavailable):  # backing off: no connect attempt
            await w.read(11, 4, 99, 2)
        fails = w.stats.connect_failures
        t[0] = 1.5
        with pytest.raises(GatewayUnavailable):
            await w.read(11, 4, 99, 2)
        assert w.stats.connect_failures == fails + 1  # backoff doubled to 2 s
        await fc.clear(GW)
        t[0] = 10
        assert await w.read(11, 4, 99, 2) == [4370, 72]
        assert w.stats.connected
        assert w.health[11].status is DeviceStatus.ONLINE  # gateway outage is not a device failure
    finally:
        await w.stop()
        await sf.stop()


class _RecordingTransport:
    def __init__(self, gate: asyncio.Event) -> None:
        self.order: list[tuple[int, int]] = []
        self.gate = gate
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    async def connect(self) -> bool:
        self._connected = True
        return True

    def close(self) -> None:
        self._connected = False

    async def read(self, slave: int, fc: int, address: int, count: int) -> list[int]:
        await self.gate.wait()
        self.order.append((slave, address))
        return [0] * count

    async def write(self, slave: int, address: int, values: list[int], fc: int = 6) -> None:
        self.order.append((slave, -address))


async def test_priority_and_single_in_flight() -> None:
    gate = asyncio.Event()
    tr = _RecordingTransport(gate)
    gw = sim_fleet(1, 3).sites[0].gateways[0].model_copy(update={"inter_request_delay_ms": 0})
    w = GatewayWorker(gw, transport_factory=lambda _: tr)
    w.start()
    try:
        first = asyncio.create_task(w.read(11, 4, 1, 1, Priority.FAST))  # occupies the line
        await asyncio.sleep(0.01)
        tasks = [
            asyncio.create_task(w.read(11, 4, 3, 1, Priority.STATIC)),
            asyncio.create_task(w.read(11, 4, 2, 1, Priority.SLOW)),
            asyncio.create_task(w.read(12, 4, 1, 1, Priority.FAST)),
            asyncio.create_task(w.write(13, 500, [1])),
        ]
        await asyncio.sleep(0.01)
        gate.set()
        await asyncio.gather(first, *tasks)
        assert tr.order == [(11, 1), (13, -500), (12, 1), (11, 2), (11, 3)]
        assert w.stats.max_in_flight == 1
    finally:
        await w.stop()
