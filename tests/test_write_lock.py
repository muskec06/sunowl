"""Write lock (ek/02, D-090): a locked gateway never sees a Modbus write; commands and the scheduler refuse it."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.collector.worker import GatewayWorker, WritesLocked
from sunowl.control.commands import CommandRequest, CommandType, Target
from sunowl.control.executor import DeviceRef, ExecConfig, Executor
from sunowl.control.service import PermissionDenied, create_command
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Fleet, Gateway, Site
from sunowl.curtail.scheduler import Scheduler
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, CommandRow, CurtailRuleRow, DeviceRow, GatewayRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import load_profiles

PW = "correct-horse-1"
T = datetime(2026, 6, 22, 9, 5, tzinfo=UTC)  # Monday 12:05 Istanbul


def locked_fleet(sites: int = 2, inverters: int = 3) -> Fleet:
    """GES01 stays writable (simulator), every other site is write-locked like a fresh real site."""
    f = sim_fleet(sites, inverters)
    out = [f.sites[0]]
    for s in f.sites[1:]:
        gws = tuple(g.model_copy(update={"writes": None}) for g in s.gateways)
        out.append(Site.model_validate({**s.model_dump(), "writes": False, "gateways": [g.model_dump() for g in gws]}))
    return f.model_copy(update={"sites": tuple(out)})


def test_inheritance_and_safe_default() -> None:
    real = Site(code="R", name="r", installed_kw=1, gateways=(Gateway(code="R-GW1", host="10.0.0.1"),))
    assert real.writes is False and real.gateways[0].writes is False  # nothing written until enabled
    mixed = Site(
        code="M",
        name="m",
        installed_kw=1,
        writes=True,
        gateways=(Gateway(code="M-GW1", host="h"), Gateway(code="M-GW2", host="h", writes=False)),
    )
    assert [g.writes for g in mixed.gateways] == [True, False]  # gateway overrides the site
    assert all(g.writes for s in sim_fleet(2, 1).sites for g in s.gateways)


class CountingTransport:
    def __init__(self) -> None:
        self.reads = 0
        self.writes: list[tuple[int, int, list[int]]] = []

    @property
    def connected(self) -> bool:
        return True

    async def connect(self) -> bool:
        return True

    def close(self) -> None:
        pass

    async def read(self, slave: int, fc: int, address: int, count: int) -> list[int]:
        self.reads += 1
        return [0] * count

    async def write(self, slave: int, address: int, values: list[int], fc: int = 6) -> None:
        self.writes.append((slave, address, values))


async def test_driver_refuses_before_the_line() -> None:
    t = CountingTransport()
    gw = locked_fleet().sites[1].gateways[0]
    w = GatewayWorker(gw, transport_factory=lambda _: t)
    w.start()
    try:
        assert await w.read(11, 3, 0, 1) == [0]  # reading still works
        with pytest.raises(WritesLocked, match="yazma kilitli"):
            await w.write(11, 1000, [1])
        with pytest.raises(WritesLocked):
            await w.write(0, 1000, [1])  # broadcast too
        profiles = load_profiles()
        ex = Executor({gw.code: w}, profiles, ExecConfig(retries=2, settle_s=0))
        devs = [DeviceRef(i + 1, gw.code, d.slave_id, d.profile, 27600) for i, d in enumerate(gw.devices)]
        res = await ex.execute(CommandType.SET_POWER, {"pct": 30}, "dynamic", devs)
        assert all(not r.ok and r.error == f"{gw.code}: yazma kilitli" and r.attempts == 1 for r in res.values())
        assert t.writes == []  # not a single register write left the process
    finally:
        await w.stop()


@pytest.fixture
async def sf(db_url: str) -> AsyncIterator[Any]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    f = session_factory(eng)
    async with f() as s, s.begin():
        await sync_fleet(s, locked_fleet())
        await s.execute(update(SiteRow).values(auto_curtail=True))
        await add_user(s, email="op@demo.io", password=PW, org_id="demo", role="operator")
    yield f
    await eng.dispose()


async def _ids(sf: Any, site: str) -> tuple[int, list[int]]:
    async with sf() as s:
        site_id = await s.scalar(select(SiteRow.id).where(SiteRow.code == site))
        ids = await s.scalars(
            select(DeviceRow.id)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .where(GatewayRow.site_id == site_id)
        )
        assert site_id is not None
        return site_id, list(ids)


async def test_commands_refused_and_sync_audited(sf: Any) -> None:
    ges01, ok_ids = await _ids(sf, "GES01")
    ges02, locked_ids = await _ids(sf, "GES02")
    for target in (Target(site_id=ges02), Target(devices=(locked_ids[0],)), Target(devices=(ok_ids[0], locked_ids[0]))):
        for kind, pct in ((CommandType.SET_POWER, 30.0), (CommandType.RESET_POWER, None)):
            async with sf() as s, s.begin():
                with pytest.raises(PermissionDenied, match="GES02-GW1"):
                    await create_command(
                        s,
                        org_id="demo",
                        actor="a",
                        role="admin",
                        req=CommandRequest(cmd_type=kind, target=target, pct=pct),
                    )
    async with sf() as s, s.begin():
        await create_command(
            s,
            org_id="demo",
            actor="a",
            role="admin",
            req=CommandRequest(cmd_type=CommandType.RESET_POWER, target=Target(site_id=ges01)),
        )
    async with sf() as s, s.begin():  # unlock GES02 in fleet.yaml -> audited
        await sync_fleet(s, sim_fleet(2, 3), actor="cli")
    async with sf() as s:
        row = await s.scalar(select(AuditRow).where(AuditRow.action == "gateway.writes"))
        assert row is not None and row.target == "GES02-GW1" and row.data == {"writes": True} and row.actor == "cli"
        assert await s.scalar(select(GatewayRow.writes).where(GatewayRow.code == "GES02-GW1")) is True


async def test_scheduler_skips_locked_sites(sf: Any) -> None:
    async with sf() as s, s.begin():
        s.add(
            CurtailRuleRow(
                org_id="demo",
                kind="schedule",
                name="noon",
                enabled=True,
                spec={"pct": 40, "start": "11:00", "end": "14:00"},
                updated_at=T,
                updated_by="a",
            )
        )
    r = await Scheduler(locked_fleet(), sf, now=lambda: T).tick()
    assert (r.commands, r.devices_set, r.locked_skipped) == (1, 3, 3)  # GES01 curtailed, GES02 untouched
    async with sf() as s:
        [cmd] = list(await s.scalars(select(CommandRow)))
        _, ok_ids = await _ids(sf, "GES01")
        assert sorted(cmd.target["devices"]) == sorted(ok_ids)


async def test_api_lists_locked_gateways_and_refuses(db_url: str, sf: Any) -> None:
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        await c.post("/auth/login", json={"email": "op@demo.io", "password": PW})
        sites = {x["code"]: x for x in (await c.get("/sites")).json()}
        assert sites["GES01"]["locked_gateways"] == [] and sites["GES02"]["locked_gateways"] == ["GES02-GW1"]
        body = {"cmd_type": "reset_power", "target": {"site_id": sites["GES02"]["id"]}}
        r = await c.post("/commands", json=body)
        assert r.status_code == 403 and "yazma kilitli" in r.json()["error"]["message"]
