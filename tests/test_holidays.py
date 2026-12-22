"""Holiday list API and its effect on the plan (ek/14)."""

import asyncio
from datetime import date
from typing import Any

import httpx

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.holidays import holiday_dates
from sunowl.db.migrate import upgrade
from sunowl.db.schema import OrgRow
from sunowl.db.sync import sync_fleet

PW = "correct-horse-1"


def test_malformed_entries_do_not_stop_the_scheduler() -> None:
    org = OrgRow(id="a", name="a", settings={"holidays": ["2027-01-01", "nope", None]})
    assert holiday_dates(org) == [date(2027, 1, 1)] and holiday_dates(None) == []


async def test_holidays_change_the_plan(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        await add_user(s, email="admin@a.io", password=PW, org_id="demo")
        await add_user(s, email="view@a.io", password=PW, org_id="demo", role="viewer")
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))

    async def bands(c: httpx.AsyncClient) -> list[dict[str, Any]]:
        r = await c.get("/curtail/plan", params={"start": "2027-05-19T00:00:00+03:00", "hours": 24})
        return r.json()["sites"][0]["bands"]

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        await c.post("/auth/login", json={"email": "admin@a.io", "password": PW})
        spec = {"pct": 40, "start": "11:00", "end": "14:00", "holidays": "only"}
        assert (await c.post("/curtail/rules", json={"kind": "schedule", "name": "h", "spec": spec})).status_code == 201
        assert await bands(c) == [] and (await c.get("/holidays")).json() == []
        days = [{"day": "2027-05-19", "name": " Gençlik "}, {"day": "2027-01-01"}]
        r = await c.post("/holidays", json={"days": days})
        assert r.json() == [{"day": "2027-01-01", "name": ""}, {"day": "2027-05-19", "name": "Gençlik"}]
        assert len(await bands(c)) == 1
        r = await c.post("/holidays", json={"days": [{"day": "2027-05-19"}]})  # no name given: the old one stays
        assert r.json()[1]["name"] == "Gençlik"
        async with sf() as s, s.begin():
            await sync_fleet(s, sim_fleet(1, 2))  # a config sync keeps the list
        assert len((await c.delete("/holidays/2027-05-19")).json()) == 1
        assert (await c.delete("/holidays/2027-05-19")).status_code == 404
        assert await bands(c) == []
        for bad in ({"days": []}, {"days": [{"day": "2027-02-30"}]}):
            assert (await c.post("/holidays", json=bad)).status_code == 422
        log = (await c.get("/audit", params={"action": "org."})).json()["items"]
        assert [x["action"] for x in log] == ["org.holiday_removed", "org.holidays_added"]
        await c.post("/auth/login", json={"email": "view@a.io", "password": PW})
        assert (await c.get("/holidays")).status_code == 200
        assert (await c.post("/holidays", json={"days": days})).status_code == 403
        assert (await c.delete("/holidays/2027-01-01")).status_code == 403
    await eng.dispose()
