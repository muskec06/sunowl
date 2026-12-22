"""Command lifecycle on the database: create, approve, reject, cancel, expire. Every transition -> audit_log.

No device I/O here (see control/executor.py, control/runner.py).
All functions take the caller's org and act only on it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.control.commands import (
    FINAL,
    CommandRequest,
    CommandType,
    PermissionDenied,
    Status,
    TransitionError,
    can_request,
    check_approver,
    check_transition,
    deadline,
    needs_approval,
)
from sunowl.core.models import ControlPolicy, CurtailMode
from sunowl.db.license import LicenseReadOnly, check_writable, is_release
from sunowl.db.schema import AuditRow, CommandRow, DeviceRow, GatewayRow, OrgRow, SiteRow


class NotFound(LookupError):
    pass


def _now(now: datetime | None) -> datetime:
    return now if now is not None else datetime.now(UTC)


async def load_policy(session: AsyncSession, org_id: str) -> ControlPolicy:
    org = await session.get(OrgRow, org_id)
    raw: Any = (org.settings or {}).get("control") if org is not None else None
    return ControlPolicy.model_validate(raw) if isinstance(raw, dict) else ControlPolicy()


def _audit(session: AsyncSession, cmd: CommandRow, actor: str, action: str, data: dict[str, Any]) -> None:
    session.add(AuditRow(org_id=cmd.org_id, actor=actor, action=action, target=f"command:{cmd.id}", data=data))


async def _set_status(
    session: AsyncSession,
    cmd: CommandRow,
    new: Status,
    *,
    actor: str,
    now: datetime,
    policy: ControlPolicy,
    data: dict[str, Any] | None = None,
) -> None:
    old = Status(cmd.status)
    check_transition(old, new)
    cmd.status = new.value
    cmd.updated_at = now
    cmd.expires_at = deadline(new, now, policy)
    _audit(session, cmd, actor, f"command.{new.value}", {"from": old.value, "to": new.value, **(data or {})})
    await session.flush()
    if new is Status.APPROVED:  # wake the executor (delivered on commit)
        await session.execute(text("SELECT pg_notify('commands', :id)"), {"id": str(cmd.id)})


async def _resolve_target(session: AsyncSession, org_id: str, req: CommandRequest) -> tuple[int | None, int | None]:
    """Validate the target belongs to the org; return (site_id, single device_id)."""
    t = req.target
    if t.site_id is not None:
        site = await session.get(SiteRow, t.site_id)
        if site is None or site.org_id != org_id:
            raise NotFound("saha bulunamadı")
        if t.tag is not None:
            devs = await session.scalars(
                select(DeviceRow.id)
                .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
                .where(
                    GatewayRow.site_id == site.id,
                    DeviceRow.enabled.is_(True),
                    DeviceRow.kind == "inverter",
                    DeviceRow.tags.contains([t.tag]),
                )
            )
            if not devs.first():
                raise NotFound(f"{site.code} sahasında etiketli cihaz yok: {t.tag}")
        return site.id, None
    assert t.devices is not None
    rows = (
        await session.execute(
            select(DeviceRow.id, GatewayRow.site_id)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .where(DeviceRow.org_id == org_id, DeviceRow.id.in_(t.devices), DeviceRow.kind == "inverter")
        )
    ).all()
    found = {r[0]: r[1] for r in rows}
    missing = sorted(set(t.devices) - set(found))
    if missing:
        raise NotFound(f"cihaz bulunamadı: {missing}")
    sites = set(found.values())
    return (sites.pop() if len(sites) == 1 else None), (t.devices[0] if len(t.devices) == 1 else None)


async def _unlocked(session: AsyncSession, org_id: str, req: CommandRequest) -> None:
    """Refuse a command touching any write-locked gateway (D-090); the driver refuses too, this gives a clear 403."""
    t = req.target
    q = (
        select(GatewayRow.code)
        .join(DeviceRow, DeviceRow.gateway_id == GatewayRow.id)
        .where(GatewayRow.org_id == org_id, GatewayRow.active, ~GatewayRow.writes, DeviceRow.kind == "inverter")
    )
    if t.site_id is not None:
        q = q.where(GatewayRow.site_id == t.site_id)
        if t.tag is not None:
            q = q.where(DeviceRow.tags.contains([t.tag]))
    else:
        q = q.where(DeviceRow.id.in_(t.devices or ()))
    locked = sorted(set(await session.scalars(q)))
    if locked:
        raise PermissionDenied(f"yazma kilitli gateway: {', '.join(locked)} (fleet.yaml 'writes')")


async def _licensed(session: AsyncSession, cmd_type: str, params: dict[str, Any] | None) -> None:
    if not is_release(cmd_type, params):
        try:
            await check_writable(session)
        except LicenseReadOnly as e:
            raise PermissionDenied(str(e)) from None


async def create_command(
    session: AsyncSession, *, org_id: str, actor: str, role: str, req: CommandRequest, now: datetime | None = None
) -> CommandRow:
    if not can_request(role):
        raise PermissionDenied("komut için en az operator rolü gerekli")
    await _licensed(session, req.cmd_type.value, req.params())
    t = _now(now)
    policy = await load_policy(session, org_id)
    site_id, device_id = await _resolve_target(session, org_id, req)
    await _unlocked(session, org_id, req)
    mode: str | None = None
    if req.cmd_type is CommandType.SET_POWER:
        site = await session.get(SiteRow, site_id) if site_id is not None else None
        mode = (req.mode or (CurtailMode(site.curtail_mode) if site else CurtailMode.DYNAMIC)).value
    elif req.cmd_type in (CommandType.SET_REACTIVE, CommandType.SET_POWER_FACTOR, CommandType.RESET_REACTIVE):
        mode = "permanent"  # D-095: reactive settings are permanent (no keepalive)
    approval = needs_approval(req, policy)
    cmd = CommandRow(
        org_id=org_id,
        created_at=t,
        updated_at=t,
        requested_by=actor,
        site_id=site_id,
        device_id=device_id,
        cmd_type=req.cmd_type.value,
        target=req.target.model_dump(mode="json", exclude_none=True),
        mode=mode,
        params=req.params(),
        status=Status.REQUESTED.value,
        approval_required=approval,
        expires_at=deadline(Status.REQUESTED, t, policy),
    )
    session.add(cmd)
    await session.flush()
    _audit(
        session,
        cmd,
        actor,
        "command.requested",
        {"to": Status.REQUESTED.value, "type": cmd.cmd_type, "target": cmd.target, "params": cmd.params, "mode": mode},
    )
    if not approval:
        cmd.approved_by, cmd.approved_at = actor, t
        await _set_status(session, cmd, Status.APPROVED, actor=actor, now=t, policy=policy, data={"auto": True})
    await session.flush()
    return cmd


async def get_command(session: AsyncSession, org_id: str, cmd_id: int) -> CommandRow:
    cmd = await session.get(CommandRow, cmd_id)
    if cmd is None or cmd.org_id != org_id:
        raise NotFound("komut bulunamadı")
    return cmd


async def approve(
    session: AsyncSession, cmd_id: int, *, org_id: str, actor: str, role: str, now: datetime | None = None
) -> CommandRow:
    cmd = await get_command(session, org_id, cmd_id)
    policy = await load_policy(session, org_id)
    if cmd.status != Status.REQUESTED.value:
        raise TransitionError(f"yalnız 'requested' komut onaylanır (şu an {cmd.status})")
    check_approver(role, actor, cmd.requested_by, policy)
    await _licensed(session, cmd.cmd_type, cmd.params)
    t = _now(now)
    cmd.approved_by, cmd.approved_at = actor, t
    await _set_status(session, cmd, Status.APPROVED, actor=actor, now=t, policy=policy)
    return cmd


async def reject(
    session: AsyncSession,
    cmd_id: int,
    *,
    org_id: str,
    actor: str,
    role: str,
    reason: str = "",
    now: datetime | None = None,
) -> CommandRow:
    cmd = await get_command(session, org_id, cmd_id)
    policy = await load_policy(session, org_id)
    check_approver(role, actor, cmd.requested_by, policy)
    await _set_status(session, cmd, Status.REJECTED, actor=actor, now=_now(now), policy=policy, data={"reason": reason})
    return cmd


async def cancel(
    session: AsyncSession, cmd_id: int, *, org_id: str, actor: str, role: str, now: datetime | None = None
) -> CommandRow:
    """The requester or an admin may cancel until the command has been sent."""
    cmd = await get_command(session, org_id, cmd_id)
    if role != "admin" and actor.strip().lower() != cmd.requested_by.strip().lower():
        raise PermissionDenied("yalnız isteyen kişi veya admin iptal edebilir")
    policy = await load_policy(session, org_id)
    await _set_status(session, cmd, Status.CANCELLED, actor=actor, now=_now(now), policy=policy)
    return cmd


async def advance(
    session: AsyncSession,
    cmd: CommandRow,
    new: Status,
    *,
    actor: str = "system",
    now: datetime | None = None,
    data: dict[str, Any] | None = None,
) -> CommandRow:
    """Executor-side transitions (queued/sent/verified/partial/failed)."""
    policy = await load_policy(session, cmd.org_id)
    await _set_status(session, cmd, new, actor=actor, now=_now(now), policy=policy, data=data)
    return cmd


async def expire_due(session: AsyncSession, *, now: datetime | None = None, org_id: str | None = None) -> int:
    t = _now(now)
    q = select(CommandRow).where(
        CommandRow.expires_at.is_not(None),
        CommandRow.expires_at <= t,
        CommandRow.status.not_in([s.value for s in FINAL]),
    )
    if org_id is not None:
        q = q.where(CommandRow.org_id == org_id)
    n = 0
    for cmd in (await session.scalars(q.with_for_update(skip_locked=True))).all():
        policy = await load_policy(session, cmd.org_id)
        await _set_status(session, cmd, Status.EXPIRED, actor="system", now=t, policy=policy)
        n += 1
    return n
