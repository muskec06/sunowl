"""Reactive power / cos phi commands (ek/04b1, D-095): typed steps, executor read-back, simulator physics."""

import asyncio
import math
from collections.abc import AsyncIterator
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.control.commands import CommandRequest, CommandType, Status, Target
from sunowl.control.executor import plan_for
from sunowl.control.service import create_command
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.codec import decode_step, encode_step
from sunowl.drivers.profile import Group, WordOrder
from tests.test_executor import GW, PROFILES, Rig, _rig

ABB = PROFILES["abb_trio_gt05"]


def test_typed_steps_round_trip() -> None:
    assert encode_step(-20, "i16", WordOrder.CDAB) == [0xFFEC]
    assert decode_step([0xFFEC], "i16", WordOrder.CDAB) == -20
    regs = encode_step(-0.95, "f32", WordOrder.CDAB)
    assert len(regs) == 2 and decode_step(regs, "f32", WordOrder.CDAB) == pytest.approx(-0.95, abs=1e-6)
    assert decode_step(regs, "f32", WordOrder.ABCD) != pytest.approx(-0.95)  # word order matters
    with pytest.raises(ValueError):
        encode_step(-1, "u16", WordOrder.ABCD)


def test_request_validation_and_plans() -> None:
    t = Target(site_id=1)
    assert CommandRequest(cmd_type=CommandType.SET_REACTIVE, target=t, q_pct=-20).params() == {"q_pct": -20}
    assert CommandRequest(cmd_type=CommandType.SET_POWER_FACTOR, target=t, pf=0.95).params() == {"pf": 0.95}
    for bad in (
        {"cmd_type": "set_reactive"},
        {"cmd_type": "set_reactive", "q_pct": 90},
        {"cmd_type": "set_power_factor", "pf": 0.5},
        {"cmd_type": "set_power", "pct": 50, "q_pct": 10},
        {"cmd_type": "reset_reactive", "pf": 1},
    ):
        with pytest.raises(ValidationError):
            CommandRequest.model_validate({**bad, "target": {"site_id": 1}})
    p = plan_for(ABB, CommandType.SET_REACTIVE, {"q_pct": -20}, None)
    assert [(s.address, s.type) for s in p.variant.steps][-1] == (511, "i16") and p.ceiling_pct is None
    assert plan_for(ABB, CommandType.SET_POWER_FACTOR, {"pf": -0.95}, None).variant.steps[-1].type == "f32"
    assert plan_for(ABB, CommandType.RESET_REACTIVE, {}, None).variant.readback[-1].address == 513


@pytest.fixture
async def rig() -> AsyncIterator[Rig]:
    async for r in _rig():
        yield r


async def _q(rig: Rig, slave: int) -> dict[str, Any]:
    """Poll the slow group (grid_q) and static group (reactive settings) like the collector does."""
    gw = rig.sf.fleet.sites[0].gateways[0]
    gw = gw.model_copy(update={"devices": tuple(d for d in gw.devices if d.slave_id == slave)})
    out: asyncio.Queue[Reading] = asyncio.Queue()
    p = GatewayPoller(gw, rig.workers[GW], PROFILES, out, rig.sf.fleet.polling)
    await p.run_round(Group.STATIC)
    await p.run_round(Group.SLOW)
    vals: dict[str, Any] = {}
    while not out.empty():
        vals.update(out.get_nowait().values)
    return vals


async def test_sim_q_fixed_pf_fixed_and_reset(rig: Rig) -> None:
    [ref] = rig.refs([11])
    dev = rig.dev(11)
    res = await rig.ex.execute(CommandType.SET_REACTIVE, {"q_pct": -20}, "permanent", [ref])
    assert res[ref.device_id].ok, res
    assert res[ref.device_id].readback == {"506": 1, "511": -20}
    v = await _q(rig, 11)
    assert v["x_reactive_mode"] == 1 and v["x_permanent_q_pct"] == -20
    assert v["ac_reactive_power_var"] == pytest.approx(0.2 * dev.nominal_w, rel=1e-4)  # capacitive -> Q > 0

    res = await rig.ex.execute(CommandType.SET_POWER_FACTOR, {"pf": 0.95}, "permanent", [ref])  # inductive
    assert res[ref.device_id].ok and res[ref.device_id].readback == {"506": 0, "513": 0.95}
    ac = dev.ac_power_w(rig.sf.clock.now())
    q = dev.reactive_var(ac)
    assert q == pytest.approx(-ac * math.tan(math.acos(0.95)), rel=1e-4) and dev.cos_phi(ac) == pytest.approx(0.95)
    meter_like = await _q(rig, 11)
    assert meter_like["ac_reactive_power_var"] < 0 and meter_like["x_permanent_pf"] == pytest.approx(0.95, abs=1e-6)

    res = await rig.ex.execute(CommandType.RESET_REACTIVE, {}, "permanent", [ref])
    assert res[ref.device_id].ok and res[ref.device_id].readback == {"506": 0, "513": 1.0}
    v = await _q(rig, 11)
    assert v["ac_reactive_power_var"] == 0 and v["x_permanent_q_pct"] == 0 and dev.cos_phi(ac) == 1.0


def test_meter_sums_inverter_q() -> None:
    from datetime import UTC, datetime

    from sunowl.sim.clock import ManualClock
    from sunowl.sim.device import TRAFO_Q
    from sunowl.sim.fleet import SimFleet

    sf = SimFleet(sim_fleet(1, 2, meter="janitza_umg"), ManualClock(datetime(2026, 6, 21, 9, 50, tzinfo=UTC)), seed=1)
    devs = {d.name: d for g in sf.gateways.values() for d in g.devices.values()}
    inv, meter = devs["GES01-INV11"], devs["GES01-METER"]
    t = datetime(2026, 6, 21, 9, 51, tzinfo=UTC)
    meter.update(t)
    base = float(meter.truth["ac_reactive_power_var"])  # type: ignore[arg-type]
    inv.write(ABB.protocol_address(506), [1], t)
    inv.write(ABB.protocol_address(511), [encode_step(-10, "i16", WordOrder.CDAB)[0]], t)
    meter.update(t)
    after = float(meter.truth["ac_reactive_power_var"])  # type: ignore[arg-type]
    assert after - base == pytest.approx(0.1 * inv.nominal_w, rel=1e-6)  # inverter compensates the transformer
    assert base < 0 and TRAFO_Q > 0


async def test_reactive_commands_need_approval_and_are_permanent(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    f = session_factory(eng)
    try:
        async with f() as s, s.begin():
            await sync_fleet(s, sim_fleet(1, 2))
            site_id = await s.scalar(select(SiteRow.id))
            assert site_id is not None
        async with f() as s, s.begin():
            req = CommandRequest(cmd_type=CommandType.SET_POWER_FACTOR, target=Target(site_id=site_id), pf=-0.98)
            cmd = await create_command(s, org_id="demo", actor="op", role="operator", req=req)
            assert cmd.mode == "permanent" and cmd.approval_required and cmd.status == Status.REQUESTED.value
            assert cmd.params == {"pf": -0.98}
            req = CommandRequest(cmd_type=CommandType.RESET_REACTIVE, target=Target(site_id=site_id))
            cmd = await create_command(s, org_id="demo", actor="op", role="operator", req=req)
            assert cmd.mode == "permanent"
    finally:
        await eng.dispose()
