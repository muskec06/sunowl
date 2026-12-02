import asyncio
from datetime import UTC, datetime

import pytest

from sunowl.collector.health import CommEvent, HealthMonitor, percentile
from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.health_store import HealthStore
from sunowl.db.migrate import upgrade
from sunowl.db.status import format_status, load_status
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import Group, load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"


def test_percentile() -> None:
    assert percentile([], 50) is None
    vals = [float(i) for i in range(1, 101)]
    assert percentile(vals, 50) == 50 and percentile(vals, 95) == 95
    assert percentile([7.0], 95) == 7.0


async def _monitor_setup() -> tuple[SimFleet, GatewayWorker, GatewayPoller, list[float]]:
    fleet = sim_fleet(1, 3)
    sf = SimFleet(fleet, ManualClock(NOON), seed=1, delay_ms=1)
    ports = await sf.start(port_override=0)
    sf.gateways[GW].absent_timeout_s = 0.01
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.5, "inter_request_delay_ms": 0})
    )
    t = [0.0]
    w = GatewayWorker(gw, offline_after=2, offline_retry_s=10, backoff_initial_s=1, monotonic=lambda: t[0])
    w.start()
    q: asyncio.Queue[Reading] = asyncio.Queue()
    return sf, w, GatewayPoller(gw, w, load_profiles(), q, fleet.polling), t


async def test_monitor_events_and_metrics() -> None:
    sf, w, p, t = await _monitor_setup()
    fc = FaultController(sf)
    mon = HealthMonitor({GW: w}, {GW: p})
    try:
        await p.run_round(Group.FAST)
        assert mon.check() == []
        snap = mon.snapshot[GW]
        assert snap.connected and snap.devices_online == 3 and snap.error_rate == 0
        assert snap.p50_ms is not None and snap.p95_ms is not None and snap.p50_ms <= snap.p95_ms
        assert snap.fast_round_s is not None and snap.last_ok_at is not None

        await fc.inject("unresponsive", GW, 12)
        await p.run_round(Group.FAST)
        ev = mon.check()
        assert [(e.code, e.slave) for e in ev] == [("device_offline", 12)]
        assert mon.snapshot[GW].error_rate > 0 and mon.snapshot[GW].devices_offline == 1
        await fc.clear(GW, 12)
        t[0] = 11
        await p.run_round(Group.FAST)
        assert [(e.code, e.slave) for e in mon.check()] == [("device_online", 12)]

        await fc.inject("gateway_down", GW)
        await p.run_round(Group.FAST)
        ev = mon.check()
        assert [e.code for e in ev] == ["gateway_down"]
        assert all(e.slave is None for e in ev)  # gateway outage does not flood device events
        assert mon.check() == []
        await fc.clear(GW)
        t[0] = 100
        await p.run_round(Group.FAST)
        assert [e.code for e in mon.check()] == ["gateway_up"]
    finally:
        await w.stop()
        await sf.stop()


async def test_store_and_status(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 3))
    await eng.dispose()
    sf, w, p, _ = await _monitor_setup()
    mon = HealthMonitor({GW: w}, {GW: p})
    store = HealthStore(db_url, "demo")
    try:
        await p.run_round(Group.FAST)
        mon.check()
        ev = [CommEvent(datetime.now(UTC), "device_offline", GW, 12)]
        assert await store.save(mon.snapshot, ev)
        assert await store.save(mon.snapshot, [])  # upsert, no duplicate events
        await FaultController(sf).inject("unresponsive", GW, 13)
        for _ in range(2):
            await p.run_round(Group.FAST)
        mon.check()
        assert await store.save(mon.snapshot, [], mon.devices)
        data = await load_status(db_url, "demo")
        assert len(data["gateways"]) == 1 and data["gateways"][0]["connected"] is True
        assert data["gateways"][0]["offline"] == 1 and data["gateways"][0]["online"] == 2
        assert len(data["events"]) == 1
        out = format_status(data)
        assert "GES01-GW1" in out and "UP" in out and "GES01-GW1/12: cihaz cevap vermiyor" in out
    finally:
        await store.close()
        await w.stop()
        await sf.stop()


async def test_store_keeps_events_while_db_down() -> None:
    store = HealthStore("postgresql://sunowl:sunowl@127.0.0.1:1/x", "demo")
    ev = [CommEvent(datetime.now(UTC), "gateway_down", GW)]
    assert not await store.save({}, ev)
    assert not await store.save({}, ev)
    assert len(store._pending) == 2  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("code", ["gateway_down", "device_offline"])
def test_event_severity(code: str) -> None:
    assert CommEvent(NOON, code, GW, 1).severity == "warning"  # type: ignore[arg-type]
