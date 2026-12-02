"""Peer performance: simulator underperformers are found; chronic list; API."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from sunowl.analytics.energy import DeviceInfo, site_day_stats
from sunowl.analytics.performance import baselines, chronic
from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import DeviceRow, EnergyDailyRow
from sunowl.db.sync import sync_fleet
from sunowl.sim.clock import ManualClock
from sunowl.sim.fleet import SimFleet

TZ = ZoneInfo("Europe/Istanbul")
DAY = date(2026, 4, 14)
PW = "correct-horse-1"


def test_sim_underperformers_have_low_index() -> None:
    clock = ManualClock(datetime.combine(DAY, time(5), TZ).astimezone(UTC))
    fleet = SimFleet(sim_fleet(1, 10), clock, seed=4)
    devs = list(next(iter(fleet.gateways.values())).devices.values())
    weak = {devs[2].name: 0.9, devs[7].name: 0.93}
    for d in devs:
        d.underperform = weak.get(d.name, 1.0)
    sums: dict[int, dict[datetime, list[float]]] = {i: {} for i in range(len(devs))}
    end = datetime.combine(DAY, time(21), TZ).astimezone(UTC)
    while clock.now() < end:
        clock.advance(60)
        t = clock.now()
        slot = t - timedelta(minutes=t.minute % 15, seconds=t.second)
        for i, d in enumerate(devs):
            d.update(t)
            sums[i].setdefault(slot, []).append(float(d.truth["ac_power_w"]))  # type: ignore[arg-type]
    power = {i: {s: sum(v) / len(v) for s, v in by.items()} for i, by in sums.items()}
    info = [DeviceInfo(i, d.nominal_w) for i, d in enumerate(devs)]
    st = site_day_stats(info, power, {}, {}, DAY, TZ)
    idx = {devs[i].name: s.perf_index for i, s in st.items()}
    assert all(v is not None for v in idx.values())
    for name, v in idx.items():
        if name in weak:
            assert v is not None and v < 0.95, (name, v)
        else:
            assert v is not None and v > 0.95, (name, v)


def test_chronic() -> None:
    rows = []
    for k in range(7):
        d = DAY - timedelta(days=k)
        rows += [("S", "ok", d, 100.0, 100.0), ("S", "weak", d, 90.0, 100.0)]
        rows.append(("S", "oneday", d, 50.0 if k == 0 else 99.0, 100.0))
    rows.append(("S", "short", DAY, 80.0, 100.0))  # one day only: not chronic
    rows.append(("S", "nodata", DAY, 0.0, 0.0))
    out = chronic(rows)
    assert [p.device for p in out] == ["short", "weak", "oneday", "ok"]
    flags = {p.device: p.flagged for p in out}
    assert flags == {"short": False, "weak": True, "oneday": False, "ok": False}
    weak = out[1]
    assert weak.index == pytest.approx(0.9) and weak.days_below == 7 and len(weak.daily) == 7


def test_baseline_makes_design_spread_normal() -> None:
    # "big" always yields 10 % more than its peers (more DC per inverter); "small" 9 % less by design
    before = [
        ("S", n, DAY - timedelta(days=20 + k), y, 100.0)
        for k in range(10)
        for n, y in (("big", 110.0), ("small", 91.0))
    ]
    before.append(("S", "new", DAY - timedelta(days=20), 90.0, 100.0))  # 1 day: too short for a baseline
    base = baselines(before)
    assert base == {("S", "big"): pytest.approx(1.1), ("S", "small"): pytest.approx(0.91)}
    rows = [("S", n, DAY - timedelta(days=k), y, 100.0) for k in range(7) for n, y in (("big", 99.0), ("small", 91.0))]
    rows += [("S", "new", DAY - timedelta(days=k), 90.0, 100.0) for k in range(7)]
    out = {p.device: p for p in chronic(rows, baseline=base)}
    assert out["big"].flagged and out["big"].index == pytest.approx(0.9)  # dropped 10 % against its own normal
    assert not out["small"].flagged and out["small"].index == pytest.approx(1.0)
    assert out["new"].flagged and out["new"].baseline is None  # no baseline: absolute index


async def test_performance_api(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 3))
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        ids = dict((await s.execute(select(DeviceRow.name, DeviceRow.id))).all())
        now = datetime.now(UTC)
        for k in range(5):
            for name, y in (("GES01-INV11", 5000.0), ("GES01-INV12", 4400.0), ("GES01-INV13", 4950.0)):
                s.add(EnergyDailyRow(device_id=ids[name], day=DAY - timedelta(days=k), org_id="demo", site_id=1,
                                     energy_wh=1.0, curtail_loss_wh=0.0, curtailed_slots=0, production_slots=40,
                                     available_slots=40, counter_breaks=0, perf_yield=y, perf_ref=5000.0,
                                     computed_at=now))  # fmt: skip
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        assert (await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})).status_code == 200
        r = (await c.get("/analytics/performance", params={"end": DAY.isoformat()})).json()
        f = (await c.get("/analytics/performance", params={"end": DAY.isoformat(), "flagged_only": True})).json()
        assert (await c.get("/analytics/performance", params={"end": DAY.isoformat(), "days": 0})).status_code == 422
        await c.aclose()
    assert [(d["device"], d["index"], d["flagged"]) for d in r["devices"]] == [
        ("GES01-INV12", 0.88, True),
        ("GES01-INV13", 0.99, False),
        ("GES01-INV11", 1.0, False),
    ]
    assert r["start"] == (DAY - timedelta(days=6)).isoformat() and r["devices"][0]["days"] == 5
    assert [d["device"] for d in f["devices"]] == ["GES01-INV12"]
