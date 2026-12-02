import asyncio
from datetime import UTC, datetime

from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.service import Collector
from sunowl.collector.worker import GatewayWorker
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Fleet, Gateway, Polling
from sunowl.drivers.profile import Group, load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
PROFILES = load_profiles()


async def _sim(inverters: int, delay_ms: float, sites: int = 1) -> tuple[SimFleet, Fleet]:
    fleet = sim_fleet(sites, inverters)
    sf = SimFleet(fleet, ManualClock(NOON), seed=2, delay_ms=delay_ms)
    ports = await sf.start(port_override=0)
    sites_new = []
    for s in fleet.sites:
        gws = tuple(
            g.model_copy(update={"port": ports[g.code], "timeout_s": 0.5, "inter_request_delay_ms": 0})
            for g in s.gateways
        )
        sites_new.append(s.model_copy(update={"gateways": gws}))
    return sf, fleet.model_copy(update={"sites": tuple(sites_new)})


def _gw(fleet: Fleet) -> Gateway:
    return fleet.sites[0].gateways[0]


async def test_fast_round_35_devices_40ms_under_15s() -> None:
    sf, fleet = await _sim(35, 40)
    gw = _gw(fleet)
    out: asyncio.Queue[Reading] = asyncio.Queue()
    w = GatewayWorker(gw)
    w.start()
    p = GatewayPoller(gw, w, PROFILES, out, fleet.polling)
    try:
        st = await p.run_round(Group.FAST)
        assert st.duration_s <= 15
        assert st.requests == 70 and st.errors == 0
        assert out.qsize() == 35
        r = out.get_nowait()
        assert r.device_id == "GES01-GW1/11" and r.ts.tzinfo is not None and r.group is Group.FAST
        truth = sf.truth()["gateways"]["GES01-GW1"]["11"]
        assert r.values["state"] == truth["state"]
        assert abs(float(r.values["ac_power_w"] or 0) - truth["ac_power_w"]) < 1e-2
        assert "dc1_power_w" not in r.values  # slow group
    finally:
        await w.stop()
        await sf.stop()


async def test_errors_and_offline_skip() -> None:
    sf, fleet = await _sim(3, 1)
    sf.gateways["GES01-GW1"].absent_timeout_s = 0.01
    await FaultController(sf).inject("unresponsive", "GES01-GW1", 12)
    gw = _gw(fleet)
    out: asyncio.Queue[Reading] = asyncio.Queue()
    w = GatewayWorker(gw, offline_after=2)
    w.start()
    p = GatewayPoller(gw, w, PROFILES, out, fleet.polling)
    try:
        st1 = await p.run_round(Group.FAST)
        assert st1.requests == 6 and st1.errors == 2  # both blocks of slave 12 failed
        st2 = await p.run_round(Group.STATIC)
        assert st2.errors == 0 and st2.skipped == 1  # now offline: not sent
        readings = [out.get_nowait() for _ in range(out.qsize())]
        bad = [r for r in readings if r.device_id.endswith("/12")]
        assert bad and all(r.errors for r in bad)
        good = [r for r in readings if r.device_id.endswith("/11") and r.group is Group.STATIC]
        assert good[0].values["map_start"] == 4370
    finally:
        await w.stop()
        await sf.stop()


async def test_collector_runs_gateways_in_parallel() -> None:
    sf, fleet = await _sim(2, 1, sites=3)
    fleet = fleet.model_copy(update={"polling": Polling(fast_s=0.2, slow_s=0.5, static_s=5)})
    col = Collector(fleet, PROFILES)
    col.start()
    try:
        await asyncio.sleep(0.7)
        assert all(p.metrics.last(Group.FAST) for p in col.pollers.values())
        fast_rounds = sum(1 for p in col.pollers.values() for r in p.metrics.rounds if r.group is Group.FAST)
        assert fast_rounds >= 3 * 2
        groups = set()
        while not col.readings.empty():
            groups.add(col.readings.get_nowait().group)
        assert groups == {Group.FAST, Group.SLOW, Group.STATIC}
        assert all(w.stats.max_in_flight == 1 for w in col.workers.values())
    finally:
        await col.stop()
        await sf.stop()
