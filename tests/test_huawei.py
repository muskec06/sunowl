"""Huawei SUN2000 profile against the simulator: polling, strings, fault code, power limit via 40125."""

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
from sunowl.sim.device import SimInverter
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
P = "huawei_sun2000"
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"


def test_profile_shape() -> None:
    p = PROFILES[P]
    assert p.strings.mppts() == [str(i) for i in range(1, 11)]
    assert p.strings.mppt("10B") == "10" and p.strings.currents["10B"] == "string20_current_a"
    assert all(b.count <= 125 for b in p.blocks)
    assert p.alarms.severity(2032) == "critical" and p.alarms.severity(2063) == "warning"
    assert p.enum_label("inverter_state", 0xA000) == "Bekleme: ışınım yok"


class Rig:
    def __init__(self, sf: SimFleet, w: GatewayWorker) -> None:
        self.sf, self.w = sf, w
        self.gw = sf.fleet.sites[0].gateways[0]

    def dev(self, slave: int) -> SimInverter:
        return self.sf.gateways[GW].devices[slave]

    async def poll(self) -> dict[int, dict[str, object]]:
        out: asyncio.Queue[Reading] = asyncio.Queue()
        p = GatewayPoller(self.gw, self.w, PROFILES, out, self.sf.fleet.polling)
        for g in (Group.STATIC, Group.FAST, Group.SLOW):
            await p.run_round(g)
        vals: dict[int, dict[str, object]] = {}
        while not out.empty():
            r = out.get_nowait()
            assert not r.errors, r.errors
            vals.setdefault(int(r.device_id.split("/")[-1]), {}).update(r.values)
        return vals


@pytest.fixture
async def rig() -> AsyncIterator[Rig]:
    fleet = sim_fleet(1, 2, profile=P, nominal_kw=100)
    # real time: at 60x a busy machine lets clouds change the power between the read and the comparison
    sf = SimFleet(fleet, SimClock(NOON, speed=1), seed=1, delay_ms=1)
    ports = await sf.start(port_override=0)
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.3, "inter_request_delay_ms": 0})
    )
    w = GatewayWorker(gw, offline_after=100)
    w.start()
    try:
        yield Rig(sf, w)
    finally:
        await w.stop()
        await sf.stop()


async def test_poll_values_and_strings(rig: Rig) -> None:
    v = (await rig.poll())[11]
    t = rig.dev(11).truth
    assert float(v["ac_power_w"]) == pytest.approx(float(t["ac_power_w"]), rel=0.01)  # type: ignore[arg-type]
    assert float(v["ac_power_w"]) > 30_000  # type: ignore[arg-type]
    assert v["energy_total_wh"] == pytest.approx(t["energy_total_wh"], abs=50)
    assert v["frequency_hz"] == pytest.approx(t["frequency_hz"], abs=0.05)
    assert v["inverter_state"] == 512 and v["alarm"] == 0 and v["active_power_limit_pct"] == 100
    assert str(v["x_model_name"]).startswith("SUN2000")
    cur = [float(v[f"string{k}_current_a"]) for k in range(1, 21)]  # type: ignore[arg-type]
    assert min(cur) > 1 and max(cur) / min(cur) < 1.3
    assert v["string20_voltage_v"] == v["string19_voltage_v"] and float(v["string1_voltage_v"]) > 500  # type: ignore[arg-type]
    rig.dev(12).string_factor["10B"] = 0.0  # blown string fuse on the last MPPT
    v12 = (await rig.poll())[12]
    assert float(v12["string20_current_a"]) < 0.05 < float(v12["string19_current_a"])  # type: ignore[arg-type]
    rig.dev(12).set_alarm(2032)
    v12 = (await rig.poll())[12]
    assert v12["alarm"] == 2032 and v12["inverter_state"] == 768
    assert PROFILES[P].enum_label("alarm", 2032) == "Şebeke kaybı"


async def test_power_limit_and_reset(rig: Rig) -> None:
    ex = Executor({GW: rig.w}, PROFILES, ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.1))
    ref = DeviceRef(111, GW, 11, P, 100_000)
    res = await ex.execute(CommandType.SET_POWER, {"pct": 37.5}, "dynamic", [ref])
    assert res[111].ok, res[111].error
    assert res[111].readback == {"40125": 375}
    now = rig.sf.clock.now()
    assert rig.dev(11).target_pct(now) == pytest.approx(37.5)
    v = (await rig.poll())[11]
    assert v["active_power_limit_pct"] == pytest.approx(37.5)
    assert float(v["ac_power_w"]) <= 37_600  # type: ignore[arg-type]
    res = await ex.execute(CommandType.RESET_POWER, {}, None, [ref])
    assert res[111].ok and rig.dev(11).target_pct(now) == 100
