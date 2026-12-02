import asyncio
import csv
import io
from collections.abc import AsyncIterator

import httpx
import pytest
from sqlalchemy import delete, text, update
from sqlalchemy.exc import DBAPIError

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Org
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow
from sunowl.db.sync import sync_fleet

PW = "correct-horse-1"


@pytest.fixture
async def clients(db_url: str) -> AsyncIterator[dict[str, httpx.AsyncClient]]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        await add_user(s, email="a@demo.io", password=PW, org_id="demo")
        await add_user(s, email="op@demo.io", password=PW, org_id="demo", role="operator", actor="a@demo.io")
        await add_user(s, email="z@zz.io", password=PW, org_id="zz")
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    out: dict[str, httpx.AsyncClient] = {}
    async with app.router.lifespan_context(app):
        for name, email in (("admin", "a@demo.io"), ("op", "op@demo.io"), ("zz", "z@zz.io")):
            c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
            assert (await c.post("/auth/login", json={"email": email, "password": PW})).status_code == 200
            out[name] = c
        try:
            yield out
        finally:
            for c in out.values():
                await c.aclose()


async def test_actions_are_audited_and_filtered(clients: dict[str, httpx.AsyncClient]) -> None:
    admin, op = clients["admin"], clients["op"]
    assert (await op.post("/auth/login", json={"email": "op@demo.io", "password": "wrong"})).status_code == 401
    me = (await op.get("/auth/me")).json()
    assert (await admin.put(f"/users/{me['id']}/role", json={"role": "viewer"})).status_code == 200
    await admin.put(f"/users/{me['id']}/role", json={"role": "operator"})
    sites = (await admin.get("/sites")).json()
    cmd = (
        await admin.post("/commands", json={"cmd_type": "set_power", "target": {"site_id": sites[0]["id"]}, "pct": 50})
    ).json()

    page = (await admin.get("/audit", params={"limit": 500})).json()
    actions = [i["action"] for i in page["items"]]
    for a in ("user.created", "auth.login", "auth.login_failed", "user.role_changed", "command.requested"):
        assert a in actions, a
    assert all(i["action"] != "auth.login" or i["data"]["ip"] for i in page["items"])

    roles = (await admin.get("/audit", params={"action": "user.role_changed"})).json()["items"]
    assert [(i["data"]["old"], i["data"]["new"]) for i in roles] == [("viewer", "operator"), ("operator", "viewer")]
    assert roles[0]["actor"] == "a@demo.io" and roles[0]["target"] == f"user:{me['id']}"
    cmds = (await admin.get("/audit", params={"action": "command.", "target": f"command:{cmd['id']}"})).json()["items"]
    assert [i["action"] for i in cmds] == ["command.requested"]
    by_actor = (await admin.get("/audit", params={"actor": "OP@demo"})).json()["items"]
    assert by_actor and all(i["actor"] == "op@demo.io" for i in by_actor)

    p1 = (await admin.get("/audit", params={"limit": 2})).json()
    p2 = (await admin.get("/audit", params={"limit": 2, "before_id": p1["next_before_id"]})).json()
    assert p1["next_before_id"] and p2["items"][0]["id"] < p1["items"][-1]["id"]
    future = (await admin.get("/audit", params={"from": "2100-01-01T00:00:00Z"})).json()
    assert future["items"] == []
    assert (await admin.get("/audit", params={"from": "2026-01-01T00:00:00"})).status_code == 422


async def test_csv_and_access(clients: dict[str, httpx.AsyncClient]) -> None:
    admin = clients["admin"]
    r = await admin.get("/audit.csv", params={"action": "auth."})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text_body = r.content.decode("utf-8")
    assert text_body.startswith("﻿")
    rows = list(csv.reader(io.StringIO(text_body.lstrip("﻿"))))
    assert rows[0] == ["id", "ts_utc", "ts_local", "actor", "action", "target", "data"]
    assert len(rows) == 3 and {r[4] for r in rows[1:]} == {"auth.login"}  # two demo logins in the fixture
    assert '"ip"' in rows[1][6] and rows[1][1].endswith("+00:00") and len(rows[1][2]) == 19

    assert (await clients["op"].get("/audit")).status_code == 403
    assert (await clients["op"].get("/audit.csv")).status_code == 403
    z = (await clients["zz"].get("/audit")).json()["items"]
    assert z and all(i["actor"] in ("cli", "z@zz.io") for i in z)


async def test_audit_log_is_append_only(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        s.add(AuditRow(org_id="demo", actor="x", action="test", target=None, data=None))
    for stmt in (
        update(AuditRow).values(actor="y"),
        delete(AuditRow),
        text("TRUNCATE audit_log"),
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            async with session_factory(eng)() as s, s.begin():
                await s.execute(stmt)
    async with session_factory(eng)() as s:
        assert (await s.execute(text("SELECT actor FROM audit_log"))).scalar_one() == "x"
    await eng.dispose()
