"""Solis, Growatt and GoodWe profiles against the simulator: polling, state/alarm codes, control where documented."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest

from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker
from sunowl.control.commands import CommandType
from sunowl.control.executor import DeviceRef, ExecConfig, Executor, PlanError, plan_for
from sunowl.core.fleet import sim_fleet
from sunowl.drivers.profile import Group, load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"
RUNNING = {"solis_3p": 3, "growatt_max": 1, "goodwe_dt": 1}


class Rig:
    def __init__(self, sf: SimFleet, w: GatewayWorker, profile: str) -> None:
        self.sf, self.w, self.profile = sf, w, profile

    async def poll(self) -> dict[int, dict[str, object]]:
        out: asyncio.Queue[Reading] = asyncio.Queue()
        p = GatewayPoller(self.sf.fleet.sites[0].gateways[0], self.w, PROFILES, out, self.sf.fleet.polling)
        for g in (Group.STATIC, Group.FAST, Group.SLOW):
            await p.run_round(g)
        vals: dict[int, dict[str, object]] = {}
        while not out.empty():
            r = out.get_nowait()
            assert not r.errors, r.errors
            vals.setdefault(int(r.device_id.split("/")[-1]), {}).update(r.values)
        return vals


@pytest.fixture(params=sorted(RUNNING))
async def rig(request: pytest.FixtureRequest) -> AsyncIterator[Rig]:
    profile: str = request.param
    fleet = sim_fleet(1, 2, profile=profile, nominal_kw=50)
    sf = SimFleet(fleet, SimClock(NOON, speed=1), seed=3, delay_ms=1)
    ports = await sf.start(port_override=0)
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.3, "inter_request_delay_ms": 0})
    )
    w = GatewayWorker(gw, offline_after=100)
    w.start()
    try:
        yield Rig(sf, w, profile)
    finally:
        await w.stop()
        await sf.stop()


async def test_poll_and_fault(rig: Rig) -> None:
    dev = rig.sf.gateways[GW].devices[11]
    v = (await rig.poll())[11]
    t = dev.truth
    assert float(v["ac_power_w"]) == pytest.approx(float(t["ac_power_w"]), rel=0.01) and float(v["ac_power_w"]) > 10_000  # type: ignore[arg-type]
    assert v["energy_total_wh"] == pytest.approx(t["energy_total_wh"], abs=1000)
    assert v["dc1_voltage_v"] == pytest.approx(t["dc1_voltage_v"], abs=0.1)
    assert v["frequency_hz"] == pytest.approx(t["frequency_hz"], abs=0.05)
    assert v["state"] == RUNNING[rig.profile]
    dev.set_alarm(25)
    v = (await rig.poll())[11]
    a = PROFILES[rig.profile].alarms
    code = v[a.point] if a.point else None
    state = v[a.state_point] if a.state_point else None
    assert (code is not None and code not in a.normal) or state in a.fault_states
    assert float(v["ac_power_w"]) == 0  # type: ignore[arg-type]


async def test_control(rig: Rig) -> None:
    prof = PROFILES[rig.profile]
    ex = Executor({GW: rig.w}, PROFILES, ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.1))
    ref = DeviceRef(112, GW, 12, rig.profile, 50_000)
    dev = rig.sf.gateways[GW].devices[12]
    if not prof.capabilities:  # GoodWe: monitoring only
        with pytest.raises(PlanError):
            plan_for(prof, CommandType.SET_POWER, {"pct": 50}, "dynamic")
        return
    res = await ex.execute(CommandType.SET_POWER, {"pct": 45}, "dynamic", [ref])
    assert res[112].ok, res[112].error
    assert dev.target_pct(rig.sf.clock.now()) == pytest.approx(45)
    v = (await rig.poll())[12]
    assert v["active_power_limit_pct"] == pytest.approx(45)
    res = await ex.execute(CommandType.RESET_POWER, {}, None, [ref])
    assert res[112].ok and dev.target_pct(rig.sf.clock.now()) == 100
    res = await ex.execute(CommandType.REMOTE_OFF, {}, None, [ref])
    assert res[112].ok and res[112].power_w == 0
    res = await ex.execute(CommandType.REMOTE_ON, {}, None, [ref])
    assert res[112].ok and dev.condition == "running"


@pytest.mark.parametrize("rig", ["growatt_max"], indirect=True)
async def test_growatt_limit_memory(rig: Rig) -> None:
    """Holding 2 decides whether the limit is stored; it is written only when it has to change (D-108)."""
    ex = Executor({GW: rig.w}, PROFILES, ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.1))
    ref = DeviceRef(112, GW, 12, rig.profile, 50_000)
    dev = rig.sf.gateways[GW].devices[12]
    assert (await rig.poll())[12]["active_power_limit_pct"] == 100  # factory value 255 = not limited
    writes: list[int] = []
    write = dev.write

    def spy(address: int, values: list[int], now: datetime) -> int | None:
        writes.append(address)
        return write(address, values, now)

    dev.write = spy  # type: ignore[method-assign]
    assert (await ex.execute(CommandType.SET_POWER, {"pct": 60}, "dynamic", [ref]))[112].ok
    assert writes == [3] and dev.regs[3][2] == 0
    assert (await ex.execute(CommandType.SET_POWER, {"pct": 55}, "permanent", [ref]))[112].ok
    assert writes == [3, 2, 3] and dev.regs[3][2] == 1
    assert (await ex.execute(CommandType.RESET_POWER, {}, None, [ref]))[112].ok
    assert writes == [3, 2, 3, 3] and dev.regs[3][3] == 100
