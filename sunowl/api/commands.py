"""Control endpoints: create, preview, approve/reject/cancel and follow commands (Faz 4/04a).

The API only writes to the command table; the executor in the collector does the device I/O.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user
from sunowl.api.deps import get_session
from sunowl.control import service
from sunowl.control.commands import CommandRequest, CommandType, PermissionDenied, TransitionError, needs_approval
from sunowl.control.runner import target_devices
from sunowl.db.schema import CommandRow, CurtailmentRow, DeviceRow, GatewayRow, SiteRow

router = APIRouter(tags=["control"])


class CommandScope(BaseModel):
    """What a command touches, so nobody has to approve a bare "whole site"."""

    sites: list[str]
    devices: int
    nominal_kw: float
    names: list[str]  # first few devices of a device-list target


class CommandOut(BaseModel):
    id: int
    created_at: datetime
    updated_at: datetime
    requested_by: str
    site_id: int | None
    device_id: int | None
    cmd_type: str
    target: dict[str, Any]
    mode: str | None
    params: dict[str, Any]
    status: str
    approval_required: bool
    approved_by: str | None
    approved_at: datetime | None
    expires_at: datetime | None
    attempts: int
    result: dict[str, Any] | None
    scope: CommandScope


class CommandPage(BaseModel):
    items: list[CommandOut]
    next_before_id: int | None


class PreviewSite(BaseModel):
    id: int
    code: str


class PreviewOut(BaseModel):
    devices: int
    nominal_kw: float
    sites: list[PreviewSite]
    needs_approval: bool
    mode: str | None
    limit_kw: float | None  # set_power: resulting ceiling for the whole target


class RejectIn(BaseModel):
    reason: str = Field(default="", max_length=500)


class CurtailmentOut(BaseModel):
    device_id: int
    device: str
    site_id: int
    command_id: int | None
    mode: str
    pct: float
    set_at: datetime
    refreshed_at: datetime
    until: datetime | None
    failures: int
    last_error: str | None


SCOPE_NAMES = 5


async def _outs(session: AsyncSession, org_id: str, rows: list[CommandRow]) -> list[CommandOut]:
    """Commands with their resolved scope; one inverter query for the whole page."""
    if not rows:
        return []
    fleet = (
        await session.execute(
            select(DeviceRow.id, DeviceRow.name, DeviceRow.nominal_kw, DeviceRow.tags, SiteRow.id, SiteRow.code)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .join(SiteRow, SiteRow.id == GatewayRow.site_id)
            .where(DeviceRow.org_id == org_id, DeviceRow.enabled, DeviceRow.kind == "inverter")
            .order_by(SiteRow.code, DeviceRow.name)
        )
    ).all()

    def scope(target: dict[str, Any]) -> CommandScope:  # same rules as runner.target_devices
        names: list[str] = []
        site_id, tag = target.get("site_id"), target.get("tag")
        if site_id is not None or tag is not None:  # tag alone: commands from before D-101
            hit = [
                d
                for d in fleet
                if (site_id is None or d[4] == int(site_id)) and (tag is None or str(tag) in (d[3] or []))
            ]
        else:
            ids = {int(x) for x in target.get("devices", [])}
            hit = [d for d in fleet if d[0] in ids]
            names = [d[1] for d in hit[:SCOPE_NAMES]]
        return CommandScope(
            sites=sorted({d[5] for d in hit}),
            devices=len(hit),
            nominal_kw=round(sum(d[2] for d in hit), 1),
            names=names,
        )

    return [
        CommandOut(
            id=c.id,
            created_at=c.created_at,
            updated_at=c.updated_at,
            requested_by=c.requested_by,
            site_id=c.site_id,
            device_id=c.device_id,
            cmd_type=c.cmd_type,
            target=c.target or {},
            mode=c.mode,
            params=c.params or {},
            status=c.status,
            approval_required=c.approval_required,
            approved_by=c.approved_by,
            approved_at=c.approved_at,
            expires_at=c.expires_at,
            attempts=c.attempts,
            result=c.result,
            scope=scope(c.target or {}),
        )
        for c in rows
    ]


async def _out(session: AsyncSession, c: CommandRow) -> CommandOut:
    return (await _outs(session, c.org_id, [c]))[0]


def _raise(e: Exception) -> NoReturn:
    if isinstance(e, PermissionDenied):
        raise HTTPException(403, str(e)) from None
    if isinstance(e, service.NotFound):
        raise HTTPException(404, str(e)) from None
    if isinstance(e, TransitionError):
        raise HTTPException(409, str(e)) from None
    raise e


ERRORS = (PermissionDenied, service.NotFound, TransitionError)


@router.post("/commands/preview", response_model=PreviewOut)
async def preview(
    req: CommandRequest, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> PreviewOut:
    """What a command would touch: device count and nominal power, for the confirmation dialog."""
    refs, _ = await target_devices(session, user.org_id, req.target.model_dump(mode="json", exclude_none=True))
    if req.target.devices is not None and len(refs) != len(req.target.devices):
        raise HTTPException(404, "cihaz bulunamadı")
    if not refs:
        raise HTTPException(404, "hedefte etkin cihaz yok")
    site_rows = (
        await session.execute(
            select(SiteRow.id, SiteRow.code, SiteRow.curtail_mode)
            .where(SiteRow.org_id == user.org_id, SiteRow.id.in_(await _site_ids(session, [r.device_id for r in refs])))
            .order_by(SiteRow.code)
        )
    ).all()
    nominal_kw = sum(r.nominal_w for r in refs) / 1000
    policy = await service.load_policy(session, user.org_id)
    mode: str | None = None
    limit_kw: float | None = None
    if req.cmd_type is CommandType.SET_POWER:
        site_mode = site_rows[0][2] if len(site_rows) == 1 else "dynamic"
        mode = (req.mode.value if req.mode else site_mode) or "dynamic"
        limit_kw = nominal_kw * float(req.pct or 0) / 100
    elif req.cmd_type in (CommandType.SET_REACTIVE, CommandType.SET_POWER_FACTOR, CommandType.RESET_REACTIVE):
        mode = "permanent"  # D-095: reactive settings are permanent (no keepalive)
    return PreviewOut(
        devices=len(refs),
        nominal_kw=round(nominal_kw, 1),
        sites=[PreviewSite(id=r[0], code=r[1]) for r in site_rows],
        needs_approval=needs_approval(req, policy),
        mode=mode,
        limit_kw=None if limit_kw is None else round(limit_kw, 1),
    )


async def _site_ids(session: AsyncSession, device_ids: list[int]) -> list[int]:
    rows = await session.scalars(
        select(GatewayRow.site_id)
        .join(DeviceRow, DeviceRow.gateway_id == GatewayRow.id)
        .where(DeviceRow.id.in_(device_ids))
    )
    return sorted(set(rows.all()))


@router.post("/commands", response_model=CommandOut, status_code=201)
async def create(
    req: CommandRequest, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> CommandOut:
    try:
        cmd = await service.create_command(
            session, org_id=user.org_id, actor=user.email, role=user.role.name.lower(), req=req
        )
    except ERRORS as e:
        _raise(e)
    await session.commit()
    return await _out(session, cmd)


@router.get("/commands", response_model=CommandPage)
async def list_commands(
    status: str | None = None,
    site_id: int | None = None,
    device_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    before_id: int | None = None,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> CommandPage:
    q = select(CommandRow).where(CommandRow.org_id == user.org_id)
    if status is not None:
        q = q.where(CommandRow.status.in_(status.split(",")))
    if site_id is not None:
        q = q.where(CommandRow.site_id == site_id)
    if device_id is not None:
        q = q.where(CommandRow.device_id == device_id)
    if before_id is not None:
        q = q.where(CommandRow.id < before_id)
    rows = list(await session.scalars(q.order_by(CommandRow.id.desc()).limit(limit + 1)))
    more = len(rows) > limit
    rows = rows[:limit]
    return CommandPage(items=await _outs(session, user.org_id, rows), next_before_id=rows[-1].id if more else None)


@router.get("/commands/{cmd_id}", response_model=CommandOut)
async def get_command(
    cmd_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> CommandOut:
    try:
        return await _out(session, await service.get_command(session, user.org_id, cmd_id))
    except ERRORS as e:
        _raise(e)


@router.post("/commands/{cmd_id}/approve", response_model=CommandOut)
async def approve(
    cmd_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> CommandOut:
    try:
        cmd = await service.approve(session, cmd_id, org_id=user.org_id, actor=user.email, role=user.role.name.lower())
    except ERRORS as e:
        _raise(e)
    await session.commit()
    return await _out(session, cmd)


@router.post("/commands/{cmd_id}/reject", response_model=CommandOut)
async def reject(
    cmd_id: int,
    body: RejectIn,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> CommandOut:
    try:
        cmd = await service.reject(
            session, cmd_id, org_id=user.org_id, actor=user.email, role=user.role.name.lower(), reason=body.reason
        )
    except ERRORS as e:
        _raise(e)
    await session.commit()
    return await _out(session, cmd)


@router.post("/commands/{cmd_id}/cancel", response_model=CommandOut)
async def cancel(
    cmd_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> CommandOut:
    try:
        cmd = await service.cancel(session, cmd_id, org_id=user.org_id, actor=user.email, role=user.role.name.lower())
    except ERRORS as e:
        _raise(e)
    await session.commit()
    return await _out(session, cmd)


@router.get("/curtailments", response_model=list[CurtailmentOut])
async def curtailments(
    site_id: int | None = None, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[CurtailmentOut]:
    q = (
        select(CurtailmentRow, DeviceRow.name)
        .join(DeviceRow, DeviceRow.id == CurtailmentRow.device_id)
        .where(CurtailmentRow.org_id == user.org_id)
    )
    if site_id is not None:
        q = q.where(CurtailmentRow.site_id == site_id)
    rows = (await session.execute(q.order_by(CurtailmentRow.site_id, DeviceRow.name))).all()
    return [
        CurtailmentOut(
            device_id=c.device_id,
            device=name,
            site_id=c.site_id,
            command_id=c.command_id,
            mode=c.mode,
            pct=c.pct,
            set_at=c.set_at,
            refreshed_at=c.refreshed_at,
            until=c.until,
            failures=c.failures,
            last_error=c.last_error,
        )
        for c, name in rows
    ]
