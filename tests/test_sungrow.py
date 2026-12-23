"""Sungrow SG CX profile against the simulator: polling (FC04, low word first), limit switch, start/stop."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest

from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker
from sunowl.control.commands import CommandType
from sunowl.control.executor import DeviceRef, ExecConfig, Executor
from sunowl.core.fleet import sim_fleet
from sunowl.drivers.profile import Group, load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
P = "sungrow_sg_cx"
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"


@pytest.fixture
async def rig() -> AsyncIterator[tuple[SimFleet, GatewayWorker]]:
    fleet = sim_fleet(1, 2, profile=P, nominal_kw=110)
    sf = SimFleet(fleet, SimClock(NOON, speed=1), seed=2, delay_ms=1)
    ports = await sf.start(port_override=0)
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.3, "inter_request_delay_ms": 0})
    )
    w = GatewayWorker(gw, offline_after=100)
    w.start()
    try:
        yield sf, w
    finally:
        await w.stop()
        await sf.stop()


async def poll(sf: SimFleet, w: GatewayWorker) -> dict[int, dict[str, object]]:
    out: asyncio.Queue[Reading] = asyncio.Queue()
    p = GatewayPoller(sf.fleet.sites[0].gateways[0], w, PROFILES, out, sf.fleet.polling)
    for g in (Group.STATIC, Group.FAST, Group.SLOW):
        await p.run_round(g)
    vals: dict[int, dict[str, object]] = {}
    while not out.empty():
        r = out.get_nowait()
        assert not r.errors, r.errors
        vals.setdefault(int(r.device_id.split("/")[-1]), {}).update(r.values)
    return vals


async def test_poll_values(rig: tuple[SimFleet, GatewayWorker]) -> None:
    sf, w = rig
    v = (await poll(sf, w))[11]
    t = sf.gateways[GW].devices[11].truth
    assert float(v["ac_power_w"]) == pytest.approx(float(t["ac_power_w"]), rel=0.01) and float(v["ac_power_w"]) > 30_000  # type: ignore[arg-type]
    assert v["energy_total_wh"] == pytest.approx(t["energy_total_wh"], abs=1000)  # 1 kWh register
    assert v["dc12_voltage_v"] == pytest.approx(t["dc12_voltage_v"], abs=0.1)
    assert v["state"] == 0 and v["alarm"] == 0 and v["active_power_limit_pct"] == 100 and v["x_limit_switch"] == 85
    cur = [float(v[f"string{k}_current_a"]) for k in range(1, 25)]  # type: ignore[arg-type]
    assert min(cur) > 1 and sum(cur) == pytest.approx(sum(float(v[f"dc{k}_current_a"]) for k in range(1, 13)), rel=0.02)  # type: ignore[arg-type]
    assert PROFILES[P].enum_label("state", 21760) == "Arıza"


async def test_limit_and_start_stop(rig: tuple[SimFleet, GatewayWorker]) -> None:
    sf, w = rig
    dev = sf.gateways[GW].devices[12]
    ex = Executor({GW: w}, PROFILES, ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.1))
    ref = DeviceRef(112, GW, 12, P, 110_000)
    res = await ex.execute(CommandType.SET_POWER, {"pct": 25}, "dynamic", [ref])
    assert res[112].ok, res[112].error
    assert res[112].readback == {"5007": 170, "5008": 250}
    assert dev.target_pct(sf.clock.now()) == 25
    res = await ex.execute(CommandType.RESET_POWER, {}, None, [ref])
    assert res[112].ok and dev.target_pct(sf.clock.now()) == 100
    res = await ex.execute(CommandType.REMOTE_OFF, {}, None, [ref])
    assert res[112].ok and res[112].power_w == 0 and dev.truth["state"] == 32768
    res = await ex.execute(CommandType.REMOTE_ON, {}, None, [ref])
    assert res[112].ok and dev.truth["state"] == 0
