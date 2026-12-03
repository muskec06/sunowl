"""Price provider interface, storage (manual wins), fetch job and API."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, PriceRow
from sunowl.db.sync import sync_fleet
from sunowl.prices.provider import HourPrice, SimPriceProvider, StaticProvider, day_hours
from sunowl.prices.store import PriceFetcher, load_prices, upsert_prices

PW = "correct-horse-1"
D = date(2026, 6, 21)
TZ = ZoneInfo("Europe/Istanbul")


def test_day_hours_utc_and_dst() -> None:
    h = day_hours(D)
    assert len(h) == 24 and h[0] == datetime(2026, 6, 20, 21, 0, tzinfo=UTC)
    assert len(day_hours(date(2026, 3, 29), ZoneInfo("Europe/Berlin"))) == 23  # spring forward
    assert len(day_hours(date(2026, 10, 25), ZoneInfo("Europe/Berlin"))) == 25


async def test_sim_provider_is_deterministic_and_shaped() -> None:
    a = await SimPriceProvider(seed=1).fetch_day(D)
    assert a == await SimPriceProvider(seed=1).fetch_day(D)
    assert [p.ts for p in a] == day_hours(D)
    by_hour = {p.ts.astimezone(TZ).hour: p.price for p in a}
    assert by_hour[20] > by_hour[13]  # evening peak above the solar dip
    assert all(-100 <= p.price <= 3400 for p in a)
    days = [await SimPriceProvider(seed=1).fetch_day(D + timedelta(days=i)) for i in range(30)]
    assert any(min(p.price for p in d) <= 0 for d in days)  # some days have zero/negative midday prices


@pytest.fixture
async def sf(db_url: str) -> AsyncIterator[object]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    yield session_factory(eng)
    await eng.dispose()


async def test_manual_entry_is_not_overwritten(sf) -> None:  # type: ignore[no-untyped-def]
    now = datetime(2026, 6, 20, 12, tzinfo=UTC)
    hours = day_hours(D)
    async with sf() as s, s.begin():
        await upsert_prices(s, "demo", [HourPrice(hours[0], 100.0), HourPrice(hours[1], 200.0)], "manual", now)
        await upsert_prices(s, "demo", [HourPrice(t, 999.0) for t in hours], "sim", now)
        await upsert_prices(s, "zz", [HourPrice(hours[0], 5.0)], "sim", now)
    async with sf() as s:
        rows = await load_prices(s, "demo", hours[0], hours[-1] + timedelta(hours=1))
    assert [(r.price, r.source) for r in rows[:3]] == [(100.0, "manual"), (200.0, "manual"), (999.0, "sim")]
    assert len(rows) == 24
    async with sf() as s, s.begin():
        await upsert_prices(s, "demo", [HourPrice(hours[0], 150.0)], "manual", now)  # manual may correct manual
    async with sf() as s:
        assert (await load_prices(s, "demo", hours[0], hours[1]))[0].price == 150.0


async def test_fetcher_publish_time_retry_and_backoff(sf) -> None:  # type: ignore[no-untyped-def]
    tomorrow = D + timedelta(days=1)
    prov = StaticProvider({D: [1.0] * 24, tomorrow: [2.0] * 24}, fail=1)
    clock = [datetime(2026, 6, 21, 7, 0, tzinfo=UTC)]  # 10:00 local: only today is wanted
    f = PriceFetcher("demo", prov, sf, now=lambda: clock[0])
    assert f.wanted(clock[0]) == [D]
    assert await f.tick() == {"fetched": 0, "failed": 1}
    clock[0] += timedelta(minutes=2)
    assert await f.tick() == {"fetched": 0, "failed": 0}  # backing off (5 min)
    clock[0] += timedelta(minutes=4)
    assert await f.tick() == {"fetched": 1, "failed": 0}
    calls = prov.calls
    assert await f.tick() == {"fetched": 0, "failed": 0} and prov.calls == calls  # complete: no request
    clock[0] = datetime(2026, 6, 21, 11, 0, tzinfo=UTC)  # 14:00 local: EPİAŞ not out yet, no request
    assert f.wanted(clock[0]) == [D] and await f.tick() == {"fetched": 0, "failed": 0} and prov.calls == calls
    clock[0] = datetime(2026, 6, 21, 11, 5, tzinfo=UTC)  # 14:05 local: tomorrow too
    assert await f.tick() == {"fetched": 1, "failed": 0}
    calls = prov.calls
    for _ in range(3):  # one successful fetch per day is enough
        clock[0] += timedelta(minutes=5)
        assert await f.tick() == {"fetched": 0, "failed": 0}
    assert prov.calls == calls
    async with sf() as s:
        n = await s.scalar(select(PriceRow.price).where(PriceRow.ts == day_hours(tomorrow)[5]))
    assert n == 2.0
    late = PriceFetcher("demo", StaticProvider({}), sf, now=lambda: datetime(2026, 6, 22, 11, 10, tzinfo=UTC))
    assert (await late.tick())["failed"] == 1  # 23rd not published yet


async def test_api_list_and_manual(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 1))
        await add_user(s, email="a@demo.io", password=PW, org_id="demo")
        await add_user(s, email="o@demo.io", password=PW, org_id="demo", role="operator")
        await upsert_prices(s, "demo", await SimPriceProvider().fetch_day(D), "sim", datetime.now(UTC))
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c = {}
        for k, email in (("admin", "a@demo.io"), ("op", "o@demo.io")):
            c[k] = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
            assert (await c[k].post("/auth/login", json={"email": email, "password": PW})).status_code == 200
        try:
            start = "2026-06-21T00:00:00+03:00"
            r = await c["op"].get("/prices", params={"start": start, "end": "2026-06-22T00:00:00+03:00"})
            assert r.status_code == 200 and len(r.json()) == 24 and r.json()[0]["source"] == "sim"
            assert (await c["op"].get("/prices", params={"start": "2026-06-21T00:00:00"})).status_code == 422
            body = {"day": "2026-06-21", "prices": [500.0] * 24}
            assert (await c["op"].put("/prices/manual", json=body)).status_code == 403
            assert (await c["admin"].put("/prices/manual", json={**body, "prices": [1.0] * 23})).status_code == 422
            r = await c["admin"].put("/prices/manual", json=body)
            assert r.status_code == 200 and {p["source"] for p in r.json()} == {"manual"} and len(r.json()) == 24
        finally:
            for x in c.values():
                await x.aclose()
    eng = make_engine(db_url)
    async with session_factory(eng)() as s:
        assert await s.scalar(select(AuditRow.target).where(AuditRow.action == "prices.manual")) == "PTF:2026-06-21"
    await eng.dispose()
