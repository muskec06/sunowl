"""Meter and irradiance sensor (Faz 8/05a): device kinds, simulator values, inverter-only consumers."""

import asyncio
import struct
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from sunowl.analytics.rollup import rollup_day
from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker
from sunowl.control.runner import target_devices
from sunowl.core.fleet import FleetConfigError, parse_fleet, sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import DeviceRow, EnergyDailyRow, MeasurementRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.codec import Value, decode_block, decode_point, encode_point
from sunowl.drivers.profile import Group, Point, PointType, WordOrder, load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"


@pytest.fixture(params=["janitza_umg", "entes_mpr", "entes_mpr60"])
async def rig(request: pytest.FixtureRequest) -> AsyncIterator[tuple[SimFleet, GatewayWorker]]:
    fleet = sim_fleet(1, 3, meter=request.param, sensor="irradiance_sensor")
    sf = SimFleet(fleet, SimClock(NOON, speed=1), seed=4, delay_ms=1)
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


async def test_meter_and_sensor_values(rig: tuple[SimFleet, GatewayWorker]) -> None:
    sf, w = rig
    out: asyncio.Queue[Reading] = asyncio.Queue()
    p = GatewayPoller(sf.fleet.sites[0].gateways[0], w, PROFILES, out, sf.fleet.polling)
    await p.run_round(Group.SLOW)  # the energy unit; the counters stay None until it is read
    while not out.empty():
        assert not out.get_nowait().errors
    await p.run_round(Group.FAST)
    vals: dict[int, dict[str, Value]] = {}
    while not out.empty():
        r = out.get_nowait()
        assert not r.errors, r.errors
        vals[int(r.device_id.split("/")[-1])] = r.values
    devs = sf.gateways[GW].devices
    inv = sum(float(devs[s].truth["ac_power_w"]) for s in (11, 12, 13))  # type: ignore[arg-type]
    meter = vals[200]
    assert float(meter["ac_power_w"]) == pytest.approx(inv * 0.985, rel=0.01) and inv > 30_000  # type: ignore[arg-type]
    assert float(meter["energy_export_wh"]) >= 0 and float(meter["energy_import_wh"]) > 1e5  # type: ignore[arg-type]
    assert float(meter["ac_voltage_v"]) > 225  # type: ignore[arg-type]
    irr = vals[201]
    assert 300 < float(irr["irradiance_w_m2"]) < 1200  # type: ignore[arg-type]
    assert float(irr["temp_module_c"]) > float(irr["temp_ambient_c"])  # type: ignore[arg-type]
    assert "ac_power_w" not in irr


def _f32(v: float) -> list[int]:
    b = struct.pack(">f", v)
    return [int.from_bytes(b[:2], "big"), int.from_bytes(b[2:], "big")]


def test_janitza_documented_registers() -> None:
    prof = PROFILES["janitza_umg"]
    regs = [0] * 78
    for addr, v in {
        19026: -950_000.0,  # exporting: supply is negative on the device
        19042: -12_000.0,  # capacitive
        19044: -0.99,
        19062: 100.0,
        19064: 200.0,
        19066: 300.0,
        19068: 5.0,  # tariff 1 only
        19076: 7e6,
    }.items():
        regs[addr - 19000 : addr - 18998] = _f32(v)
    out = decode_block(prof, 19000, 3, regs)
    assert out["ac_power_w"] == 950_000 and out["ac_reactive_power_var"] == 12_000
    assert out["cos_phi"] == pytest.approx(0.99)
    assert out["energy_import_wh"] == 600 and out["energy_export_wh"] == 7e6
    regs[64:66] = [0x7FC0, 0]  # NaN in one phase: no partial sum
    assert decode_block(prof, 19000, 3, regs)["energy_import_wh"] is None


def test_summed_point_round_trip() -> None:
    p = Point(name="energy_import_wh", address=0, type=PointType.F32, terms=3, unit="Wh")
    regs = encode_point(p, 900.0, WordOrder.ABCD)
    assert p.size == len(regs) == 6 and decode_point(p, regs, WordOrder.ABCD) == 900
    with pytest.raises(ValueError):
        Point(name="serial", address=0, type=PointType.ASCII, count=4, terms=2)


