"""String monitoring: board-gated reads, simulator strings, engine string/board alarms."""

import asyncio
from datetime import UTC, datetime

import pytest

from sunowl.alarms.engine import AlarmEngine, AlarmKey
from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker
from sunowl.core.fleet import sim_fleet
from sunowl.drivers.profile import Group, load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
PROFILES = load_profiles()
P = PROFILES["abb_trio_gt05"]
CUR = P.strings.currents


async def test_board_gated_slow_round_and_string_fault() -> None:
    fleet = sim_fleet(1, 8)
    sf = SimFleet(fleet, ManualClock(NOON), seed=2, delay_ms=1)
    ports = await sf.start(port_override=0)
    gw = fleet.sites[0].gateways[0].model_copy(update={"port": ports["GES01-GW1"], "timeout_s": 0.5})
    sim = sf.gateways["GES01-GW1"].devices
    boards = {sid for sid, d in sim.items() if d.fuse_board}
    assert 0 < len(boards) < len(sim)  # the simulator mixes devices with and without a board
    out: asyncio.Queue[Reading] = asyncio.Queue()
    w = GatewayWorker(gw)
    w.start()
    p = GatewayPoller(gw, w, PROFILES, out, fleet.polling)
    try:
        st0 = await p.run_round(Group.SLOW)  # board presence not known yet: dc block only
        assert st0.requests == 2 * len(sim)  # dc + grid_q (ek/04b)
        await p.run_round(Group.FAST)
        while not out.empty():
            out.get_nowait()
        sid = min(boards)
        await FaultController(sf).inject("string", "GES01-GW1", sid, string="1B", factor=0)
        st = await p.run_round(Group.SLOW)
        assert st.requests == 2 * len(sim) + 2 * len(boards) and st.errors == 0
        got = {r.device_id: r.values for r in (out.get_nowait() for _ in range(out.qsize()))}
        for s in sim:
            v = got[f"GES01-GW1/{s}"]
            assert (CUR["1A"] in v) == (s in boards)
        v = got[f"GES01-GW1/{sid}"]
        assert v[CUR["1B"]] == 0.0 and v[CUR["1E"]] == 0.0 and float(v[CUR["1A"]]) > 1  # type: ignore[arg-type]
        i1 = sum(float(v[CUR[s]]) for s in ("1A", "1B", "1C", "1D", "1E"))  # type: ignore[arg-type]
        assert i1 == pytest.approx(float(v["dc1_current_a"]), rel=1e-4)  # type: ignore[arg-type]
        assert sim[sid].string_share() == pytest.approx(7 / 8)
        await FaultController(sf).clear("GES01-GW1", sid)
        assert sim[sid].string_share() == 1.0
    finally:
        await w.stop()
        await sf.stop()


def _reading(values: dict[str, float | int], t: datetime = NOON) -> Reading:
    return Reading("GES01-GW1/11", t, Group.SLOW, values, ())  # type: ignore[arg-type]


def test_engine_string_alarms() -> None:
    eng = AlarmEngine(sim_fleet(1, 1), PROFILES)
    ok = {CUR[s]: 8.0 for s in ("1A", "1B", "1C", "1D", "2A", "2B", "2C", "2D")} | {CUR["1E"]: 0.0, CUR["2E"]: 0.0}
    eng.observe(_reading({**ok, "ac_power_w": 20_000.0}))
    assert eng.conditions(NOON) == {}  # unused inputs (1E, 2E never carried current) are not faults
    k = lambda c: AlarmKey("GES01", "GES01-GW1/11", c)  # noqa: E731
    eng.observe(_reading({CUR["1B"]: 0.2, CUR["2C"]: 5.0, "x_fuse_board_status3": 4}))
    c = eng.conditions(NOON)
    assert set(c) == {k("string_open:1B"), k("string_low:2C"), k("fuse_board:x_fuse_board_status3")}
    assert c[k("string_open:1B")].severity == "critical" and c[k("string_open:1B")].for_s == 900
    assert c[k("string_low:2C")].data == {"string": "2C", "current_a": 5.0, "median_a": 8.0}
    # low sun: medians under 1 A are not compared
    eng.observe(_reading({**{p: 0.5 for p in ok if ok[p]}, CUR["1B"]: 0.0, "x_fuse_board_status3": 0}))
    assert eng.conditions(NOON) == {}
