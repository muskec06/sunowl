import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime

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
from sunowl.db.schema import CurtailmentRow, DeviceRow, SiteRow
from sunowl.db.sync import sync_fleet

PW = "correct-horse-1"
USERS = {"admin": "a@demo.io", "operator": "op@demo.io", "viewer": "v@demo.io", "admin2": "a2@demo.io"}


class Api:
    def __init__(self, app: object, ids: dict[str, int]) -> None:
        self.app, self.ids = app, ids
        self.clients: dict[str, httpx.AsyncClient] = {}


@pytest.fixture
async def api(db_url: str) -> AsyncIterator[Api]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    ids: dict[str, int] = {}
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 3))
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        for role, email in USERS.items():
            await add_user(s, email=email, password=PW, org_id="demo", role=role.rstrip("2"))
        await add_user(s, email="z@zz.io", password=PW, org_id="zz")
        ids["site"] = (await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "demo", SiteRow.code == "GES01"))) or 0
        devs = list(await s.scalars(select(DeviceRow.id).where(DeviceRow.org_id == "demo").order_by(DeviceRow.id)))
        ids["dev"], ids["dev2"] = devs[0], devs[1]
        last = await s.get(DeviceRow, devs[2])  # GES01's third inverter sits on another string
        assert last is not None
        last.tags = ["string2"]
        ids["zdev"] = (await s.scalar(select(DeviceRow.id).where(DeviceRow.org_id == "zz"))) or 0
        t = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)
        s.add(
            CurtailmentRow(
                device_id=devs[0], org_id="demo", site_id=ids["site"], mode="dynamic", pct=40, set_at=t, refreshed_at=t
            )
        )
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    a = Api(app, ids)
    async with app.router.lifespan_context(app):
        for role, email in [*USERS.items(), ("zz", "z@zz.io")]:
            c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
            assert (await c.post("/auth/login", json={"email": email, "password": PW})).status_code == 200
            a.clients[role] = c
        try:
            yield a
        finally:
            for c in a.clients.values():
                await c.aclose()


async def test_preview(api: Api) -> None:
    op = api.clients["operator"]
    r = await op.post(
        "/commands/preview", json={"cmd_type": "set_power", "target": {"site_id": api.ids["site"]}, "pct": 50}
    )
    p = r.json()
    assert r.status_code == 200 and p["devices"] == 3 and p["nominal_kw"] == pytest.approx(82.8)
    assert p["limit_kw"] == pytest.approx(41.4) and p["needs_approval"] and p["mode"] == "dynamic"
    assert [s["code"] for s in p["sites"]] == ["GES01"]
    r = await op.post("/commands/preview", json={"cmd_type": "reset_power", "target": {"devices": [api.ids["dev"]]}})
    assert r.json()["devices"] == 1 and not r.json()["needs_approval"] and r.json()["mode"] is None
    bad = await op.post("/commands/preview", json={"cmd_type": "reset_power", "target": {"devices": [api.ids["zdev"]]}})
    assert bad.status_code == 404
    assert (
        await op.post("/commands/preview", json={"cmd_type": "set_power", "target": {"tag": "x"}})
    ).status_code == 422


