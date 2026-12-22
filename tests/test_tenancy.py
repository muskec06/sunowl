"""Multi-tenancy: every API operation and the live stream, seen from org A, must not reveal or change org B's data.

The operation list comes from the OpenAPI schema, so a new endpoint fails this test until its path/query
parameters and request body have an entry here (D-080).
"""

import asyncio
import json
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import asyncpg
import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Fleet, Org
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.orgs import OrgLimitError, create_org, set_active, set_limits, usage
from sunowl.db.schema import (
    CommandRow,
    CurtailIntervalRow,
    CurtailmentRow,
    CurtailRuleRow,
    DeviceRow,
    DeviceStatusRow,
    EnergyDailyRow,
    EventRow,
    GatewayHealthRow,
    GatewayRow,
    MaintenanceRow,
    MeasurementRow,
    PriceRow,
    SiteDailyRow,
    SiteRow,
    UserRow,
)
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import plain_dsn

PW = "correct-horse-1"
MARK = "zqx"  # every org-B name/e-mail/message contains it; no org-A response may
T0 = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)
DAY = date(2026, 6, 21)
SECRET = "t" * 32


def b_fleet() -> Fleet:
    raw = sim_fleet(1, 2).model_dump_json().replace("GES", MARK.upper())
    return Fleet.model_validate(json.loads(raw)).model_copy(update={"org": Org(id="b", name=f"{MARK} Org")})


@dataclass
class World:
    url: str
    a_admin: int
    a_viewer: int
    b_user: int
    b_site: int
    b_dev: int
    b_cmd: int
    b_alarm: int
    b_rule: int
    a_site: int
    b_maint: int = 0


async def seed(url: str) -> World:
    await asyncio.to_thread(upgrade, url)
    eng = make_engine(url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2).model_copy(update={"org": Org(id="a", name="A Org")}))
        await sync_fleet(s, b_fleet())
        a_admin = (await add_user(s, email="admin@a.io", password=PW, org_id="a")).id
        a_viewer = (await add_user(s, email="viewer@a.io", password=PW, org_id="a")).id
        b_user = (await add_user(s, email=f"{MARK}@b.io", password=PW, org_id="b", name=MARK)).id
        a_site = await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "a"))
        b_site = await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "b"))
        b_gw = await s.scalar(select(GatewayRow.id).where(GatewayRow.org_id == "b"))
        b_dev = await s.scalar(select(DeviceRow.id).where(DeviceRow.org_id == "b").order_by(DeviceRow.id))
        assert a_site and b_site and b_gw and b_dev
        s.add(
            DeviceStatusRow(
                device_id=b_dev,
                org_id="b",
                status="online",
                last_seen=T0,
                consecutive_failures=0,
                last_values={"ac_power_w": 4242.0},
                static_info={"serial_number": f"{MARK}-SN"},
            )
        )
        s.add(GatewayHealthRow(gateway_id=b_gw, org_id="b", ts=T0, connected=True))
        for m in range(0, 120, 5):
            s.add(
                MeasurementRow(
                    ts=T0 + timedelta(minutes=m),
                    device_id=b_dev,
                    org_id="b",
                    ac_power_w=4242.0,
                    energy_total_wh=1e6 + m,
                    extra={"x_note": MARK},
                )
            )
        alarm = EventRow(
            org_id="b",
            ts=T0,
            site_id=b_site,
            device_id=b_dev,
            kind="alarm",
            severity="critical",
            code="E1",
            message=f"{MARK} alarm",
        )
        cmd = CommandRow(
            org_id="b",
            requested_by=f"{MARK}@b.io",
            site_id=b_site,
            cmd_type="set_power",
            target={"site_id": b_site},
            mode="dynamic",
            params={"pct": 40, "reason": MARK},
            status="requested",
            approval_required=True,
        )
        rule = CurtailRuleRow(
            org_id="b",
            kind="schedule",
            name=f"{MARK} rule",
            spec={"pct": 50, "sites": []},
            updated_at=T0,
            updated_by=f"{MARK}@b.io",
        )
        s.add_all([alarm, cmd, rule])
        await s.flush()
        s.add(
            CurtailmentRow(
                device_id=b_dev,
                org_id="b",
                site_id=b_site,
                command_id=cmd.id,
                mode="dynamic",
                pct=40,
                set_at=T0,
                refreshed_at=T0,
            )
        )
        s.add(CurtailIntervalRow(org_id="b", device_id=b_dev, command_id=cmd.id, pct=40, start=T0))
        s.add(PriceRow(org_id="b", market="PTF", ts=T0, price=4242.0, source="manual", fetched_at=T0))
        s.add(
            EnergyDailyRow(
                device_id=b_dev,
                day=DAY,
                org_id="b",
                site_id=b_site,
                energy_wh=4242.0,
                curtail_loss_wh=1.0,
                curtailed_slots=1,
                production_slots=40,
                available_slots=40,
                computed_at=T0,
            )
        )
        s.add(SiteDailyRow(site_id=b_site, day=DAY, org_id="b", inverter_wh=4242.0, computed_at=T0))
        maint = MaintenanceRow(
            org_id="b",
            site_id=b_site,
            starts_at=T0,
            ends_at=datetime.now(UTC) + timedelta(days=1),
            reason=f"{MARK} bakım",
            created_by=f"{MARK}@b.io",
            created_at=T0,
        )
        s.add(maint)
        await s.flush()
        ids = (cmd.id, alarm.id, rule.id)
    await eng.dispose()
    return World(url, a_admin, a_viewer, b_user, b_site, b_dev, *ids, a_site=a_site, b_maint=maint.id)


