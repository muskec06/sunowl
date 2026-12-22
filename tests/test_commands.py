import asyncio
import itertools
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.control.commands import (
    FINAL,
    TRANSITIONS,
    CommandRequest,
    PermissionDenied,
    Status,
    Target,
    TransitionError,
    check_approver,
    check_transition,
    needs_approval,
)
from sunowl.control.service import NotFound, advance, approve, cancel, create_command, expire_due, load_policy, reject
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import ControlPolicy, Org
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, DeviceRow, SiteRow
from sunowl.db.sync import sync_fleet

T0 = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)
POLICY = ControlPolicy()


def req(**kw: Any) -> CommandRequest:
    return CommandRequest.model_validate(kw)


# ---- pure state machine ---------------------------------------------------------------------------


def test_transition_table() -> None:
    happy = [Status.REQUESTED, Status.APPROVED, Status.QUEUED, Status.SENT, Status.VERIFIED]
    for a, b in itertools.pairwise(happy):
        check_transition(a, b)
    for final in FINAL:
        assert final not in TRANSITIONS
        for s in Status:
            with pytest.raises(TransitionError):
                check_transition(final, s)
    with pytest.raises(TransitionError):
        check_transition(Status.REQUESTED, Status.SENT)  # cannot skip approval/queue
    with pytest.raises(TransitionError):
        check_transition(Status.SENT, Status.CANCELLED)  # on the wire: only a read-back result
    with pytest.raises(TransitionError):
        check_transition(Status.SENT, Status.EXPIRED)
    check_transition(Status.SENT, Status.PARTIAL)


def test_request_validation() -> None:
    assert req(cmd_type="set_power", target={"devices": [1]}, pct=50).params() == {"pct": 50}
    for bad in (
        {"cmd_type": "set_power", "target": {"devices": [1]}},  # pct missing
        {"cmd_type": "set_power", "target": {"devices": [1]}, "pct": 101},
        {"cmd_type": "remote_off", "target": {"devices": [1]}, "pct": 10},  # pct not allowed
        {"cmd_type": "reset_power", "target": {"devices": [1], "site_id": 2}},  # two targets
        {"cmd_type": "reset_power", "target": {"tag": "string1"}},  # a tag needs its site
        {"cmd_type": "reset_power", "target": {"devices": [1], "tag": "string1"}},
        {"cmd_type": "reset_power", "target": {}},
        {"cmd_type": "reset_power", "target": {"devices": []}},
        {"cmd_type": "reset_power", "target": {"devices": [1, 1]}},
        {"cmd_type": "format_disk", "target": {"devices": [1]}},
    ):
        with pytest.raises(ValidationError):
            req(**bad)


def test_approval_rules() -> None:
    one = Target(devices=(1,))
    assert not needs_approval(req(cmd_type="set_power", target={"devices": [1]}, pct=50), POLICY)
    assert needs_approval(req(cmd_type="set_power", target={"site_id": 1}, pct=50), POLICY)
    assert needs_approval(req(cmd_type="reset_power", target={"site_id": 1, "tag": "string1"}), POLICY)
    assert needs_approval(req(cmd_type="remote_off", target={"devices": [1]}), POLICY)
    assert not needs_approval(req(cmd_type="remote_on", target={"devices": [1]}), POLICY)
    relaxed = ControlPolicy(approval_types=(), site_wide_needs_approval=False)
    assert not needs_approval(req(cmd_type="remote_off", target={"site_id": 1}), relaxed)
    assert one.site_wide is False
    check_approver("admin", "b@x.io", "a@x.io", POLICY)
    with pytest.raises(PermissionDenied):
        check_approver("admin", "A@x.io ", "a@x.io", POLICY)  # same person
    with pytest.raises(PermissionDenied):
        check_approver("operator", "b@x.io", "a@x.io", POLICY)
    check_approver("operator", "b@x.io", "a@x.io", ControlPolicy(approver_role="operator"))


# ---- database lifecycle ---------------------------------------------------------------------------


@pytest.fixture
async def db(db_url: str) -> AsyncIterator[tuple[AsyncSession, dict[str, int]]]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s:
        await sync_fleet(s, sim_fleet(2, 2))
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        await s.commit()
        site = await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "demo", SiteRow.code == "GES01"))
        devs = list(await s.scalars(select(DeviceRow.id).where(DeviceRow.org_id == "demo").order_by(DeviceRow.id)))
        zdev = await s.scalar(select(DeviceRow.id).where(DeviceRow.org_id == "zz"))
        yield s, {"site": site or 0, "d1": devs[0], "d2": devs[1], "d3": devs[2], "zdev": zdev or 0}
    await eng.dispose()


async def audit(s: AsyncSession, cmd_id: int) -> list[tuple[str, str]]:
    rows = await s.scalars(select(AuditRow).where(AuditRow.target == f"command:{cmd_id}").order_by(AuditRow.id))
    return [(r.action, r.actor) for r in rows]


