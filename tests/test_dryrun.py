"""Dry run: curtailed energy and PTF value from plan x expected profile; API with measurements."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.curtail.dryrun import evaluate, median_profile
from sunowl.curtail.schedule import Segment
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import CurtailRuleRow, DeviceRow, MeasurementRow
from sunowl.db.sync import sync_fleet
from sunowl.prices.provider import HourPrice
from sunowl.prices.store import upsert_prices

TZ = ZoneInfo("Europe/Istanbul")
DAY = date(2026, 6, 22)
PW = "correct-horse-1"


def L(h: int, m: int = 0, d: date = DAY) -> datetime:  # local -> UTC
    return datetime.combine(d, time(h, m), TZ).astimezone(UTC)


def test_evaluate_energy_and_value() -> None:
    fleet = sim_fleet(1, 2)  # 27.6 kW each
    profile = {"GES01": {time(12): 800.0, time(12, 15): 800.0, time(13): 100.0}}  # W per kW
    plan = {
        ("GES01", "GES01-INV11"): [Segment(L(12), L(12, 30), 30, "r")],  # 22.08 kW expected, cap 8.28 kW
        ("GES01", "GES01-INV12"): [Segment(L(12), L(12, 30), 30, "r"), Segment(L(13), L(14), 50, "r")],
    }
    prices = {L(12): -10.0}
    r = evaluate(fleet, plan, profile, prices, L(0), L(0, d=DAY + timedelta(days=1)))
    s = r.sites["GES01"]
    assert s.curtailed_wh == pytest.approx(4 * 13_800 * 0.25)  # 4 slots; 13:00 expected 2.76 kW < 13.8 kW cap
    assert s.avoided_try == pytest.approx(13.8 / 1000 * 10) and s.lost_try == 0 and s.unpriced_wh == 0
    assert s.net_try == pytest.approx(-0.138) and s.limited_slots == 4
    assert r.hourly_wh == {L(12): pytest.approx(13_800)}
    r2 = evaluate(fleet, plan, profile, {L(12): 2000.0}, L(12, 15), L(13))
    assert r2.total.lost_try == pytest.approx(2 * 3450 / 1e6 * 2000)  # window clipped to 12:15-13:00
    r3 = evaluate(fleet, plan, profile, {}, L(0), L(23))
    assert r3.total.unpriced_wh == r3.total.curtailed_wh > 0
    assert evaluate(fleet, plan, {}, prices, L(0), L(23)).no_profile == ["GES01"]


def test_median_profile() -> None:
    tzs = {"GES01": TZ}
    samples = [("GES01", L(12, d=DAY - timedelta(days=i)), v) for i, v in ((1, 100.0), (2, 700.0), (3, 600.0))]
    assert median_profile(samples, tzs) == {"GES01": {time(12): 600.0}}


async def test_dryrun_api_retrospective(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 1))
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        devs = dict((await s.execute(select(DeviceRow.name, DeviceRow.id))).all())
        for i in range(1, 8):  # the 7 days before: GES01 at 12:00-12:15 local produces 20 kW (725 W/kW)
            for k in range(3):
                s.add(MeasurementRow(ts=L(12, 5 * k, DAY - timedelta(days=i)), device_id=devs["GES01-INV11"],
                                     org_id="demo", ac_power_w=20_010.0))  # fmt: skip
        await upsert_prices(s, "demo", [HourPrice(L(12), 1500.0)], "sim", L(0))
        spec = {"pct": 0, "start": "12:00", "end": "12:15"}
        s.add(
            CurtailRuleRow(
                org_id="demo", kind="schedule", name="cut", enabled=True, spec=spec, updated_at=L(0), updated_by="a"
            )
        )
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        assert (await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})).status_code == 200
        r = (await c.get("/curtail/dryrun", params={"day": DAY.isoformat()})).json()
        auto = (await c.get("/curtail/dryrun", params={"day": DAY.isoformat(), "auto_only": True})).json()
        assert (await c.get("/curtail/dryrun", params={"days": 8})).status_code == 422
        await c.aclose()
    assert r["total"]["curtailed_kwh"] == pytest.approx(20.01 * 0.25, abs=0.01)
    assert r["total"]["lost_try"] == pytest.approx(20.01 * 0.25 / 1000 * 1500, abs=0.01)
    assert r["no_profile"] == ["GES02"]  # no measurements there: nothing estimated
    assert [x["site"] for x in r["sites"]] == ["GES01", "GES02"] and r["hourly"][0]["price"] == 1500.0
    assert auto["sites"] == [] and auto["total"]["curtailed_kwh"] == 0
