"""Command executor end-to-end against the simulator (network Modbus), plus the DB runner."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import pytest
from sqlalchemy import select

from sunowl.collector.worker import GatewayWorker
from sunowl.control.commands import CommandRequest, CommandType, Status
from sunowl.control.executor import DeviceRef, ExecConfig, Executor, PlanError, plan_for
from sunowl.control.runner import CommandRunner
from sunowl.control.service import approve, create_command
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, CommandRow, DeviceRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

PROFILES = load_profiles()
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"
FAST = ExecConfig(settle_s=0.01, verify_timeout_s=8, poll_s=0.1)


class Rig:
    def __init__(self, sf: SimFleet, ex: Executor, workers: dict[str, GatewayWorker]) -> None:
        self.sf, self.ex, self.workers = sf, ex, workers

    def refs(self, slaves: list[int] | None = None) -> list[DeviceRef]:
        gw = self.sf.fleet.sites[0].gateways[0]
        return [
            DeviceRef(100 + d.slave_id, GW, d.slave_id, d.profile, d.nominal_kw * 1000)
            for d in gw.devices
            if slaves is None or d.slave_id in slaves
        ]

    def all_slaves(self) -> dict[str, set[int]]:
        return {GW: set(self.sf.gateways[GW].devices)}

    def dev(self, slave: int) -> Any:
        return self.sf.gateways[GW].devices[slave]


async def _rig(speed: float = 120.0, cfg: ExecConfig = FAST) -> AsyncIterator[Rig]:
    fleet = sim_fleet(1, 3)
    sf = SimFleet(fleet, SimClock(NOON, speed=speed), seed=1, delay_ms=1)
    ports = await sf.start(port_override=0)
    sf.gateways[GW].absent_timeout_s = 0.02
    gw = (
        fleet.sites[0].gateways[0].model_copy(update={"port": ports[GW], "timeout_s": 0.3, "inter_request_delay_ms": 0})
    )
    w = GatewayWorker(gw, offline_after=100)
    w.start()
    try:
        yield Rig(sf, Executor({GW: w}, PROFILES, cfg), {GW: w})
    finally:
        await w.stop()
        await sf.stop()


@pytest.fixture
async def rig() -> AsyncIterator[Rig]:
    async for r in _rig():
        yield r


def test_plan_for() -> None:
    p = PROFILES["abb_trio_gt05"]
    plan = plan_for(p, CommandType.SET_POWER, {"pct": 40}, "permanent")
    assert [s.address for s in plan.variant.steps] == [501, 502, 512] and plan.ceiling_pct == 40
    assert plan_for(p, CommandType.REMOTE_OFF, {}, None).params == {"state": 1}
    assert plan_for(p, CommandType.REMOTE_ON, {}, None).ceiling_pct is None
    bare = p.model_copy(update={"capabilities": {}})
    with pytest.raises(PlanError):
        plan_for(bare, CommandType.RESET_ALARMS, {}, None)


async def test_set_power_dynamic_unicast(rig: Rig) -> None:
    res = await rig.ex.execute(
        CommandType.SET_POWER, {"pct": 40}, "dynamic", rig.refs([11, 12]), gateway_slaves=rig.all_slaves()
    )
    assert set(res) == {111, 112}
    for r in res.values():
        assert r.ok and not r.broadcast and r.readback == {"502": 0, "508": 40}
        assert r.power_w is not None and r.ceiling_w is not None and r.power_w <= r.ceiling_w
    assert rig.dev(11).target_pct(rig.sf.clock.now()) == 40 and rig.dev(13).target_pct(rig.sf.clock.now()) == 100


async def test_site_wide_broadcast_then_reset(rig: Rig) -> None:
    res = await rig.ex.execute(
        CommandType.SET_POWER, {"pct": 30}, "permanent", rig.refs(), gateway_slaves=rig.all_slaves()
    )
    assert all(r.ok and r.broadcast and r.attempts == 1 for r in res.values())
    assert all(rig.dev(s).target_pct(rig.sf.clock.now()) == 30 for s in (11, 12, 13))
    res = await rig.ex.execute(CommandType.RESET_POWER, {}, None, rig.refs(), gateway_slaves=rig.all_slaves())
    assert all(r.ok and r.readback == {"512": 100} for r in res.values())


async def test_broadcast_partial_with_unresponsive_device(rig: Rig) -> None:
    await FaultController(rig.sf).inject("unresponsive", GW, 12)
    res = await rig.ex.execute(
        CommandType.SET_POWER, {"pct": 50}, "dynamic", rig.refs(), gateway_slaves=rig.all_slaves()
    )
    assert res[111].ok and res[113].ok
    bad = res[112]
    assert not bad.ok and bad.attempts == 3 and bad.error and "Modbus" in bad.error


async def test_remote_off_on_and_alarm_reset(rig: Rig) -> None:
    res = await rig.ex.execute(CommandType.REMOTE_OFF, {}, None, rig.refs([13]))
    assert res[113].ok and res[113].power_w == 0 and rig.dev(13).truth["state"] == 25
    res = await rig.ex.execute(CommandType.REMOTE_ON, {}, None, rig.refs([13]))
    assert res[113].ok and rig.dev(13).truth["state"] == 6
    rig.dev(11).set_alarm(38)
    res = await rig.ex.execute(CommandType.RESET_ALARMS, {}, None, rig.refs([11]))
    assert res[111].ok and res[111].readback == {}
    rig.dev(11).update(rig.sf.clock.now())
    assert rig.dev(11).truth["alarm"] == 0


async def test_unknown_gateway_and_profile(rig: Rig) -> None:
    refs = [DeviceRef(1, "NOPE", 1, "abb_trio_gt05", 1.0), DeviceRef(2, GW, 11, "nope", 1.0)]
    res = await rig.ex.execute(CommandType.RESET_POWER, {}, None, refs)
    assert not res[1].ok and "gateway" in (res[1].error or "")
    assert not res[2].ok and "profil" in (res[2].error or "")


async def test_power_ceiling_timeout() -> None:
    # real-time sim: 60 s ramp cannot finish within 0.5 s -> readback ok, ceiling not reached
    async for rig in _rig(speed=1.0, cfg=ExecConfig(settle_s=0.01, verify_timeout_s=0.5, poll_s=0.1)):
        res = await rig.ex.execute(CommandType.SET_POWER, {"pct": 5}, "dynamic", rig.refs([11]))
        r = res[111]
        assert not r.ok and r.readback == {"502": 0, "508": 5} and r.error == "güç tavanın üstünde"
        assert r.power_w is not None and r.ceiling_w is not None and r.power_w > r.ceiling_w


# ---- DB runner ------------------------------------------------------------------------------------


async def test_runner_end_to_end(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 3))
        site_id = await s.scalar(select(SiteRow.id).where(SiteRow.code == "GES01"))
        assert site_id is not None
        dev_ids = list(await s.scalars(select(DeviceRow.id).order_by(DeviceRow.id)))
        site_cmd = await create_command(
            s,
            org_id="demo",
            actor="op@demo.io",
            role="operator",
            req=CommandRequest.model_validate({"cmd_type": "set_power", "target": {"site_id": site_id}, "pct": 60}),
        )
        dev_cmd = await create_command(
            s,
            org_id="demo",
            actor="op@demo.io",
            role="operator",
            req=CommandRequest.model_validate({"cmd_type": "reset_alarms", "target": {"devices": [dev_ids[0]]}}),
        )
        site_cmd_id, dev_cmd_id = site_cmd.id, dev_cmd.id
    assert site_cmd.status == "requested" and dev_cmd.status == "approved"

    async for rig in _rig():
        runner = CommandRunner(db_url, "demo", rig.ex, poll_s=30)
        task = asyncio.create_task(runner.run())
        try:
            # the auto-approved device command runs at start-up
            for _ in range(100):
                if runner.executed >= 1:
                    break
                await asyncio.sleep(0.05)
            assert runner.executed == 1
            async with session_factory(eng)() as s, s.begin():  # approval -> NOTIFY wakes the runner
                await approve(s, site_cmd_id, org_id="demo", actor="admin@demo.io", role="admin")
            for _ in range(200):
                if runner.executed >= 2:
                    break
                await asyncio.sleep(0.05)
            assert runner.executed == 2
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            await runner.close()
        assert all(rig.dev(s).target_pct(rig.sf.clock.now()) == 60 for s in (11, 12, 13))

    async with session_factory(eng)() as s:
        site_cmd = await s.get(CommandRow, site_cmd_id)
        dev_cmd = await s.get(CommandRow, dev_cmd_id)
        assert site_cmd is not None and dev_cmd is not None
        assert site_cmd.status == "verified" and dev_cmd.status == "verified"
        assert site_cmd.result is not None and site_cmd.result["ok"] == 3 and site_cmd.result["failed"] == 0
        assert all(d["broadcast"] for d in site_cmd.result["devices"].values())
        actions = list(
            await s.scalars(
                select(AuditRow.action).where(AuditRow.target == f"command:{site_cmd_id}").order_by(AuditRow.id)
            )
        )
        assert actions == [
            "command.requested",
            "command.approved",
            "command.queued",
            "command.sent",
            "command.verified",
        ]
    await eng.dispose()


async def test_runner_fails_without_workers(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        dev = await s.scalar(select(DeviceRow.id).order_by(DeviceRow.id))
        cmd = await create_command(
            s,
            org_id="demo",
            actor="op@demo.io",
            role="operator",
            req=CommandRequest.model_validate({"cmd_type": "set_power", "target": {"devices": [dev]}, "pct": 50}),
        )
        cmd_id = cmd.id
    runner = CommandRunner(db_url, "demo", Executor({}, PROFILES, FAST))
    assert await runner.run_pending() == 1
    await runner.close()
    async with session_factory(eng)() as s:
        row = await s.get(CommandRow, cmd_id)
        assert row is not None and row.status == Status.FAILED.value
        assert row.result is not None and "gateway" in row.result["devices"][str(dev)]["error"]
    await eng.dispose()


class SlowFake:
    """Executor stand-in: records when each command ran."""

    def __init__(self) -> None:
        self.spans: list[tuple[frozenset[int], float, float]] = []

    async def execute(self, cmd_type: CommandType, params: Any, mode: Any, refs: Any, **_: Any) -> dict[int, Any]:
        from sunowl.control.executor import DeviceResult

        loop = asyncio.get_running_loop()
        t0 = loop.time()
        await asyncio.sleep(0.3)
        self.spans.append((frozenset(r.device_id for r in refs), t0, loop.time()))
        return {r.device_id: DeviceResult(ok=True, attempts=1) for r in refs}


async def test_runner_parallel_on_disjoint_devices_ordered_on_shared(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        d1, d2 = list(await s.scalars(select(DeviceRow.id).order_by(DeviceRow.id)))
        for dev in (d1, d2, d1):
            await create_command(
                s,
                org_id="demo",
                actor="op@demo.io",
                role="operator",
                req=CommandRequest.model_validate({"cmd_type": "reset_power", "target": {"devices": [dev]}}),
            )
    await eng.dispose()
    fake = SlowFake()
    runner = CommandRunner(db_url, "demo", fake)  # type: ignore[arg-type]
    assert await runner.run_pending() == 3
    await runner.close()
    a, b, c = sorted(fake.spans, key=lambda x: x[1])
    assert a[0] != b[0] and b[1] < a[2]  # d1 and d2 overlapped
    late = c if c[0] == frozenset({d1}) and c[1] >= a[2] else None
    assert late is not None  # second d1 command started after the first one finished
