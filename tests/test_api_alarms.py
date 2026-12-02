import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Org
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, DeviceRow, EventRow, SiteRow
from sunowl.db.sync import sync_fleet

PW = "correct-horse-1"
T0 = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)


@pytest.fixture
async def api(db_url: str) -> AsyncIterator[tuple[dict[str, httpx.AsyncClient], dict[str, int]]]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    ids: dict[str, int] = {}
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 2))
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        await add_user(s, email="a@demo.io", password=PW, org_id="demo")
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        await add_user(s, email="z@zz.io", password=PW, org_id="zz")
        sites = dict((await s.execute(select(SiteRow.code, SiteRow.id).where(SiteRow.org_id == "demo"))).all())
        dev = await s.scalar(select(DeviceRow.id).where(DeviceRow.org_id == "demo").order_by(DeviceRow.id))
        assert dev is not None
        ids |= {"s1": sites["GES01"], "s2": sites["GES02"], "dev": dev}
        rows = [
            ("GES01", dev, "critical", "alarm:38", None, None),
            ("GES01", None, "critical", "gateway_down", None, T0),  # acked
            ("GES01", dev, "warning", "underperf", T0, None),  # closed
            ("GES02", None, "warning", "temp_high", None, None),
            ("GES02", None, "info", "comm", None, None),  # not an alarm (kind comm)
        ]
        for i, (site, d, sev, code, cleared, ack) in enumerate(rows):
            e = EventRow(
                org_id="demo",
                ts=T0 + timedelta(minutes=i),
                site_id=sites[site],
                device_id=d,
                kind="comm" if code == "comm" else "alarm",
                severity=sev,
                code=code,
                message=f"m-{code}",
                cleared_at=cleared,
                ack_at=ack,
                ack_by="x@demo.io" if ack else None,
                data={"source": "s", "repeats": 2 if code == "alarm:38" else 0},
            )
            s.add(e)
            await s.flush()
            ids[code] = e.id
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    clients: dict[str, httpx.AsyncClient] = {}
    async with app.router.lifespan_context(app):
        for name, email in (("admin", "a@demo.io"), ("viewer", "v@demo.io"), ("zz", "z@zz.io")):
            c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
            assert (await c.post("/auth/login", json={"email": email, "password": PW})).status_code == 200
            clients[name] = c
        try:
            yield clients, ids
        finally:
            for c in clients.values():
                await c.aclose()


async def test_filters(api: tuple[dict[str, httpx.AsyncClient], dict[str, int]]) -> None:
    c, ids = api
    v = c["viewer"]
    codes = lambda r: [i["code"] for i in r.json()["items"]]  # noqa: E731
    assert codes(await v.get("/alarms")) == ["temp_high", "gateway_down", "alarm:38"]  # active, newest first
    assert codes(await v.get("/alarms", params={"state": "open"})) == ["temp_high", "alarm:38"]
    assert codes(await v.get("/alarms", params={"state": "acked"})) == ["gateway_down"]
    assert codes(await v.get("/alarms", params={"state": "closed"})) == ["underperf"]
    assert len((await v.get("/alarms", params={"state": "all"})).json()["items"]) == 4
    assert codes(await v.get("/alarms", params={"site_id": ids["s1"], "severity": "critical"})) == [
        "gateway_down",
        "alarm:38",
    ]
    assert codes(await v.get("/alarms", params={"device_id": ids["dev"], "state": "all"})) == ["underperf", "alarm:38"]
    one = (await v.get("/alarms", params={"limit": 1})).json()
    assert one["next_before_id"] == ids["temp_high"]
    a = (await v.get(f"/alarms/{ids['alarm:38']}")).json()
    assert a["site"] == "GES01" and a["device"] == "GES01-INV11" and a["repeats"] == 2 and a["notes"] == []
    assert (await v.get("/alarms", params={"severity": "bad"})).status_code == 422
    assert (await v.get(f"/alarms/{ids['comm']}")).status_code == 404  # comm events are not alarms
    assert (await c["zz"].get(f"/alarms/{ids['alarm:38']}")).status_code == 404
    assert (await c["zz"].get("/alarms")).json()["items"] == []


async def test_summary(api: tuple[dict[str, httpx.AsyncClient], dict[str, int]]) -> None:
    c, ids = api
    s = {x["site_id"]: x for x in (await c["viewer"].get("/alarms/summary")).json()}
    assert s[ids["s1"]] == {"site_id": ids["s1"], "critical": 2, "warning": 0, "info": 0, "unacked": 1}
    assert s[ids["s2"]]["warning"] == 1 and s[ids["s2"]]["unacked"] == 1


async def test_ack_and_notes(api: tuple[dict[str, httpx.AsyncClient], dict[str, int]], db_url: str) -> None:
    c, ids = api
    url = f"/alarms/{ids['alarm:38']}"
    assert (await c["viewer"].post(f"{url}/ack")).status_code == 403
    assert (await c["viewer"].post(f"{url}/notes", json={"text": "x"})).status_code == 403
    r = (await c["admin"].post(f"{url}/ack")).json()
    assert r["ack_by"] == "a@demo.io" and r["ack_at"]
    again = (await c["admin"].post(f"{url}/ack")).json()
    assert again["ack_at"] == r["ack_at"]  # idempotent
    await c["admin"].post(f"{url}/notes", json={"text": "  ekip yolda  "})
    n = (await c["admin"].post(f"{url}/notes", json={"text": "sigorta değişti"})).json()["notes"]
    assert [x["text"] for x in n] == ["ekip yolda", "sigorta değişti"] and n[0]["by"] == "a@demo.io"
    assert (await c["admin"].post(f"{url}/notes", json={"text": ""})).status_code == 422
    assert (await c["zz"].post(f"{url}/ack")).status_code in (403, 404)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s:
        actions = list(await s.scalars(select(AuditRow.action).where(AuditRow.target == f"alarm:{ids['alarm:38']}")))
        assert actions == ["alarm.acked", "alarm.note", "alarm.note"]
    await eng.dispose()
