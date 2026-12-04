"""Maintenance windows and alarm mutes (ek/03, D-091): list for everyone, create/end for operators."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.alarms.maintenance import MaintenanceError, create_window, effective_end, end_window, scope_label
from sunowl.api.auth import CurrentUser, current_user, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.schema import MaintenanceRow

router = APIRouter(tags=["maintenance"])
operator = require_role(Role.OPERATOR)


class MaintenanceIn(BaseModel):
    site_id: int
    gateway_id: int | None = None
    device_id: int | None = None
    code: str | None = Field(default=None, max_length=64)  # set: mute this alarm code only
    starts_at: datetime | None = None  # default: now
    ends_at: datetime | None = None
    hours: float | None = Field(default=None, gt=0, le=31 * 24)  # alternative to ends_at
    reason: str = Field(min_length=1, max_length=500)


class MaintenanceOut(BaseModel):
    id: int
    site_id: int
    gateway_id: int | None
    device_id: int | None
    scope: str
    code: str | None
    kind: Literal["maintenance", "mute"]
    starts_at: datetime
    ends_at: datetime
    ended_at: datetime | None
    active: bool
    reason: str
    created_by: str
    created_at: datetime


async def _out(s: AsyncSession, row: MaintenanceRow, now: datetime) -> MaintenanceOut:
    return MaintenanceOut(
        id=row.id,
        site_id=row.site_id,
        gateway_id=row.gateway_id,
        device_id=row.device_id,
        scope=await scope_label(s, row),
        code=row.code,
        kind="mute" if row.code else "maintenance",
        starts_at=row.starts_at,
        ends_at=row.ends_at,
        ended_at=row.ended_at,
        active=row.starts_at <= now < effective_end(row),
        reason=row.reason,
        created_by=row.created_by,
        created_at=row.created_at,
    )


@router.get("/maintenance", response_model=list[MaintenanceOut])
async def list_maintenance(
    state: Literal["current", "all"] = "current",
    site_id: int | None = None,
    limit: int = Query(100, ge=1, le=500),
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[MaintenanceOut]:
    """``current``: active or upcoming; ``all``: also ended (newest first)."""
    now = datetime.now(UTC)
    q = select(MaintenanceRow).where(MaintenanceRow.org_id == user.org_id)
    if site_id is not None:
        q = q.where(MaintenanceRow.site_id == site_id)
    if state == "current":
        q = q.where(MaintenanceRow.ends_at > now, or_(MaintenanceRow.ended_at.is_(None), MaintenanceRow.ended_at > now))
    rows = await session.scalars(q.order_by(MaintenanceRow.starts_at.desc()).limit(limit))
    return [await _out(session, r, now) for r in rows]


@router.post("/maintenance", response_model=MaintenanceOut, status_code=201)
async def add_maintenance(
    body: MaintenanceIn, user: CurrentUser = Depends(operator), session: AsyncSession = Depends(get_session)
) -> MaintenanceOut:
    now = datetime.now(UTC)
    start = body.starts_at or now
    end = body.ends_at or (start + timedelta(hours=body.hours) if body.hours else None)
    if end is None:
        raise HTTPException(422, "bitiş zamanı (ends_at) veya süre (hours) gerekli")
    try:
        row = await create_window(
            session,
            org_id=user.org_id,
            actor=user.email,
            site_id=body.site_id,
            gateway_id=body.gateway_id,
            device_id=body.device_id,
            code=body.code,
            starts_at=start,
            ends_at=end,
            reason=body.reason,
            now=now,
        )
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    except MaintenanceError as e:
        raise HTTPException(422, str(e)) from None
    out = await _out(session, row, now)
    await session.commit()
    return out


@router.post("/maintenance/{window_id}/end", response_model=MaintenanceOut)
async def stop_maintenance(
    window_id: int, user: CurrentUser = Depends(operator), session: AsyncSession = Depends(get_session)
) -> MaintenanceOut:
    now = datetime.now(UTC)
    try:
        row = await end_window(session, org_id=user.org_id, actor=user.email, window_id=window_id, now=now)
    except LookupError as e:
        raise HTTPException(404, str(e)) from None
    except MaintenanceError as e:
        raise HTTPException(409, str(e)) from None
    out = await _out(session, row, now)
    await session.commit()
    return out
