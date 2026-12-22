"""SunSpec simulator device end to end: discovery over Modbus TCP, polling with scale factors, model 123 control."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest

from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker, Priority
from sunowl.control.commands import CommandType
from sunowl.control.executor import DeviceRef, ExecConfig, Executor
from sunowl.core.fleet import sim_fleet
from sunowl.drivers.profile import Group, load_profiles
from sunowl.drivers.sunspec import SIM_ID, discover_profile, profile_yaml, sim_profile
from sunowl.sim.clock import SimClock
from sunowl.sim.device import SimInverter
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"


def test_committed_profile_matches_generator() -> None:
    assert PROFILES[SIM_ID] == sim_profile()
    assert profile_yaml(sim_profile()).startswith("meta:")


class Rig:
    def __init__(self, sf: SimFleet, w: GatewayWorker, clock: SimClock) -> None:
        self.sf, self.w, self.clock = sf, w, clock
        self.gw = sf.fleet.sites[0].gateways[0]

    def dev(self, slave: int) -> SimInverter:
        return self.sf.gateways[GW].devices[slave]

    def ref(self, slave: int) -> DeviceRef:
        return DeviceRef(100 + slave, GW, slave, SIM_ID, 27_600)


@pytest.fixture
async def rig() -> AsyncIterator[Rig]:
    fleet = sim_fleet(1, 2, profile=SIM_ID)
    clock = SimClock(NOON, speed=60)
    sf = SimFleet(fleet, clock, seed=1, delay_ms=1)
    ports = await sf.start(port_override=0)
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.3, "inter_request_delay_ms": 0})
    )
    w = GatewayWorker(gw, offline_after=100)
    w.start()
    try:
        yield Rig(sf, w, clock)
    finally:
        await w.stop()
        await sf.stop()


async def test_discovery_over_network_gives_the_profile(rig: Rig) -> None:
    async def read(a: int, n: int) -> list[int]:
        return await rig.w.read(11, 3, a, n, Priority.STATIC)

    prof = await discover_profile(read)
    ref = sim_profile()
    assert prof.points == ref.points and prof.blocks == ref.blocks and prof.identity == ref.identity
    assert prof.capabilities == ref.capabilities and prof.meta.vendor == "SunOwl"


async def test_poll_decodes_scaled_values(rig: Rig) -> None:
    rig.clock.speed = 0  # freeze the plant: at 60x a slow machine compares the reading with a later truth
    out: asyncio.Queue[Reading] = asyncio.Queue()
    p = GatewayPoller(rig.gw, rig.w, PROFILES, out, rig.sf.fleet.polling)
    for g in (Group.STATIC, Group.FAST, Group.SLOW):
        await p.run_round(g)
    vals: dict[int, dict[str, object]] = {}
    while not out.empty():
        r = out.get_nowait()
        assert not r.errors
        vals.setdefault(int(r.device_id.split("/")[-1]), {}).update(r.values)
    d = rig.dev(11)
    v = vals[11]
    t = d.truth
    assert v["ac_power_w"] == pytest.approx(t["ac_power_w"], abs=10)  # W_SF = 1
    assert v["ac_voltage_v"] == pytest.approx(t["ac_voltage_v"], abs=0.1)
    assert v["energy_total_wh"] == pytest.approx(t["energy_total_wh"], abs=100)
    assert v["dc1_voltage_v"] == pytest.approx(t["dc1_voltage_v"], abs=0.1)
    assert v["cos_phi"] == pytest.approx(1.0) and v["state"] == 4 and v["x_rated_w"] == 0
    assert str(v["serial_number"]).startswith("SIM011")


async def test_limit_via_model_123(rig: Rig) -> None:
    ex = Executor({GW: rig.w}, PROFILES, ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.1))
    res = await ex.execute(CommandType.SET_POWER, {"pct": 40}, "dynamic", [rig.ref(11)])
    r = res[111]
    assert r.ok, r.error
    assert r.power_w is not None and r.ceiling_w is not None and r.power_w <= r.ceiling_w
    d, now = rig.dev(11), rig.sf.clock.now()
    assert d.cmd_mode == "dynamic" and d.target_pct(now) == pytest.approx(40)
    assert d.target_pct(now + timedelta(seconds=601)) == 100  # RvrtTms: no keepalive -> full power
    res = await ex.execute(CommandType.SET_POWER, {"pct": 55.5}, "permanent", [rig.ref(12)])
    assert res[112].ok and rig.dev(12).target_pct(now + timedelta(hours=1)) == pytest.approx(55.5)
    res = await ex.execute(CommandType.RESET_POWER, {}, None, [rig.ref(12)])
    assert res[112].ok and rig.dev(12).target_pct(now) == 100
    res = await ex.execute(CommandType.REMOTE_OFF, {}, None, [rig.ref(12)])
    assert res[112].ok and res[112].power_w == 0 and rig.dev(12).truth["state"] == 8
    res = await ex.execute(CommandType.REMOTE_ON, {}, None, [rig.ref(12)])
    assert res[112].ok and rig.dev(12).truth["state"] == 4
