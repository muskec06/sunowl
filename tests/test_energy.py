"""Energy from counters vs simulator truth, curtailment loss / availability, rollup + API."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from sunowl.analytics.energy import DeviceInfo, Interval, counter_energy, power_energy, site_day_stats
from sunowl.analytics.rollup import days_to_refresh, rollup_day
from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.control.keepalive import track_intervals
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import CurtailIntervalRow, DeviceRow, EnergyDailyRow, MeasurementRow
from sunowl.db.sync import sync_fleet
from sunowl.sim.clock import ManualClock
from sunowl.sim.fleet import SimFleet

TZ = ZoneInfo("Europe/Istanbul")
DAY = date(2026, 4, 14)
PW = "correct-horse-1"


def L(h: int, m: int = 0, d: date = DAY) -> datetime:
    return datetime.combine(d, time(h, m), TZ).astimezone(UTC)


def simulate(anomalies: bool) -> tuple[list[tuple[datetime, float]], list[tuple[datetime, float]], float]:
    """One sim inverter from 21:00 the day before to 06:00 the day after; counter every 5 min, power every 30 s."""
    clock = ManualClock(L(21, d=DAY - timedelta(days=1)))
    fleet = SimFleet(sim_fleet(1, 1), clock, seed=3)
    dev = next(iter(next(iter(fleet.gateways.values())).devices.values()))
    counter: list[tuple[datetime, float]] = []
    power: list[tuple[datetime, float]] = []
    truth = 0.0
    end = L(6, d=DAY + timedelta(days=1))
    while clock.now() < end:
        clock.advance(30)
        t = clock.now()
        dev.update(t)
        if t.astimezone(TZ).date() == DAY:
            truth = dev.energy_day_wh
        if anomalies and t == L(12):
            dev.energy_total_wh = 0.0  # counter reset (e.g. replaced board)
        gap = anomalies and L(13) <= t < L(14, 10)  # collector down 70 min
        if gap:
            continue
        power.append((t, float(dev.truth["ac_power_w"])))  # type: ignore[arg-type]
        if t.minute % 5 == 0 and t.second == 0:
            v = dev.energy_total_wh
            if anomalies and t == L(10):
                v += 5e8  # one corrupt read
            counter.append((t, v))
    return counter, power, truth


@pytest.mark.parametrize("anomalies", [False, True])
def test_counter_energy_matches_sim_truth(anomalies: bool) -> None:
    counter, power, truth = simulate(anomalies)
    r = counter_energy(counter, power, 27_600, TZ)
    assert truth > 100_000  # a real production day
    assert r.by_day[DAY] == pytest.approx(truth, rel=0.005)
    assert (r.breaks, r.skipped) == ((1, 1) if anomalies else (0, 0))
    assert r.by_day.get(DAY - timedelta(days=1), 0) < 0.001 * truth  # nights produce nothing


def test_power_energy_and_gap() -> None:
    pts = [(L(12), 1000.0), (L(12, 10), 2000.0), (L(13), 2000.0)]  # 50 min gap is not interpolated
    assert power_energy(pts, L(12), L(13)) == pytest.approx(1500 * 10 / 60)
    assert power_energy(pts, L(12, 5), L(12, 10)) == pytest.approx(1750 * 5 / 60)


def test_site_day_stats_loss_and_availability() -> None:
    devs = [DeviceInfo(1, 10_000), DeviceInfo(2, 10_000), DeviceInfo(3, 10_000), DeviceInfo(4, 20_000)]
    power: dict[int, dict[datetime, float]] = {i: {} for i in (1, 2, 3, 4)}
    t = L(8)
    while t < L(18):
        for i in (1, 2, 3):
            power[i][t] = 6000.0
        power[4][t] = 12_000.0
        t += timedelta(minutes=15)
    for k in range(4):  # device 3 silent 10:00-11:00; device 4 limited to 25 % 12:00-13:00
        del power[3][L(10, 15 * k)]
        power[4][L(12, 15 * k)] = 5000.0
    curtailed = {4: [Interval(L(12), L(13), 25)]}
    st = site_day_stats(devs, power, curtailed, {}, DAY, TZ)
    assert st[1].production_slots == 40 and st[1].available_slots == 40
    assert st[3].available_slots == 36 and st[3].availability == pytest.approx(0.9)
    assert st[4].curtailed_slots == 4 and st[4].curtail_loss_wh == pytest.approx(4 * 7000 * 0.25)
    assert st[1].curtail_loss_wh == 0
    # whole site limited at 13:00: no free peer -> typical profile (W/kW) gives the reference
    whole = {i: [Interval(L(13), L(13, 15), 0)] for i in (1, 2, 3, 4)}
    for i in (1, 2, 3, 4):
        power[i][L(13)] = 0.0
    st2 = site_day_stats(devs, power, whole, {L(13).astimezone(TZ).time(): 500.0}, DAY, TZ)
    assert st2[4].curtail_loss_wh == pytest.approx(10_000 * 0.25) and st2[4].available_slots == 40


def test_days_to_refresh() -> None:
    assert days_to_refresh(L(1), ["Europe/Istanbul", "UTC"]) == [DAY - timedelta(days=2), DAY - timedelta(days=1), DAY]


async def test_rollup_and_api(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        devs = dict((await s.execute(select(DeviceRow.name, DeviceRow.id))).all())
        a, b = devs["GES01-INV11"], devs["GES01-INV12"]
        t, e = L(0) - timedelta(hours=2), {a: 1e6, b: 2e6}
        while t < L(2, d=DAY + timedelta(days=1)):
            day_time = L(8) <= t < L(18)
            for dev in (a, b):
                p = (5000.0 if dev == b and L(12) <= t < L(13) else 10_000.0) if day_time else 0.0
                e[dev] += p / 12
                s.add(MeasurementRow(ts=t, device_id=dev, org_id="demo", ac_power_w=p, energy_total_wh=e[dev]))
            t += timedelta(minutes=5)
        # limit history through the keepalive hook: same limit twice = one interval
        await track_intervals(s, "demo", [b], 50, None, L(12))
        await track_intervals(s, "demo", [b], 50, None, L(12, 30))
        await track_intervals(s, "demo", [b], None, None, L(13))
    async with sf() as s:
        iv = list(await s.scalars(select(CurtailIntervalRow)))
        assert [(x.pct, x.start, x.end) for x in iv] == [(50, L(12), L(13))]
    async with sf() as s, s.begin():
        assert await rollup_day(s, "demo", DAY) == 2
        assert await rollup_day(s, "demo", DAY) == 2  # idempotent
    async with sf() as s:
        rows = {r.device_id: r for r in await s.scalars(select(EnergyDailyRow))}
    assert rows[a].energy_wh == pytest.approx(100_000, rel=1e-3)
    assert rows[b].energy_wh == pytest.approx(95_000, rel=1e-3)
    assert rows[b].curtailed_slots == 4 and rows[b].curtail_loss_wh == pytest.approx(5000, rel=1e-3)
    assert rows[a].production_slots == 40 and rows[a].available_slots == 40
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        assert (await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})).status_code == 200
        q = {"start": DAY.isoformat(), "end": DAY.isoformat()}
        r = (await c.get("/analytics/energy", params=q)).json()
        m = (await c.get("/analytics/energy", params={**q, "group": "month", "site_id": 1})).json()
        bad = await c.get("/analytics/energy", params={"start": DAY.isoformat(), "end": "2026-01-01"})
        await c.aclose()
    assert r["rows"] == [r["total"] | {"period": DAY.isoformat(), "site": "GES01"}]
    assert r["total"]["energy_kwh"] == pytest.approx(195, rel=1e-3) and r["total"]["curtailed_h"] == 1.0
    assert r["total"]["curtail_loss_kwh"] == pytest.approx(5, rel=1e-3) and r["total"]["availability_pct"] == 100
    assert [x["device"] for x in m["rows"]] == ["GES01-INV11", "GES01-INV12"] and m["rows"][0]["period"] == "2026-04"
    assert bad.status_code == 422
