"""Scheduler: plan -> commands, lease extension, manual limits win, auto switch, lease lapse; rules API."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.control.commands import CommandRequest, CommandType, Status, Target
from sunowl.control.executor import DeviceResult
from sunowl.control.keepalive import KeepAlive, record
from sunowl.control.service import create_command
from sunowl.core.fleet import sim_fleet
from sunowl.curtail.scheduler import ACTOR, Scheduler
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, CommandRow, CurtailmentRow, CurtailRuleRow, DeviceRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.prices.provider import HourPrice
from sunowl.prices.store import upsert_prices

T = datetime(2026, 6, 22, 9, 5, tzinfo=UTC)  # Monday 12:05 Istanbul
FLEET = sim_fleet(2, 3)
PW = "correct-horse-1"


@pytest.fixture
async def sf(db_url: str) -> AsyncIterator[Any]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    f = session_factory(eng)
    async with f() as s, s.begin():
        await sync_fleet(s, FLEET)
        await s.execute(update(SiteRow).where(SiteRow.code == "GES01").values(auto_curtail=True))
    yield f
    await eng.dispose()


async def _rule(sf: Any, kind: str, name: str, spec: dict[str, Any], enabled: bool = True) -> None:
    async with sf() as s, s.begin():
        s.add(
            CurtailRuleRow(
                org_id="demo", kind=kind, name=name, enabled=enabled, spec=spec, updated_at=T, updated_by="a"
            )
        )


async def _finish_all(sf: Any, t: datetime) -> None:
    """Pretend the collector executed every open scheduler command successfully."""
    async with sf() as s, s.begin():
        for cmd in await s.scalars(select(CommandRow).where(CommandRow.status == Status.APPROVED.value)):
            ids = cmd.target["devices"]
            await record(s, cmd, {i: DeviceResult(ok=True) for i in ids}, t)
            cmd.status = Status.VERIFIED.value


async def _cmds(sf: Any) -> list[tuple[str, list[int], Any]]:
    async with sf() as s:
        rows = await s.scalars(select(CommandRow).order_by(CommandRow.id))
        return [(c.cmd_type, c.target["devices"], (c.params or {}).get("pct")) for c in rows]


async def test_plan_to_commands_lease_and_reset(sf: Any) -> None:
    await _rule(sf, "schedule", "noon", {"pct": 40, "start": "11:00", "end": "14:00"})
    clock = [T]
    sch = Scheduler(FLEET, sf, lease_s=300, now=lambda: clock[0])
    r = await sch.tick()
    assert (r.commands, r.devices_set) == (1, 3)  # GES01 only (auto on), one command for its 3 inverters
    [(kind, ids, pct)] = await _cmds(sf)
    assert kind == "set_power" and pct == 40 and len(ids) == 3
    async with sf() as s:
        cmd = await s.scalar(select(CommandRow))
        assert cmd is not None and cmd.requested_by == ACTOR and cmd.status == "approved" and cmd.mode == "dynamic"
        assert cmd.params["until"] == (T + timedelta(seconds=300)).isoformat()
    assert (await sch.tick()).commands == 0  # in flight: no duplicate
    await _finish_all(sf, T)
    clock[0] = T + timedelta(minutes=2)
    r = await sch.tick()
    assert (r.commands, r.extended) == (0, 3)
    async with sf() as s:
        untils = set(await s.scalars(select(CurtailmentRow.until)))
        assert untils == {clock[0] + timedelta(seconds=300)}
    clock[0] = datetime(2026, 6, 22, 11, 0, tzinfo=UTC)  # 14:00 local: window over
    r = await sch.tick()
    assert (r.commands, r.devices_reset) == (1, 3)
    assert (await _cmds(sf))[-1][0] == "reset_power"


async def test_price_rule_manual_wins_and_auto_off(sf: Any) -> None:
    hour = T.replace(minute=0)
    async with sf() as s, s.begin():
        prices = [HourPrice(hour - timedelta(hours=i), -5.0) for i in range(3)]
        await upsert_prices(s, "demo", prices, "sim", T)
        dev = await s.scalar(select(DeviceRow.id).where(DeviceRow.name == "GES01-INV11"))
        assert dev is not None
        manual = await create_command(
            s,
            org_id="demo",
            actor="op@demo.io",
            role="operator",
            req=CommandRequest(cmd_type=CommandType.SET_POWER, target=Target(devices=(dev,)), pct=70),
            now=T,
        )
        await record(s, manual, {dev: DeviceResult(ok=True)}, T)
        manual.status = Status.VERIFIED.value
    await _rule(sf, "price", "neg", {"tiers": [{"max_price": 0, "pct": 0}]})
    await _rule(sf, "schedule", "broken", {"pct": 500})  # invalid: skipped, not fatal
    sch = Scheduler(FLEET, sf, now=lambda: T)
    r = await sch.tick()
    assert (r.devices_set, r.manual_skipped) == (2, 1)  # INV11 keeps the person's 70 %
    assert (await _cmds(sf))[-1][2] == 0
    await _finish_all(sf, T)
    async with sf() as s, s.begin():
        await s.execute(update(SiteRow).where(SiteRow.code == "GES01").values(auto_curtail=False))
    r = await sch.tick()
    assert r.devices_reset == 2  # only the scheduler's own limits are released
    async with sf() as s:
        assert await s.scalar(select(CurtailmentRow.pct).where(CurtailmentRow.device_id == dev)) == 70


async def test_lease_lapses_in_keepalive(sf: Any) -> None:
    await _rule(sf, "schedule", "all", {"pct": 30})
    await Scheduler(FLEET, sf, lease_s=300, now=lambda: T).tick()
    await _finish_all(sf, T)
    ka: Any = SimpleNamespace(org_id="demo")
    async with sf() as s, s.begin():
        assert await KeepAlive._lapse(ka, s, T + timedelta(seconds=299)) == 0
        assert await KeepAlive._lapse(ka, s, T + timedelta(seconds=300)) == 3
    async with sf() as s:
        assert list(await s.scalars(select(CurtailmentRow))) == []
        acts = list(await s.scalars(select(AuditRow.action).where(AuditRow.action == "keepalive.lapsed")))
        assert len(acts) == 3


async def test_rules_api(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, FLEET)
        await add_user(s, email="a@demo.io", password=PW, org_id="demo")
        await add_user(s, email="o@demo.io", password=PW, org_id="demo", role="operator")
        site = await s.scalar(select(SiteRow.id).where(SiteRow.code == "GES01"))
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c: dict[str, httpx.AsyncClient] = {}
        for k, email in (("admin", "a@demo.io"), ("op", "o@demo.io")):
            c[k] = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
            assert (await c[k].post("/auth/login", json={"email": email, "password": PW})).status_code == 200
        try:
            body = {"kind": "price", "name": "neg", "spec": {"tiers": [{"max_price": 0, "pct": 0}], "hysteresis": 20}}
            assert (await c["op"].post("/curtail/rules", json=body)).status_code == 403
            bad = {**body, "spec": {"tiers": []}}
            assert (await c["admin"].post("/curtail/rules", json=bad)).status_code == 422
            r = await c["admin"].post("/curtail/rules", json=body)
            assert r.status_code == 201
            rid = r.json()["id"]
            upd = {**body, "enabled": False}
            assert (await c["admin"].put(f"/curtail/rules/{rid}", json=upd)).json()["enabled"] is False
            assert [x["name"] for x in (await c["op"].get("/curtail/rules")).json()] == ["neg"]
            assert (await c["op"].put(f"/sites/{site}/auto-curtail", json={"enabled": True})).status_code == 403
            r = await c["admin"].put(f"/sites/{site}/auto-curtail", json={"enabled": True})
            assert r.json() == {"site_id": site, "auto_curtail": True}
            assert (await c["admin"].delete(f"/curtail/rules/{rid}")).status_code == 204
            assert (await c["op"].get("/curtail/rules")).json() == []
        finally:
            for x in c.values():
                await x.aclose()
    eng = make_engine(db_url)
    async with session_factory(eng)() as s:
        acts = list(await s.scalars(select(AuditRow.action).where(AuditRow.action.like("curtail.%"))))
        assert acts == ["curtail.rule_created", "curtail.rule_updated", "curtail.rule_deleted"]
        assert await s.scalar(select(AuditRow.action).where(AuditRow.action == "site.auto_curtail"))
    await eng.dispose()


async def test_plan_preview_api(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    day0 = datetime(2026, 6, 21, 21, 0, tzinfo=UTC)  # 22.06 00:00 Istanbul
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, FLEET)
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        await upsert_prices(
            s,
            "demo",
            [HourPrice(day0 + timedelta(hours=h), -1.0 if h in (12, 13) else 900.0) for h in range(24)],
            "sim",
            T,
        )
        s.add(CurtailRuleRow(org_id="demo", kind="price", name="neg", enabled=True,
                             spec={"tiers": [{"max_price": 0, "pct": 0}]}, updated_at=T, updated_by="a"))  # fmt: skip
        s.add(CurtailRuleRow(org_id="demo", kind="schedule", name="ges2", enabled=True,
                             spec={"pct": 50, "sites": ["GES02"], "start": "10:00", "end": "11:00"}, updated_at=T,
                             updated_by="a"))  # fmt: skip
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        assert (await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})).status_code == 200
        r = (await c.get("/curtail/plan", params={"start": "2026-06-22T00:00:00+03:00", "hours": 24})).json()
        await c.aclose()
    assert len(r["prices"]) == 24 and r["invalid_rules"] == []
    s1, s2 = r["sites"]
    assert s1["code"] == "GES01" and s1["auto_curtail"] is False and s1["devices"] == 3
    assert [(b["start"][11:16], b["end"][11:16], b["min_pct"], b["devices"]) for b in s1["bands"]] == [
        ("09:00", "11:00", 0.0, 3)  # 12:00-14:00 local
    ]
    assert [(b["start"][11:16], b["min_pct"], b["rules"]) for b in s2["bands"]] == [
        ("07:00", 50.0, ["ges2"]),
        ("09:00", 0.0, ["neg ≤0"]),
    ]