@pytest.fixture
async def world(db_url: str) -> AsyncIterator[tuple[httpx.AsyncClient, World]]:
    w = await seed(db_url)
    app = create_app(Settings(database_url=db_url, jwt_secret=SECRET))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        yield c, w


# Operations that do not touch tenant data at all.
EXEMPT = {
    "POST /auth/login",
    "POST /auth/refresh",
    "POST /auth/logout",
    "POST /auth/login/2fa",
    "POST /auth/2fa/setup",  # the caller's own account only (tests/test_2fa.py)
    "POST /auth/2fa/enable",
    "POST /auth/2fa/backup-codes",
    "POST /auth/2fa/disable",
    "POST /auth/password",  # the caller's own account only (tests/test_login_security.py)
    "GET /version",
    "GET /health",
    "GET /profiles/{name}/enums",  # device profiles are global product data, not tenant data
    "GET /profiles/{name}/strings",
}
# Operations that legitimately act on org A's own data when given org B's ids in the body (B is unaffected).
OWN_ORG_WRITES = {
    "POST /users",
    "PUT /prices/manual",
    "POST /curtail/rules",
    "PUT /org/security",
    "POST /holidays",
    "PUT /org/notify",
}
# B's id in the path -> 404
STRICT_404 = {"user_id", "site_id", "device_id", "cmd_id", "alarm_id", "rule_id", "window_id"}


def path_values(w: World) -> dict[str, Any]:
    return {
        "user_id": w.b_user,
        "site_id": w.b_site,
        "device_id": w.b_dev,
        "cmd_id": w.b_cmd,
        "alarm_id": w.b_alarm,
        "rule_id": w.b_rule,
        "window_id": w.b_maint,
        "name": "abb_trio_gt05",
        "day": "2027-01-01",
    }


def query_values(w: World) -> dict[str, Any]:
    day = DAY.isoformat()
    return {
        "site_id": w.b_site,
        "device_id": w.b_dev,
        "from": (T0 - timedelta(hours=1)).isoformat(),
        "to": (T0 + timedelta(hours=3)).isoformat(),
        "start": day,
        "end": day,
        "point": "ac_power_w",
        "day": day,
    }