async def test_create_approve_flow_and_roles(api: Api) -> None:
    op, admin, viewer = api.clients["operator"], api.clients["admin"], api.clients["viewer"]
    body = {"cmd_type": "set_power", "target": {"site_id": api.ids["site"]}, "pct": 60, "reason": "test"}
    assert (await viewer.post("/commands", json=body)).status_code == 403
    r = await op.post("/commands", json=body)
    assert r.status_code == 201
    cmd = r.json()
    assert cmd["status"] == "requested" and cmd["approval_required"] and cmd["requested_by"] == "op@demo.io"
    assert cmd["params"] == {"pct": 60, "reason": "test"} and cmd["mode"] == "dynamic"
    assert cmd["scope"] == {"sites": ["GES01"], "devices": 3, "nominal_kw": 82.8, "names": []}
    assert (await op.post(f"/commands/{cmd['id']}/approve")).status_code == 403  # operator cannot approve
    r = await admin.post(f"/commands/{cmd['id']}/approve")
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["approved_by"] == "a@demo.io"
    assert (await admin.post(f"/commands/{cmd['id']}/approve")).status_code == 409  # already approved

    # admin's own site-wide command needs another admin
    own = (await admin.post("/commands", json=body)).json()
    assert (await admin.post(f"/commands/{own['id']}/approve")).status_code == 403
    assert (await api.clients["admin2"].post(f"/commands/{own['id']}/approve")).status_code == 200

    # single device set_power is auto-approved
    auto = (
        await op.post("/commands", json={"cmd_type": "set_power", "target": {"devices": [api.ids["dev"]]}, "pct": 70})
    ).json()
    assert auto["status"] == "approved" and auto["device_id"] == api.ids["dev"]
    assert auto["scope"]["sites"] == ["GES01"] and auto["scope"]["names"] == ["GES01-INV11"]

    page = (await viewer.get("/commands", params={"limit": 2})).json()
    assert [c["id"] for c in page["items"]] == [auto["id"], own["id"]] and page["next_before_id"] == own["id"]
    rest = (await viewer.get("/commands", params={"before_id": page["next_before_id"]})).json()
    assert [c["id"] for c in rest["items"]] == [cmd["id"]] and rest["next_before_id"] is None
    assert [c["scope"]["devices"] for c in page["items"]] == [1, 3]
    tagged = (
        await op.post("/commands", json={**body, "target": {"site_id": api.ids["site"], "tag": "string1"}})
    ).json()
    assert tagged["scope"]["sites"] == ["GES01"] and tagged["site_id"] == api.ids["site"]  # GES02 has the tag too
    n = tagged["scope"]["devices"]
    assert n == 2  # narrower than the whole site
    p = await op.post("/commands/preview", json={**body, "target": {"site_id": api.ids["site"], "tag": "string1"}})
    assert p.json()["devices"] == n and [x["code"] for x in p.json()["sites"]] == ["GES01"]
    assert (await op.post("/commands", json={**body, "target": {"tag": "string1"}})).status_code == 422
    # the inverter page's target: a tag command counts only for inverters that carry the tag
    devs = (await viewer.get(f"/sites/{api.ids['site']}/devices")).json()
    inside = next(d["id"] for d in devs if "string1" in d["tags"] and d["id"] != api.ids["dev"])
    outside = next(d["id"] for d in devs if "string1" not in d["tags"])
    assert (await viewer.get(f"/devices/{inside}/setpoint")).json()["target_at"] == tagged["created_at"]
    assert (await viewer.get(f"/devices/{outside}/setpoint")).json()["target_at"] == own["created_at"]
    assert (await op.post(f"/commands/{tagged['id']}/cancel")).status_code == 200
    only = (await viewer.get("/commands", params={"device_id": api.ids["dev"]})).json()["items"]
    assert [c["id"] for c in only] == [auto["id"]]
    assert len((await viewer.get("/commands", params={"status": "approved,requested"})).json()["items"]) == 3
    assert (await viewer.get(f"/commands/{cmd['id']}")).json()["status"] == "approved"


async def test_reject_cancel_and_org_isolation(api: Api) -> None:
    op, admin, z = api.clients["operator"], api.clients["admin"], api.clients["zz"]
    body = {"cmd_type": "remote_off", "target": {"devices": [api.ids["dev2"]]}}
    c1 = (await op.post("/commands", json=body)).json()
    assert c1["status"] == "requested"  # remote_off needs approval
    r = await admin.post(f"/commands/{c1['id']}/reject", json={"reason": "gerek yok"})
    assert r.status_code == 200 and r.json()["status"] == "rejected"
    c2 = (await op.post("/commands", json=body)).json()
    assert (await api.clients["admin2"].post(f"/commands/{c2['id']}/cancel")).json()["status"] == "cancelled"
    assert (await op.post(f"/commands/{c2['id']}/cancel")).status_code == 409  # final state

    assert (await z.get(f"/commands/{c1['id']}")).status_code == 404
    assert (await z.post(f"/commands/{c1['id']}/approve")).status_code == 404
    assert (await z.get("/commands")).json()["items"] == []
    assert (await z.post("/commands", json=body)).status_code == 404  # device of another org
    assert (await z.get("/curtailments")).json() == []


async def test_curtailments(api: Api) -> None:
    rows = (await api.clients["viewer"].get("/curtailments", params={"site_id": api.ids["site"]})).json()
    assert (
        len(rows) == 1 and rows[0]["pct"] == 40 and rows[0]["mode"] == "dynamic" and rows[0]["device"].endswith("INV11")
    )


async def test_requires_login(api: Api) -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api.app), base_url="http://t") as c:  # type: ignore[arg-type]
        for path in ("/commands", "/curtailments", "/commands/1"):
            assert (await c.get(path)).status_code == 401
        assert (await c.post("/commands", json={})).status_code in (401, 422)
