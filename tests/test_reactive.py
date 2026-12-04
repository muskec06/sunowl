"""Reactive energy and the penalty-limit warnings (ek/04a1, D-092)."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from sunowl.analytics.energy import SLOT
from sunowl.analytics.reactive import MIN_IMPORT_WH, MonthReactive, changes_for, next_month, reactive_energy
from sunowl.analytics.rollup import reactive_alarms, rollup_day
from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import DeviceRow, DeviceStatusRow, EventRow, MeasurementRow, SiteDailyRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.reports.data import build_site_report
from sunowl.reports.render import to_html, to_xlsx
from sunowl.sim.clock import ManualClock
from sunowl.sim.device import CAP_NIGHT
from sunowl.sim.fleet import SimFleet

TZ = ZoneInfo("Europe/Istanbul")
DAY = date(2026, 6, 21)
PW = "correct-horse-1"


def test_reactive_energy_counts_only_import_slots() -> None:
    a = datetime(2026, 6, 21, tzinfo=UTC)
    ts = [a + SLOT * i + SLOT / 2 for i in range(4)]
    power = [(ts[0], -500.0), (ts[1], 20_000.0), (ts[2], 0.0)]  # ts[3]: no power reading -> counted
    q = [(ts[0], 400.0), (ts[1], -3_000.0), (ts[2], -200.0), (ts[3], 400.0), (a - SLOT, 9e9)]
    ind, cap = reactive_energy(power, q, a, a + timedelta(days=1)) or (0, 0)
    assert cap == pytest.approx(800 * 0.25) and ind == pytest.approx(200 * 0.25)  # export slot skipped
    assert reactive_energy(power, [], a, a + timedelta(days=1)) is None


def test_status_thresholds_and_changes() -> None:
    def m(imp: float, ind: float, cap: float, days: int = 10) -> MonthReactive:
        return MonthReactive(1, date(2026, 6, 1), days, imp, ind, cap, 20, 15)

    assert m(1e6, 1e5, 1.3e5).status("ind") == "ok" and m(1e6, 1e5, 1.3e5).status("cap") == "near"
    assert m(1e6, 2e5, 1.5e5).status("ind") == "over" and m(1e6, 0, 1.6e5).status("cap") == "over"
    assert m(MIN_IMPORT_WH - 1, 0, 1e9).status("cap") == "insufficient"
    assert m(0, 0, 0, days=0).status("ind") == "no_data"
    assert next_month(date(2026, 12, 15)) == date(2027, 1, 1)
    ts = datetime(2026, 6, 10, tzinfo=UTC)
    ch = {(c.key.code, c.kind) for c in changes_for("GES01", m(1e6, 2.5e5, 1.3e5), ts)}
    assert ch == {
        ("reactive_ind_near", "clear"),
        ("reactive_ind_over", "open"),
        ("reactive_cap_near", "open"),
        ("reactive_cap_over", "clear"),
    }
    [over] = [c for c in changes_for("GES01", m(1e6, 2.5e5, 0), ts) if c.kind == "open"]
    assert over.severity == "critical" and "%25.0" in over.message and over.key.source == "GES01/reactive"


async def test_sim_meter_night_import_and_capacitive_q(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    fleet = sim_fleet(1, 4, meter="janitza_umg")
    start = datetime.combine(DAY - timedelta(days=1), time(23), TZ).astimezone(UTC)
    sim = SimFleet(fleet, ManualClock(start), seed=5)
    devs = {d.name: d for gw in sim.gateways.values() for d in gw.devices.values()}
    nominal = sum(d.nominal_w for n, d in devs.items() if "INV" in n)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, fleet)
        meter_id = await s.scalar(select(DeviceRow.id).where(DeviceRow.name == "GES01-METER"))
    meter = devs["GES01-METER"]
    rows: list[MeasurementRow] = []
    t, step = start, timedelta(minutes=5)
    night_h = 0.0
    while t < datetime.combine(DAY + timedelta(days=1), time(1), TZ).astimezone(UTC):
        t += step
        for d in devs.values():
            d.update(t)
        v = meter.truth
        if t.astimezone(TZ).date() == DAY and float(v["ac_power_w"]) <= 0:  # type: ignore[arg-type]
            night_h += step.total_seconds() / 3600
        extra = {k: v[k] for k in ("energy_import_wh", "energy_export_wh", "ac_reactive_power_var")}
        rows.append(
            MeasurementRow(
                ts=t,
                device_id=meter_id,
                org_id="demo",
                ac_power_w=float(v["ac_power_w"]),  # type: ignore[arg-type]
                extra=extra,
            )
        )
    async with sf() as s, s.begin():
        s.add_all(rows)
    async with sf() as s, s.begin():
        await rollup_day(s, "demo", DAY)
    async with sf() as s:
        r = await s.scalar(select(SiteDailyRow))
    await eng.dispose()
    assert r is not None and r.import_wh is not None and r.reactive_cap_varh is not None
    assert night_h > 6
    assert r.reactive_cap_varh == pytest.approx(CAP_NIGHT * nominal * night_h, rel=0.1)
    assert r.reactive_ind_varh is not None and r.reactive_ind_varh < 0.05 * r.reactive_cap_varh  # day Q excluded
    assert r.import_wh > 0


@pytest.fixture
async def sf(db_url: str) -> AsyncIterator[Any]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    f = session_factory(eng)
    async with f() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 1, meter="janitza_umg"))
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
    yield f
    await eng.dispose()


async def _days(sf: Any, site: str, cap_per_day: float) -> int:
    async with sf() as s, s.begin():
        site_id = await s.scalar(select(SiteRow.id).where(SiteRow.code == site))
        assert site_id is not None
        for i in range(10):
            d = DAY - timedelta(days=i)  # 12..21 June
            row = await s.get(SiteDailyRow, (site_id, d))
            if row is None:
                row = SiteDailyRow(
                    site_id=site_id, day=d, org_id="demo", inverter_wh=0.0, computed_at=datetime.now(UTC)
                )
                s.add(row)
            row.import_wh, row.reactive_ind_varh, row.reactive_cap_varh = 20_000.0, 0.0, cap_per_day
        await s.merge(SiteDailyRow(site_id=site_id, day=date(2026, 5, 31), org_id="demo", inverter_wh=0.0,
                                   computed_at=datetime.now(UTC), import_wh=1.0, reactive_ind_varh=1e9,
                                   reactive_cap_varh=1e9))  # fmt: skip
        return site_id


async def _open(sf: Any) -> list[tuple[str, str]]:
    async with sf() as s:
        q = select(EventRow.data["source"].astext, EventRow.code).where(
            EventRow.kind == "alarm", EventRow.cleared_at.is_(None)
        )
        return sorted((str(a), str(b)) for a, b in (await s.execute(q)).all())


async def test_alarms_and_api(db_url: str, sf: Any) -> None:
    now = datetime.combine(DAY, time(12), TZ).astimezone(UTC)
    site_id = await _days(sf, "GES01", 4_000.0)  # 20 % capacitive > 15 % limit
    async with sf() as s, s.begin():
        assert await reactive_alarms(s, "demo", now) == 1
    async with sf() as s, s.begin():
        assert await reactive_alarms(s, "demo", now) == 0  # idempotent
    assert await _open(sf) == [("GES01/reactive", "reactive_cap_over")]

    async with sf() as s, s.begin():
        rep = await build_site_report(s, "demo", site_id, date(2026, 6, 1), date(2026, 6, 30))
        meter = await s.scalar(select(DeviceRow.id).where(DeviceRow.name == "GES01-METER"))
        assert meter is not None
        t0 = datetime(2026, 6, 21, 7, tzinfo=UTC)
        for i in range(3):
            s.add(MeasurementRow(ts=t0 + timedelta(minutes=5 * i), device_id=meter, org_id="demo", ac_power_w=1e4,
                                 extra={"ac_reactive_power_var": -1000.0 * (i + 1)}))  # fmt: skip
        lv = {"ac_power_w": 1e4, "ac_reactive_power_var": -2300.0, "cos_phi": 0.97}
        s.add(DeviceStatusRow(device_id=meter, org_id="demo", status="online", last_seen=t0, last_values=lv))
    assert rep.reactive_pct() == pytest.approx((0.0, 20.0)) and rep.import_wh == 200_000
    html = to_html(rep)
    assert "Kapasitif reaktif / çekiş (%, sınır 15)" in html and "Şebekeden çekilen, sayaç (kWh)" in html
    assert "Inductive reactive / import (%, limit 20)" in to_html(rep, "en") and to_xlsx(rep)[:2] == b"PK"

    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})
        r = (await c.get(f"/sites/{site_id}/reactive", params={"month": "2026-06"})).json()
        assert r["days"] == 10 and r["import_wh"] == 200_000 and r["month"] == "2026-06"
        assert r["cap"] == {"varh": 40_000, "pct": 20.0, "limit_pct": 15, "status": "over"}
        assert r["ind"]["status"] == "ok"
        may = (await c.get(f"/sites/{site_id}/reactive", params={"month": "2026-05"})).json()
        assert may["days"] == 1 and may["cap"]["status"] == "insufficient"
        assert (await c.get(f"/sites/{site_id}/reactive", params={"month": "2026-13"})).status_code == 422
        summ = (await c.get(f"/sites/{site_id}/summary")).json()
        assert summ["reactive_var"] == -2300 and summ["cos_phi"] == 0.97 and summ["export_w"] == 1e4
        q = {"from": "2026-06-21T07:00:00Z", "to": "2026-06-21T07:15:00Z"}
        pw = (await c.get(f"/sites/{site_id}/power", params=q)).json()
        assert [v for _, v in pw["reactive"]] == [-1000.0, -2000.0, -3000.0]  # 5-min buckets, meter Q

    await _days(sf, "GES01", 2_500.0)  # 12.5 % -> near (>= 12 %)
    async with sf() as s, s.begin():
        await reactive_alarms(s, "demo", now)
    assert await _open(sf) == [("GES01/reactive", "reactive_cap_near")]
    await _days(sf, "GES01", 500.0)
    async with sf() as s, s.begin():
        await reactive_alarms(s, "demo", now)
    assert await _open(sf) == []