def bodies(w: World) -> dict[str, list[Any]]:
    sp = {"cmd_type": "set_power", "pct": 40, "mode": "dynamic"}
    rule = {"kind": "schedule", "name": "a rule", "spec": {"pct": 50, "sites": ["X01"]}}
    return {
        "POST /users": [{"email": "new@a.io", "password": PW}],
        "PUT /users/{user_id}/role": [{"role": "viewer"}],
        "PUT /users/{user_id}/active": [{"active": False}],
        "POST /commands/preview": [{**sp, "target": {"site_id": w.b_site}}, {**sp, "target": {"devices": [w.b_dev]}}],
        "POST /commands": [{**sp, "target": {"site_id": w.b_site}}, {**sp, "target": {"devices": [w.b_dev]}}],
        "POST /commands/{cmd_id}/reject": [{"reason": "x"}],
        "POST /alarms/{alarm_id}/notes": [{"text": "x"}],
        "PUT /prices/manual": [{"day": DAY.isoformat(), "prices": [1.0] * 24}],
        "POST /curtail/rules": [rule],
        "PUT /curtail/rules/{rule_id}": [rule],
        "PUT /sites/{site_id}/auto-curtail": [{"enabled": True}],
        "PUT /org/security": [{"require_2fa": False}],
        "PUT /org/notify": [
            {"version": 0, "rules": [], "quiet_hours": None, "quiet_min_severity": "critical", "summary_at": None}
        ],
        "POST /org/notify/test": [{"rule": "x"}],
        "POST /holidays": [{"days": [{"day": DAY.isoformat()}]}],
        "POST /maintenance": [
            {"site_id": w.b_site, "hours": 1, "reason": "x"},
            {"site_id": w.a_site, "device_id": w.b_dev, "hours": 1, "reason": "x"},
        ],
    }


def operations(app_openapi: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (m.upper(), path, op)
        for path, ops in app_openapi["paths"].items()
        for m, op in ops.items()
        if f"{m.upper()} {path}" not in EXEMPT
    ]


async def test_every_operation_isolated(world: tuple[httpx.AsyncClient, World]) -> None:
    c, w = world
    assert (await c.post("/auth/login", json={"email": "admin@a.io", "password": PW})).status_code == 200
    spec = (await c.get("/openapi.json")).json()
    pv, qv, bv = path_values(w), query_values(w), bodies(w)
    ops = operations(spec)
    assert len(ops) >= 40
    calls = 0
    for method, path, op in ops:
        key = f"{method} {path}"
        params = op.get("parameters", [])
        path_p = {p["name"] for p in params if p["in"] == "path"}
        missing = path_p - pv.keys()
        assert not missing, f"{key}: tenancy test needs a value for path parameter(s) {missing}"
        q_req = {p["name"] for p in params if p["in"] == "query" and p.get("required")}
        assert q_req <= qv.keys(), f"{key}: tenancy test needs a value for query parameter(s) {q_req - qv.keys()}"
        has_body = "requestBody" in op
        assert not has_body or key in bv, f"{key}: tenancy test needs a request body"
        url = path.format(**{k: pv[k] for k in path_p})
        q_all = {p["name"] for p in params if p["in"] == "query"}
        variants = [{k: qv[k] for k in q_req}]  # required only: default scoping
        scoped = {k: qv[k] for k in q_all & {"site_id", "device_id"}}
        if scoped:
            variants.append({**variants[0], **scoped})  # B's ids as filters
        for query in variants:
            for body in bv.get(key, [None]):
                r = await c.request(method, url, params=query, json=body)
                calls += 1
                ctx = f"{key} {query} {body} -> {r.status_code} {r.text[:200]}"
                assert r.status_code < 500, ctx
                if path_p & STRICT_404:
                    assert r.status_code == 404, ctx
                elif scoped and query is variants[-1] and key not in OWN_ORG_WRITES:
                    assert r.status_code in (403, 404, 422) or r.is_success, ctx
                if r.is_success:
                    assert MARK not in r.text.lower(), ctx
                    if key == "GET /prices":
                        assert "4242" not in r.text, ctx
                    if key in ("POST /commands", "POST /commands/preview"):
                        raise AssertionError(f"command against org B accepted: {ctx}")
    assert calls >= 50
    # B is unchanged
    eng = make_engine(w.url)
    async with session_factory(eng)() as s:
        assert (await s.get(CommandRow, w.b_cmd)).status == "requested"  # type: ignore[union-attr]
        alarm = await s.get(EventRow, w.b_alarm)
        assert alarm is not None and alarm.ack_at is None and not (alarm.data or {}).get("notes")
        rule = await s.get(CurtailRuleRow, w.b_rule)
        assert rule is not None and rule.name == f"{MARK} rule"
        assert not (await s.get(SiteRow, w.b_site)).auto_curtail  # type: ignore[union-attr]
        assert (await s.get(MaintenanceRow, w.b_maint)).ended_at is None  # type: ignore[union-attr]
        assert (await s.scalar(select(MaintenanceRow.id).where(MaintenanceRow.org_id == "a"))) is None
        bu = await s.get(UserRow, w.b_user)
        assert bu is not None and bu.active and bu.role == "admin"
        assert [p.price for p in await s.scalars(select(PriceRow).where(PriceRow.org_id == "b"))] == [4242.0]
        assert (await s.scalar(select(CommandRow.id).where(CommandRow.org_id == "a"))) is None
        new = await s.scalar(select(UserRow).where(UserRow.email == "new@a.io"))
        assert new is not None and new.org_id == "a"
    await eng.dispose()