async def test_single_device_command_is_auto_approved(db: tuple[AsyncSession, dict[str, int]]) -> None:
    s, ids = db
    assert (await load_policy(s, "demo")) == ControlPolicy()  # synced from fleet config
    r = req(cmd_type="set_power", target={"devices": [ids["d1"]]}, pct=60)
    cmd = await create_command(s, org_id="demo", actor="op@demo.io", role="operator", req=r, now=T0)
    assert cmd.status == "approved" and not cmd.approval_required and cmd.approved_by == "op@demo.io"
    assert cmd.mode == "dynamic" and cmd.device_id == ids["d1"] and cmd.site_id == ids["site"]
    assert cmd.expires_at == T0 + timedelta(minutes=30)
    for st in (Status.QUEUED, Status.SENT, Status.VERIFIED):
        await advance(s, cmd, st, now=T0)
    assert cmd.expires_at is None
    assert await audit(s, cmd.id) == [
        ("command.requested", "op@demo.io"),
        ("command.approved", "op@demo.io"),
        ("command.queued", "system"),
        ("command.sent", "system"),
        ("command.verified", "system"),
    ]
    with pytest.raises(TransitionError):
        await advance(s, cmd, Status.FAILED)


async def test_site_wide_needs_second_admin(db: tuple[AsyncSession, dict[str, int]]) -> None:
    s, ids = db
    r = req(cmd_type="set_power", target={"site_id": ids["site"]}, pct=0, mode="permanent")
    cmd = await create_command(s, org_id="demo", actor="adm@demo.io", role="admin", req=r, now=T0)
    assert cmd.status == "requested" and cmd.approval_required and cmd.mode == "permanent"
    with pytest.raises(PermissionDenied):  # requester cannot approve own command, even as admin
        await approve(s, cmd.id, org_id="demo", actor="adm@demo.io", role="admin")
    with pytest.raises(PermissionDenied):
        await approve(s, cmd.id, org_id="demo", actor="op2@demo.io", role="operator")
    with pytest.raises(NotFound):  # other org cannot see it
        await approve(s, cmd.id, org_id="zz", actor="b@zz.io", role="admin")
    await approve(s, cmd.id, org_id="demo", actor="adm2@demo.io", role="admin", now=T0 + timedelta(minutes=1))
    assert cmd.status == "approved" and cmd.approved_by == "adm2@demo.io"
    with pytest.raises(TransitionError):
        await approve(s, cmd.id, org_id="demo", actor="adm3@demo.io", role="admin")
    assert [a for a, _ in await audit(s, cmd.id)] == ["command.requested", "command.approved"]


async def test_remote_off_reject_cancel_and_permissions(db: tuple[AsyncSession, dict[str, int]]) -> None:
    s, ids = db
    off = req(cmd_type="remote_off", target={"devices": [ids["d1"], ids["d2"]]})
    with pytest.raises(PermissionDenied):
        await create_command(s, org_id="demo", actor="v@demo.io", role="viewer", req=off)
    c1 = await create_command(s, org_id="demo", actor="op@demo.io", role="operator", req=off, now=T0)
    assert c1.status == "requested" and c1.device_id is None and c1.target == {"devices": [ids["d1"], ids["d2"]]}
    await reject(s, c1.id, org_id="demo", actor="adm@demo.io", role="admin", reason="gece değil", now=T0)
    assert c1.status == "rejected" and c1.expires_at is None

    c2 = await create_command(s, org_id="demo", actor="op@demo.io", role="operator", req=off, now=T0)
    with pytest.raises(PermissionDenied):
        await cancel(s, c2.id, org_id="demo", actor="op2@demo.io", role="operator")
    await cancel(s, c2.id, org_id="demo", actor="OP@demo.io", role="operator", now=T0)
    assert c2.status == "cancelled"

    with pytest.raises(NotFound):
        await create_command(
            s,
            org_id="demo",
            actor="op@demo.io",
            role="operator",
            req=req(cmd_type="reset_alarms", target={"devices": [ids["zdev"]]}),
        )
    with pytest.raises(NotFound):
        await create_command(
            s,
            org_id="demo",
            actor="op@demo.io",
            role="operator",
            req=req(cmd_type="reset_alarms", target={"site_id": ids["site"], "tag": "nope"}),
        )
    tagged = await create_command(
        s,
        org_id="demo",
        actor="op@demo.io",
        role="operator",
        req=req(cmd_type="reset_alarms", target={"site_id": ids["site"], "tag": "string1"}),
    )
    assert tagged.status == "requested"  # tag = site-wide style target -> approval


async def test_expiry(db: tuple[AsyncSession, dict[str, int]]) -> None:
    s, ids = db
    one = req(cmd_type="reset_power", target={"devices": [ids["d3"]]})
    waiting = await create_command(
        s,
        org_id="demo",
        actor="op@demo.io",
        role="operator",
        req=req(cmd_type="remote_off", target={"devices": [ids["d3"]]}),
        now=T0,
    )
    queued = await create_command(s, org_id="demo", actor="op@demo.io", role="operator", req=one, now=T0)
    await advance(s, queued, Status.QUEUED, now=T0)
    sent = await create_command(s, org_id="demo", actor="op@demo.io", role="operator", req=one, now=T0)
    await advance(s, sent, Status.QUEUED, now=T0)
    await advance(s, sent, Status.SENT, now=T0)
    assert await expire_due(s, now=T0 + timedelta(minutes=9)) == 0
    assert await expire_due(s, now=T0 + timedelta(minutes=10)) == 1  # queued: execute_ttl 10 min
    assert queued.status == "expired"
    assert await expire_due(s, now=T0 + timedelta(minutes=30), org_id="zz") == 0
    assert await expire_due(s, now=T0 + timedelta(minutes=30)) == 1
    assert waiting.status == "expired" and sent.status == "sent"  # sent never expires
    assert ("command.expired", "system") in await audit(s, waiting.id)