def test_entes_mpr4_documented_registers() -> None:
    prof = PROFILES["entes_mpr"]
    regs = [0] * 84
    regs[0:2] = [0x0000, 0x08EE]  # example in the register table: 228.6 V
    regs[14:16] = [1, 0]  # 65536 mA
    regs[24:26] = [0, 5001]
    regs[38:40] = _f32(-950_000.0)  # exporting
    regs[82:84] = [0xFFFF, 0x10000 - 990]
    v = decode_block(prof, 0, 3, regs)
    assert v["ac_voltage_v"] == pytest.approx(228.6) and v["ac_current_a"] == pytest.approx(65.536)
    assert v["frequency_hz"] == pytest.approx(50.01) and v["ac_power_w"] == pytest.approx(950_000)
    assert v["cos_phi"] == pytest.approx(-0.99)
    assert decode_block(prof, 236, 3, [0, 2, 0, 5]) == {"energy_export_wh": 2 * 2**32 + 5}


def test_entes_mpr63_energy_unit_comes_from_the_device() -> None:
    prof = PROFILES["entes_mpr60"]
    regs = [0, 7, 0x000F, 0x4240]  # 7 and 1 000 000 counts
    assert decode_block(prof, 0x4078, 3, regs, {"x_energy_unit": 0})["energy_export_wh"] == 1e9  # kWh
    assert decode_block(prof, 0x4078, 3, regs, {"x_energy_unit": 1})["energy_export_wh"] == 1e12  # MWh
    assert decode_block(prof, 0x4078, 3, regs)["energy_export_wh"] is None  # unit not read yet: no guess
    power = decode_block(prof, 0x4038, 3, [0xFFFF, 0x10000 - 12345])
    assert power["ac_power_w"] == pytest.approx(123.45)  # "-" on the device = export


def test_imt_sensor_temperature_offset() -> None:
    prof = PROFILES["irradiance_sensor"]
    assert decode_block(prof, 0, 4, [8505, 0, 0, 32]) == {"irradiance_w_m2": 850.5, "wind_speed_m_s": 3.2}
    v = decode_block(prof, 5, 4, [1455, 950])
    assert v["temp_module_c"] == pytest.approx(45.5) and v["temp_ambient_c"] == pytest.approx(-5.0)
    assert decode_block(prof, 5, 4, [1455, 0])["temp_ambient_c"] is None  # no external sensor


@pytest.mark.parametrize("order", [WordOrder.ABCD, WordOrder.CDAB])
def test_u64_round_trip(order: WordOrder) -> None:
    p = Point(name="energy_export_wh", address=0, type=PointType.U64, unit="Wh")
    n = 0x0001_0002_0003_0004
    regs = encode_point(p, n, order)
    assert regs == ([1, 2, 3, 4] if order is WordOrder.ABCD else [4, 3, 2, 1])
    assert decode_point(p, regs, order) == n
    assert decode_point(p, [0xFFFF] * 4, order) is None


def test_kind_validation() -> None:
    base = sim_fleet(1, 1, meter="janitza_umg").model_dump(mode="json")
    parse_fleet(base)
    dev = base["sites"][0]["gateways"][0]["devices"]
    dev[-1]["kind"] = "inverter"
    with pytest.raises(FleetConfigError, match="nominal_kw"):
        parse_fleet(base)
    dev[-1]["nominal_kw"] = 50
    with pytest.raises(FleetConfigError, match="türü"):
        parse_fleet(base)


async def test_rollup_and_targets_skip_meter(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    tz = ZoneInfo("Europe/Istanbul")
    day = date(2026, 6, 21)
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2, meter="janitza_umg", sensor="irradiance_sensor"))
        rows = list(await s.scalars(select(DeviceRow).order_by(DeviceRow.slave_id)))
        assert [r.kind for r in rows] == ["inverter", "inverter", "meter", "weather"]
        t = datetime.combine(day, time(0), tz).astimezone(UTC)
        e = 1e6
        while t < datetime.combine(day + timedelta(days=1), time(1), tz).astimezone(UTC):
            for r in rows:
                p = 10_000.0 if 6 <= t.astimezone(tz).hour < 18 else 0.0
                s.add(MeasurementRow(ts=t, device_id=r.id, org_id="demo", ac_power_w=p, energy_total_wh=e))
            e += 10_000 / 12 if 6 <= t.astimezone(tz).hour < 18 else 0
            t += timedelta(minutes=5)
    async with sf() as s, s.begin():
        assert await rollup_day(s, "demo", day) == 2
        kinds = {
            r.kind
            for r in await s.scalars(select(DeviceRow).join(EnergyDailyRow, EnergyDailyRow.device_id == DeviceRow.id))
        }
        assert kinds == {"inverter"}
        refs, _ = await target_devices(s, "demo", {"site_id": 1})
        assert len(refs) == 2
    await eng.dispose()