async def test_viewer_cannot_manage_org_or_users(world: tuple[httpx.AsyncClient, World]) -> None:
    c, w = world
    await c.post("/auth/login", json={"email": "viewer@a.io", "password": PW})
    assert (await c.get("/org")).status_code == 403
    assert (await c.post("/users", json={"email": "x@a.io", "password": PW})).status_code == 403
    assert (await c.put(f"/users/{w.a_admin}/active", json={"active": False})).status_code == 403
    assert (await c.get(f"/users/{w.a_viewer}")).status_code == 200


async def test_limits_and_user_admin(world: tuple[httpx.AsyncClient, World]) -> None:
    c, w = world
    await c.post("/auth/login", json={"email": "admin@a.io", "password": PW})
    o = (await c.get("/org")).json()
    assert o["id"] == "a" and o["sites"] == {"used": 1, "max": None} and o["devices"]["used"] == 2
    assert o["users"]["used"] == 2
    eng = make_engine(w.url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await set_limits(s, "a", max_sites=1, max_devices=3, max_users=3)
    r = await c.post("/users", json={"email": "third@a.io", "password": PW, "role": "operator"})
    assert r.status_code == 201 and r.json()["org_id"] == "a" and r.json()["role"] == "operator"
    r = await c.post("/users", json={"email": "fourth@a.io", "password": PW})
    assert r.status_code == 409 and "kullanıcı sınırı" in r.json()["error"]["message"]
    assert (await c.post("/users", json={"email": "bad", "password": PW})).status_code == 422
    third = (await c.get("/users")).json()[-1]
    assert (await c.put(f"/users/{third['id']}/active", json={"active": False})).status_code == 200
    assert (await c.post("/users", json={"email": "fourth@a.io", "password": PW})).status_code == 201
    r = await c.put(f"/users/{third['id']}/active", json={"active": True})
    assert r.status_code == 409  # re-activating would exceed the limit
    assert (await c.put(f"/users/{w.a_admin}/active", json={"active": False})).status_code == 409  # not yourself
    # config sync above the site/device limit rolls back
    with pytest.raises(OrgLimitError, match="cihaz sınırı"):
        async with sf() as s, s.begin():
            await sync_fleet(s, sim_fleet(1, 4).model_copy(update={"org": Org(id="a", name="A Org")}))
    with pytest.raises(OrgLimitError, match="saha sınırı"):
        async with sf() as s, s.begin():
            await sync_fleet(s, sim_fleet(2, 1).model_copy(update={"org": Org(id="a", name="A Org")}))
    async with sf() as s:
        assert (await usage(s, "a")).devices == 2  # unchanged
    async with sf() as s, s.begin():
        await set_limits(s, "a", max_sites=None, max_devices=None, max_users=None)
        await sync_fleet(s, sim_fleet(1, 4).model_copy(update={"org": Org(id="a", name="A Org")}))
    await eng.dispose()


async def test_suspended_org(world: tuple[httpx.AsyncClient, World]) -> None:
    c, w = world
    assert (await c.post("/auth/login", json={"email": "admin@a.io", "password": PW})).status_code == 200
    assert (await c.get("/sites")).status_code == 200
    eng = make_engine(w.url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await set_active(s, "a", False)
    assert (await c.get("/sites")).status_code == 401  # existing access token stops working
    assert (await c.post("/auth/refresh")).status_code == 401
    r = await c.post("/auth/login", json={"email": "admin@a.io", "password": PW})
    assert r.status_code == 403 and "askıda" in r.json()["error"]["message"]
    with pytest.raises(ValueError, match="askıda"):
        async with sf() as s, s.begin():
            await add_user(s, email="late@a.io", password=PW, org_id="a")
    async with sf() as s, s.begin():
        await set_active(s, "a", True)
        with pytest.raises(ValueError, match="zaten var"):
            await create_org(s, "a")
        with pytest.raises(ValueError, match="geçersiz"):
            await create_org(s, "Bad Org!")
        await create_org(s, "c", "C Ltd")
    assert (await c.post("/auth/login", json={"email": "admin@a.io", "password": PW})).status_code == 200
    await eng.dispose()


async def _b_power(url: str, dev: int, w: float) -> None:
    conn = await asyncpg.connect(plain_dsn(url))
    try:
        await conn.execute(
            "UPDATE device_status SET last_values = jsonb_build_object('ac_power_w', $2::float8), updated_at = now() "
            "WHERE device_id = $1",
            dev,
            w,
        )
        for org in ("b", "a"):  # also a notification wrongly tagged with org A: the hub re-reads scoped by org
            await conn.execute("SELECT pg_notify('live', $1)", json.dumps({"org": org, "devices": [dev]}))
    finally:
        await conn.close()


def test_live_stream_isolated(db_url: str) -> None:
    w = asyncio.run(seed(db_url))
    app = create_app(Settings(database_url=db_url, jwt_secret=SECRET))
    with TestClient(app) as tc:
        assert tc.post("/auth/login", json={"email": "admin@a.io", "password": PW}).status_code == 200
        with tc.websocket_connect("/ws") as ws:
            ws.send_json({"subscribe": [w.a_site, w.b_site]})
            snap = ws.receive_json()
            assert snap["sites"] == [w.a_site] and str(w.b_dev) not in snap["devices"]
            assert MARK not in json.dumps(snap).lower()
            time.sleep(0.3)
            asyncio.run(_b_power(db_url, w.b_dev, 9999.0))  # B's change must not reach A
            time.sleep(0.5)
            ws.send_json({"subscribe": "x"})  # a marker message: the next frame must be its error, not a delta
            assert ws.receive_json()["type"] == "error"

        # suspended org: the access token alone no longer opens the stream
        async def suspend() -> None:
            eng = make_engine(db_url)
            async with session_factory(eng)() as s, s.begin():
                await set_active(s, "a", False)
            await eng.dispose()

        asyncio.run(suspend())
        try:
            with tc.websocket_connect("/ws") as ws:
                ws.receive_json()
            raise AssertionError("expected close")
        except Exception as e:  # WebSocketDisconnect
            assert getattr(e, "code", None) == 4401
