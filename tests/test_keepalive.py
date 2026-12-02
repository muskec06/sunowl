"""Dynamic keepalive and forgotten permanent limits, against the simulator (accelerated clock)."""

import asyncio
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.collector.worker import GatewayWorker
from sunowl.control.commands import CommandRequest
from sunowl.control.executor import ExecConfig, Executor
from sunowl.control.keepalive import ControlGate, KeepAlive
from sunowl.control.runner import CommandRunner
from sunowl.control.service import create_command
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, CommandRow, CurtailmentRow, DeviceRow, EventRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"
SPEED = 120.0  # 1 real second = 2 sim minutes = the ABB dynamic timeout (reg 504 = 2)


@dataclass
class Env:
    sf: SimFleet
    clock: SimClock
    runner: CommandRunner
    devs: list[int]  # device ids, slave 11, 12, 13
    site_id: int

    def target(self, slave: int) -> float:
        return float(self.sf.gateways[GW].devices[slave].target_pct(self.clock.now()))


@pytest.fixture
async def env(db_url: str) -> AsyncIterator[Env]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 3))
        devs = list(await s.scalars(select(DeviceRow.id).order_by(DeviceRow.id)))
        site_id = await s.scalar(select(SiteRow.id))
        assert site_id is not None
    await eng.dispose()
    fleet = sim_fleet(1, 3)
    clock = SimClock(NOON, speed=SPEED)
    sf = SimFleet(fleet, clock, seed=1, delay_ms=1)
    ports = await sf.start(port_override=0)
    sf.gateways[GW].absent_timeout_s = 0.02
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.2, "inter_request_delay_ms": 0})
    )
    w = GatewayWorker(gw, offline_after=100)
    w.start()
    ex = Executor({GW: w}, PROFILES, ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.05, retries=1))
    runner = CommandRunner(db_url, "demo", ex, now=clock.now)
    try:
        yield Env(sf, clock, runner, devs, site_id)
    finally:
        await runner.close()
        await w.stop()
        await sf.stop()


async def _command(env: Env, body: dict[str, object]) -> int:
    async with env.runner.sessions() as s, s.begin():
        cmd = await create_command(
            s, org_id="demo", actor="op@demo.io", role="operator", req=CommandRequest.model_validate(body)
        )
        return cmd.id


async def _rows(s: AsyncSession) -> dict[int, CurtailmentRow]:
    return {c.device_id: c for c in await s.scalars(select(CurtailmentRow))}


async def test_keepalive_holds_limit_and_inverter_falls_back_when_stopped(env: Env) -> None:
    dev = env.devs[0]
    cid = await _command(env, {"cmd_type": "set_power", "target": {"devices": [dev]}, "pct": 40, "mode": "dynamic"})
    assert await env.runner.run_pending() == 1
    async with env.runner.sessions() as s:
        assert (await s.get(CommandRow, cid)).status == "verified"  # type: ignore[union-attr]
        rows = await _rows(s)
        assert set(rows) == {dev} and rows[dev].pct == 40 and rows[dev].mode == "dynamic"
        assert rows[dev].command_id == cid

    ka = KeepAlive(
        env.runner.sessions, "demo", env.runner.executor, gate=env.runner.gate, tick_s=0.05, now=env.clock.now
    )
    task = asyncio.create_task(ka.run())
    try:
        await asyncio.sleep(3.0)  # 6 sim minutes = 3 inverter timeouts
        assert env.target(11) == 40 and env.target(12) == 100
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    async with env.runner.sessions() as s:
        row = (await _rows(s))[dev]
        assert row.failures == 0 and env.clock.now() - row.refreshed_at < timedelta(seconds=90)

    # collector/scheduler gone: the inverter returns to 100% on its own after the timeout
    await asyncio.sleep(1.6)
    assert env.target(11) == 100

    await _command(env, {"cmd_type": "reset_power", "target": {"devices": [dev]}})
    assert await env.runner.run_pending() == 1
    async with env.runner.sessions() as s:
        assert await _rows(s) == {}


async def test_keepalive_failure_event_and_busy_skip(env: Env) -> None:
    dev = env.devs[1]  # slave 12
    t_old = env.clock.now() - timedelta(minutes=5)
    async with env.runner.sessions() as s, s.begin():
        s.add(
            CurtailmentRow(
                device_id=dev,
                org_id="demo",
                site_id=env.site_id,
                mode="dynamic",
                pct=50,
                set_at=t_old,
                refreshed_at=t_old,
            )
        )
    ka = KeepAlive(
        env.runner.sessions, "demo", env.runner.executor, gate=ControlGate(busy=Counter({dev: 1})), now=env.clock.now
    )
    assert (await ka.tick()).refreshed == 0  # a running command owns the device

    ka.gate = env.runner.gate
    await FaultController(env.sf).inject("unresponsive", GW, 12)
    for _ in range(2):
        r = await ka.tick()
        assert r.failed == 1 and r.refreshed == 0
    async with env.runner.sessions() as s:
        row = (await _rows(s))[dev]
        assert row.failures == 2 and row.last_error
        events = list(await s.scalars(select(EventRow).where(EventRow.code == "keepalive_failed")))
        assert len(events) == 1 and events[0].device_id == dev and events[0].severity == "warning"
        n = await s.scalar(select(func.count()).select_from(AuditRow).where(AuditRow.action == "keepalive.failed"))
        assert n == 2

    await FaultController(env.sf).clear(GW, 12)
    assert (await ka.tick()).refreshed == 1
    assert env.target(12) == 50


async def test_forgotten_permanent_limit_warns_once(env: Env) -> None:
    t = env.clock.now()
    a, b, c = env.devs
    async with env.runner.sessions() as s, s.begin():
        for dev, set_at, until in (
            (a, t - timedelta(hours=2), t - timedelta(minutes=1)),  # planned end passed
            (b, t - timedelta(hours=25), None),  # no end, older than 24 h
            (c, t - timedelta(hours=1), None),  # fresh
        ):
            s.add(
                CurtailmentRow(
                    device_id=dev,
                    org_id="demo",
                    site_id=env.site_id,
                    mode="permanent",
                    pct=30,
                    set_at=set_at,
                    refreshed_at=set_at,
                    until=until,
                )
            )
    ka = KeepAlive(env.runner.sessions, "demo", env.runner.executor, now=env.clock.now)
    assert (await ka.tick()).warned == 2
    assert (await ka.tick()).warned == 0
    async with env.runner.sessions() as s:
        ev = list(
            await s.scalars(select(EventRow).where(EventRow.code == "forgotten_curtailment").order_by(EventRow.id))
        )
        assert [e.device_id for e in ev] == [a, b] and "planlanan bitiş" in ev[0].message


async def test_set_power_until_and_permanent_recorded(env: Env) -> None:
    until = env.clock.now() + timedelta(hours=3)
    body: dict[str, object] = {
        "cmd_type": "set_power",
        "target": {"devices": [env.devs[2]]},
        "pct": 70,
        "mode": "permanent",
    }
    await _command(env, body | {"until": until.isoformat()})
    assert await env.runner.run_pending() == 1
    async with env.runner.sessions() as s:
        row = (await _rows(s))[env.devs[2]]
        assert row.mode == "permanent" and row.until == until
    await _command(env, body | {"pct": 100})
    assert await env.runner.run_pending() == 1
    async with env.runner.sessions() as s:
        assert await _rows(s) == {}
