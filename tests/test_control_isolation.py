"""Control faults stay local (D-098): silent site vs keepalive, disabled devices vs broadcast, interrupted commands."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update

from sunowl.collector.worker import GatewayWorker
from sunowl.control.commands import CommandRequest
from sunowl.control.executor import ExecConfig, Executor
from sunowl.control.keepalive import ControlGate, KeepAlive
from sunowl.control.runner import CommandRunner
from sunowl.control.service import create_command
from sunowl.core.fleet import sim_fleet
from sunowl.curtail.scheduler import Scheduler
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import CommandRow, CurtailmentRow, CurtailRuleRow, DeviceRow, EventRow, GatewayRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
SPEED = 120.0  # 1 real second = the inverter's 2 min dynamic timeout


@dataclass
class Rig:
    sf: SimFleet
    clock: SimClock
    runner: CommandRunner
    devs: dict[str, list[int]]  # gateway -> device ids in slave order

    def targets(self, gw: str) -> list[float]:
        now = self.clock.now()
        return [d.target_pct(now) for _, d in sorted(self.sf.gateways[gw].devices.items())]

    async def limit_all(self, pct: float) -> None:
        old = self.clock.now() - timedelta(minutes=5)
        async with self.runner.sessions() as s, s.begin():
            sites = (await s.execute(select(GatewayRow.code, GatewayRow.site_id))).all()
            for code, site in sites:
                for dev in self.devs[code]:
                    s.add(
                        CurtailmentRow(
                            device_id=dev, org_id="demo", site_id=site, mode="dynamic", pct=pct,
                            set_at=old, refreshed_at=old,
                        )
                    )  # fmt: skip

    async def command(self, body: dict[str, Any], actor: str = "op@demo.io") -> int:
        async with self.runner.sessions() as s, s.begin():
            req = CommandRequest.model_validate(body)
            return (await create_command(s, org_id="demo", actor=actor, role="operator", req=req)).id


@asynccontextmanager
async def make_rig(db_url: str, sites: int, inverters: int) -> AsyncIterator[Rig]:
    await asyncio.to_thread(upgrade, db_url)
    fleet = sim_fleet(sites, inverters)
    eng = make_engine(db_url)
    devs: dict[str, list[int]] = {}
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, fleet)
        q = select(GatewayRow.code, DeviceRow.id).join(DeviceRow, DeviceRow.gateway_id == GatewayRow.id)
        for code, dev in (await s.execute(q.order_by(DeviceRow.slave_id))).all():
            devs.setdefault(code, []).append(dev)
    await eng.dispose()
    clock = SimClock(NOON, speed=SPEED)
    sf = SimFleet(fleet, clock, seed=1, delay_ms=1)
    ports = await sf.start(port_override=0)
    workers: dict[str, GatewayWorker] = {}
    for site in fleet.sites:
        gw = site.gateways[0]
        sf.gateways[gw.code].absent_timeout_s = 5  # a silent slave runs into the client timeout
        upd = {"port": ports[gw.code], "timeout_s": 0.2, "inter_request_delay_ms": 0}
        workers[gw.code] = GatewayWorker(gw.model_copy(update=upd))
        workers[gw.code].start()
    ex = Executor(workers, PROFILES, ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.05))
    runner = CommandRunner(db_url, "demo", ex, now=clock.now)
    try:
        yield Rig(sf, clock, runner, devs)
    finally:
        await runner.close(drain_s=1)
        for w in workers.values():
            await w.stop()
        await sf.stop()


async def test_silent_site_does_not_drop_limits_elsewhere(db_url: str) -> None:
    async with make_rig(db_url, 2, 10) as rig:
        await rig.limit_all(40)
        for d in rig.sf.gateways["GES02-GW1"].devices.values():
            d.unresponsive = True  # one pass over this site takes 10 x 3 x 0.2 s = 6 inverter timeouts
        r = rig.runner
        task = asyncio.create_task(
            KeepAlive(r.sessions, "demo", r.executor, gate=r.gate, tick_s=0.05, now=rig.clock.now).run()
        )
        try:
            await asyncio.sleep(0.8)
            for _ in range(40):  # 4 s = 4 inverter timeouts
                assert rig.targets("GES01-GW1") == [40] * 10
                await asyncio.sleep(0.1)
            # a release on the healthy site neither waits for the silent one nor is undone by keepalive
            await rig.command({"cmd_type": "reset_power", "target": {"devices": rig.devs["GES01-GW1"][:1]}})
            await asyncio.wait_for(r.run_pending(), 2)
            await asyncio.sleep(1)
            assert rig.targets("GES01-GW1") == [100] + [40] * 9
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


async def test_gate_skips_limit_read_before_a_command() -> None:
    gate = ControlGate()
    seen = gate.claims()
    async with gate.refresh(1, seen) as ok:
        assert ok
        claim = asyncio.create_task(_hold(gate, 1))
        other = asyncio.create_task(_hold(gate, 2))
        await asyncio.sleep(0.01)
        assert other.done() and not claim.done()  # waits only for its own device
    await claim
    async with gate.refresh(1, seen) as ok:
        assert not ok  # the command may have changed or lifted the limit
    async with gate.refresh(1, gate.claims()) as ok:
        assert ok


async def _hold(gate: ControlGate, dev: int) -> None:
    async with gate.claim([dev]):
        pass


async def test_disabled_device_never_receives_a_broadcast(db_url: str) -> None:
    async with make_rig(db_url, 1, 3) as rig:
        a, b, off = rig.devs["GES01-GW1"]
        async with rig.runner.sessions() as s, s.begin():
            await s.execute(update(DeviceRow).where(DeviceRow.id == off).values(enabled=False))
        cid = await rig.command(
            {"cmd_type": "set_power", "target": {"devices": [a, b]}, "pct": 40, "mode": "permanent"}
        )
        await rig.runner.run_pending()
        assert rig.targets("GES01-GW1") == [40, 40, 100]
        async with rig.runner.sessions() as s:
            cmd = await s.get(CommandRow, cid)
            assert cmd is not None and cmd.status == "verified"


async def test_interrupted_command_is_closed_and_scheduler_continues(db_url: str) -> None:
    async with make_rig(db_url, 1, 2) as rig:
        devs = rig.devs["GES01-GW1"]
        cid = await rig.command(
            {"cmd_type": "set_power", "target": {"devices": devs}, "pct": 50, "mode": "dynamic"}, actor="scheduler"
        )
        execute: Callable[..., Awaitable[Any]] = rig.runner.executor.execute

        async def hang(*a: Any, **k: Any) -> Any:
            await execute(*a, **k)
            await asyncio.sleep(60)

        rig.runner.executor.execute = hang  # type: ignore[method-assign]
        await rig.runner.dispatch_pending()
        await asyncio.sleep(0.5)
        assert await rig.runner.dispatch_pending() == 0
        assert await _status(rig, cid) == "sent"  # still running here: left alone
        await rig.runner.close(drain_s=0.01)  # collector stops after the write, before the result

        after = CommandRunner(rig.runner.url, "demo", rig.runner.executor, now=rig.clock.now)
        assert await after.dispatch_pending() == 0
        assert await _status(rig, cid) == "failed"
        async with after.sessions() as s, s.begin():
            events = list(await s.scalars(select(EventRow.code)))
            assert events == ["command_interrupted"]
            await s.execute(update(SiteRow).values(auto_curtail=True))
            s.add(
                CurtailRuleRow(
                    org_id="demo", name="r", kind="schedule", enabled=True, spec={"pct": 50},
                    updated_at=rig.clock.now(), updated_by="admin",
                )
            )  # fmt: skip
        assert (await Scheduler(sim_fleet(1, 2), after.sessions, now=rig.clock.now).tick()).devices_set == 2
        await after.close()


async def _status(rig: Rig, cid: int) -> str:
    async with rig.runner.sessions() as s:
        cmd = await s.get(CommandRow, cid)
        assert cmd is not None
        return cmd.status
