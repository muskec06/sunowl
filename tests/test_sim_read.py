import asyncio
import math
from datetime import UTC, datetime

import pytest
from pymodbus.client import AsyncModbusTcpClient

from sunowl.core.fleet import sim_fleet
from sunowl.drivers.codec import decode_block
from sunowl.drivers.profile import load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.fleet import SimFleet
from sunowl.sim.physics import CloudModel, Location, clear_sky_ghi, solar_elevation_deg

PROFILE = load_profiles()["abb_trio_gt05"]
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)  # ~solar noon in Aegean Turkey
NIGHT = datetime(2026, 6, 21, 22, 0, tzinfo=UTC)


async def _start(clock: ManualClock, sites: int = 1, inverters: int = 3, delay_ms: float = 1) -> tuple[SimFleet, int]:
    sf = SimFleet(sim_fleet(sites, inverters), clock, seed=7, delay_ms=delay_ms)
    ports = await sf.start(port_override=0)
    return sf, ports["GES01-GW1"]


async def _read(client: AsyncModbusTcpClient, fc: int, plc: int, count: int, slave: int) -> list[int]:
    fn = client.read_input_registers if fc == 4 else client.read_holding_registers
    rr = await fn(plc - 1, count=count, device_id=slave)
    assert not rr.isError(), rr
    return list(rr.registers)


async def test_identity_heartbeat_and_truth() -> None:
    clock = ManualClock(NOON)
    sf, port = await _start(clock)
    client = AsyncModbusTcpClient("127.0.0.1", port=port)
    try:
        assert await client.connect()
        assert await _read(client, 4, 100, 2, 11) == [4370, 72]
        hb1 = (await _read(client, 3, 300, 1, 12))[0]
        clock.advance(5)
        hb2 = (await _read(client, 3, 300, 1, 12))[0]
        assert hb2 - hb1 == 5

        vals = decode_block(PROFILE, 132, 4, await _read(client, 4, 132, 20, 13))
        vals |= decode_block(PROFILE, 152, 4, await _read(client, 4, 152, 22, 13))
        vals |= decode_block(PROFILE, 124, 4, await _read(client, 4, 124, 8, 13))
        truth = sf.truth()["gateways"]["GES01-GW1"]["13"]
        assert truth["ac_power_w"] > 5000
        for name in ("ac_power_w", "ac_voltage_v", "frequency_hz", "dc1_power_w", "temp_inverter_c", "energy_total_wh"):
            got = vals[name]
            assert isinstance(got, float)
            assert math.isclose(got, truth[name], rel_tol=1e-6), name
        assert vals["state"] == 6 and PROFILE.enum_label("state", 6) == "Run"
        assert PROFILE.enum_label("state", 6, "tr") == "Çalışıyor" and PROFILE.enum_label("state", 6, "de") == "Run"
    finally:
        client.close()
        await sf.stop()


async def test_night_idle_and_bad_requests() -> None:
    clock = ManualClock(NIGHT)
    sf, port = await _start(clock)
    client = AsyncModbusTcpClient("127.0.0.1", port=port, timeout=2, retries=0)
    try:
        assert await client.connect()
        vals = decode_block(PROFILE, 124, 4, await _read(client, 4, 124, 8, 11))
        assert vals["state"] == 30  # Waiting Sun
        rr = await client.read_input_registers(5000, count=2, device_id=11)
        assert rr.isError() and rr.exception_code == 2
        rr = await client.read_input_registers(99, count=2, device_id=99)  # absent slave
        assert rr.isError() and rr.exception_code == 0x0B
    finally:
        client.close()
        await sf.stop()


async def test_energy_integrates_and_day_resets() -> None:
    clock = ManualClock(NOON)
    sf, _ = await _start(clock, inverters=1)
    dev = sf.gateways["GES01-GW1"].devices[11]
    e0, d0 = dev.energy_total_wh, dev.energy_day_wh
    clock.advance(3600)
    dev.update(clock.now())
    gained = dev.energy_total_wh - e0
    assert 5_000 < gained < 32_000  # ~one hour near noon for 27.6 kW
    assert dev.energy_day_wh - d0 == pytest.approx(gained)
    clock.advance(15 * 3600)  # past local midnight
    dev.update(clock.now())
    assert dev.energy_day_wh < gained
    await sf.stop()


async def test_line_is_serial_per_gateway() -> None:
    clock = ManualClock(NOON)
    sf, port = await _start(clock, delay_ms=20)
    clients = [AsyncModbusTcpClient("127.0.0.1", port=port) for _ in range(3)]
    try:
        for c in clients:
            assert await c.connect()
        t0 = asyncio.get_running_loop().time()
        await asyncio.gather(*(_read(c, 4, 124, 8, 11 + i) for i, c in enumerate(clients) for _ in range(2)))
        elapsed = asyncio.get_running_loop().time() - t0
        gw = sf.gateways["GES01-GW1"]
        assert gw.stats.max_concurrent == 1
        assert elapsed >= 6 * 0.02 * 0.9
    finally:
        for c in clients:
            c.close()
        await sf.stop()


def test_physics_shape() -> None:
    loc = Location()
    assert solar_elevation_deg(NOON, loc) > 70
    assert solar_elevation_deg(NIGHT, loc) < 0
    assert clear_sky_ghi(-5) == 0 and 900 < clear_sky_ghi(75) < 1100
    c1, c2 = CloudModel(3), CloudModel(3)
    assert c1.factor(NOON) == c2.factor(NOON)  # seeded, deterministic
    assert all(0.39 <= c1.factor(datetime.fromtimestamp(NOON.timestamp() + i * 60, UTC)) <= 1 for i in range(300))


def test_sim_seed_reproducible() -> None:
    a = SimFleet(sim_fleet(1, 2), ManualClock(NOON), seed=5).truth()
    b = SimFleet(sim_fleet(1, 2), ManualClock(NOON), seed=5).truth()
    c = SimFleet(sim_fleet(1, 2), ManualClock(NOON), seed=6).truth()
    assert a == b and a != c
