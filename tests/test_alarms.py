"""Alarm engine rules, lifecycle and store; end to end with simulator fault injection."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select

from sunowl.alarms.engine import AlarmEngine, AlarmKey, Change
from sunowl.alarms.service import AlarmService
from sunowl.alarms.store import AlarmStore
from sunowl.collector.health import CommEvent, HealthMonitor
from sunowl.collector.poller import Reading
from sunowl.collector.service import Collector
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import AlarmPolicy, Polling
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import EventRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import Group, load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
DAY = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)  # 12:50 Istanbul
NIGHT = datetime(2026, 6, 21, 21, 0, tzinfo=UTC)
GW = "GES01-GW1"
SLAVES = (11, 12, 13, 14)
NORMAL = {"ac_power_w": 20_000.0, "alarm": 0, "state": 6, "iso_resistance_mohm": 20.0, "temp_inverter_c": 45.0}


def _engine(**policy: Any) -> AlarmEngine:
    return AlarmEngine(sim_fleet(1, 4), PROFILES, AlarmPolicy(**policy))


def _feed(e: AlarmEngine, t: datetime, **per_slave: dict[str, Any]) -> None:
    for s in SLAVES:
        e.observe(Reading(f"{GW}/{s}", t, Group.FAST, {**NORMAL, **per_slave.get(f"s{s}", {})}))


def _codes(changes: list[Change], kind: str = "open") -> set[tuple[str, str]]:
    return {(c.key.source.split("/")[-1], c.key.code) for c in changes if c.kind == kind}


def test_device_alarm_code_severity_and_clear_hysteresis() -> None:
    e = _engine()
    _feed(e, DAY, s11={"alarm": 38}, s12={"alarm": 13}, s13={"alarm": 1}, s14={"alarm": 50})
    ch = e.evaluate(DAY)
    assert _codes(ch) == {("11", "alarm:38"), ("12", "alarm:13"), ("14", "alarm:50")}  # 1 = sun low: never
    sev = {c.key.code: c.severity for c in ch}
    assert sev == {"alarm:38": "critical", "alarm:13": "warning", "alarm:50": "info"}
    assert next(c.message for c in ch if c.key.code == "alarm:38") == "GES01-INV11: İzolasyon direnci düşük (E025)"
    assert e.evaluate(DAY + timedelta(seconds=10)) == []  # still open, no duplicates
    keep = {"s12": {"alarm": 13}, "s13": {"alarm": 1}, "s14": {"alarm": 50}}
    _feed(e, DAY, s11={"alarm": 0}, **keep)
    assert e.evaluate(DAY + timedelta(seconds=60)) == []  # gone, but within clear_s
    _feed(e, DAY, s11={"alarm": 38}, **keep)  # flaps back: stays the same open alarm
    assert e.evaluate(DAY + timedelta(seconds=90)) == []
    _feed(e, DAY, s11={"alarm": 0}, **keep)
    e.evaluate(DAY + timedelta(seconds=100))
    ch = e.evaluate(DAY + timedelta(seconds=221))
    assert _codes(ch, "clear") == {("11", "alarm:38")}


def test_fault_state_iso_temp_delays() -> None:
    e = _engine()
    _feed(e, DAY, s11={"state": 9}, s12={"iso_resistance_mohm": 0.4}, s13={"temp_inverter_c": 82.0})
    assert _codes(e.evaluate(DAY)) == {("11", "state:9")}
    assert _codes(e.evaluate(DAY + timedelta(seconds=60))) == {("12", "iso_low")}
    ch = e.evaluate(DAY + timedelta(seconds=300))
    assert _codes(ch) == {("13", "temp_high")} and "82.0 °C" in ch[0].message


def test_root_cause_suppresses_follow_on_alarms() -> None:
    e = _engine(underperf_for_s=0)
    _feed(e, DAY, s11={"alarm": 38, "state": 9, "ac_power_w": 0.0}, s12={"state": 10, "ac_power_w": 0.0})
    assert _codes(e.evaluate(DAY)) == {("11", "alarm:38"), ("12", "state:10")}  # no state:9, no underperf


def test_underperformance_against_peers_only_in_sun() -> None:
    e = _engine(underperf_for_s=900)
    _feed(e, DAY, s14={"ac_power_w": 12_000.0})  # 60 % of the 20 kW peers
    assert e.evaluate(DAY) == []
    ch = e.evaluate(DAY + timedelta(seconds=900))
    assert _codes(ch) == {("14", "underperf")} and ch[0].data == {"ratio_pct": 43.5, "median_pct": 72.5}
    low = _engine(underperf_for_s=0)  # overcast: median below 10 % of nominal -> no check
    _feed(
        low,
        DAY,
        s11={"ac_power_w": 2000.0},
        s12={"ac_power_w": 2000.0},
        s13={"ac_power_w": 2000.0},
        s14={"ac_power_w": 100.0},
    )
    assert low.evaluate(DAY) == []


def test_night_suppression_but_gateway_alarms() -> None:
    e = _engine(underperf_for_s=0)
    _feed(e, NIGHT, s11={"alarm": 38}, s14={"ac_power_w": 0.0})
    e.comm_event(CommEvent(NIGHT, "device_offline", GW, 12))
    assert e.is_night("GES01", NIGHT) and not e.is_night("GES01", DAY)
    assert e.evaluate(NIGHT) == []
    e.comm_event(CommEvent(NIGHT, "gateway_down", GW))
    assert _codes(e.evaluate(NIGHT)) == {(GW, "gateway_down")}
    e.comm_event(CommEvent(NIGHT, "gateway_up", GW))
    e.evaluate(NIGHT + timedelta(seconds=1))
    assert _codes(e.evaluate(NIGHT + timedelta(seconds=121)), "clear") == {(GW, "gateway_down")}


def test_comm_lost_by_day_and_restore() -> None:
    e = _engine()
    _feed(e, DAY)
    e.comm_event(CommEvent(DAY, "device_offline", GW, 13))
    assert _codes(e.evaluate(DAY)) == {("13", "comm_lost")}
    e.comm_event(CommEvent(DAY, "device_online", GW, 13))
    e.evaluate(DAY)
    assert _codes(e.evaluate(DAY + timedelta(seconds=120)), "clear") == {("13", "comm_lost")}
    r = _engine()
    _feed(r, DAY)
    r.restore([AlarmKey("GES01", f"{GW}/11", "alarm:38")])
    assert r.evaluate(DAY) == []  # restored and gone: starts the clear timer
    assert _codes(r.evaluate(DAY + timedelta(seconds=120)), "clear") == {("11", "alarm:38")}


async def test_store_lifecycle_merge_and_restore(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    store = AlarmStore("demo", merge_s=600)
    key = AlarmKey("GES01", f"{GW}/11", "alarm:38")
    gw_key = AlarmKey("GES01", GW, "gateway_down")
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        n = await store.apply(
            s,
            [
                Change("open", key, DAY, "critical", "INV11: Riso Low", {"code": 38}),
                Change("open", gw_key, DAY, "critical", "gw down"),
            ],
        )
        assert n["opened"] == 2
    async with sf() as s:
        assert set(await store.load_active(s)) == {key, gw_key}
    async with sf() as s, s.begin():
        row = await s.scalar(select(EventRow).where(EventRow.code == "alarm:38"))
        assert row is not None and row.device_id is not None and row.site_id is not None
        row.ack_at, row.ack_by = DAY, "a@demo.io"
        await store.apply(s, [Change("clear", key, DAY + timedelta(minutes=5))])
        n = await store.apply(s, [Change("open", key, DAY + timedelta(minutes=10), "critical", "again", {"code": 38})])
        assert n["reopened"] == 1
    async with sf() as s, s.begin():
        rows = list(await s.scalars(select(EventRow).where(EventRow.code == "alarm:38")))
        assert len(rows) == 1 and rows[0].cleared_at is None and rows[0].ack_at is None
        assert rows[0].data is not None and rows[0].data["repeats"] == 1
        await store.apply(s, [Change("clear", key, DAY + timedelta(minutes=20))])
        n = await store.apply(s, [Change("open", key, DAY + timedelta(hours=2), "critical", "new", {"code": 38})])
        assert n["opened"] == 1
    async with sf() as s:
        assert len(list(await s.scalars(select(EventRow).where(EventRow.code == "alarm:38")))) == 2
    await eng.dispose()


async def test_end_to_end_with_sim_fault_injection() -> None:
    fleet = sim_fleet(1, 5)
    sf = SimFleet(fleet, ManualClock(DAY), seed=2, delay_ms=1)
    ports = await sf.start(port_override=0)
    sf.gateways[GW].absent_timeout_s = 0.02
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.2, "inter_request_delay_ms": 0})
    )
    fleet = fleet.model_copy(
        update={
            "sites": (fleet.sites[0].model_copy(update={"gateways": (gw,)}),),
            "polling": Polling(fast_s=0.1, slow_s=0.2, static_s=5),
            "alarms": AlarmPolicy(underperf_for_s=0, iso_for_s=0, clear_s=0),
        }
    )
    fc = FaultController(sf)
    await fc.inject("alarm", GW, 12, code=38)
    await fc.inject("unresponsive", GW, 13)
    await fc.inject("underperform", GW, 14, factor=0.3)
    col = Collector(fleet, PROFILES)
    svc = AlarmService(fleet, PROFILES, None)
    monitor = HealthMonitor(col.workers, col.pollers)
    col.start()
    opened: set[tuple[str, str]] = set()
    try:
        for _ in range(40):
            await asyncio.sleep(0.1)
            while not col.readings.empty():
                svc.observe(col.readings.get_nowait())
            opened |= _codes(await svc.tick(monitor.check(DAY), DAY))
            if {("12", "alarm:38"), ("13", "comm_lost"), ("14", "underperf")} <= opened:
                break
        assert {("12", "alarm:38"), ("13", "comm_lost"), ("14", "underperf")} <= opened
        assert not any(s in ("11", "15") for s, _ in opened)
        await fc.clear(GW, 12)
        cleared: set[tuple[str, str]] = set()
        for _ in range(20):
            await asyncio.sleep(0.1)
            while not col.readings.empty():
                svc.observe(col.readings.get_nowait())
            cleared |= _codes(await svc.tick(monitor.check(DAY), DAY), "clear")
            if ("12", "alarm:38") in cleared:
                break
        assert ("12", "alarm:38") in cleared
    finally:
        await col.stop()
        await sf.stop()


@pytest.mark.parametrize("code,expected", [(38, "critical"), (64, "warning"), (50, "info"), (999, "critical")])
def test_profile_severity(code: int, expected: str) -> None:
    assert PROFILES["abb_trio_gt05"].alarms.severity(code) == expected
