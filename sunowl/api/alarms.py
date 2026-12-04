"""Alarm centre: list/filter, acknowledge, notes (Faz 5/02). Alarms are ``events`` rows with kind='alarm'."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.audit import audit
from sunowl.db.schema import DeviceRow, EventRow, SiteRow

router = APIRouter(tags=["alarms"])
operator = require_role(Role.OPERATOR)
KIND = "alarm"
State = Literal["open", "acked", "active", "closed", "all"]
SEVERITIES = ("critical", "warning", "info")


class Note(BaseModel):
    ts: datetime
    by: str
    text: str


class AlarmOut(BaseModel):
    id: int
    ts: datetime
    site_id: int | None
    site: str | None
    device_id: int | None
    device: str | None
    severity: str
    code: str | None
    message: str
    cleared_at: datetime | None
    ack_at: datetime | None
    ack_by: str | None
    repeats: int
    notes: list[Note]
    maintenance: bool = False  # opened inside a maintenance window / mute: not notified (ek/03)


class AlarmPage(BaseModel):
    items: list[AlarmOut]
    next_before_id: int | None


class SiteAlarmCount(BaseModel):
    site_id: int
    critical: int
    warning: int
    info: int
    unacked: int


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


def _out(e: EventRow, site: str | None, device: str | None) -> AlarmOut:
    data: dict[str, Any] = e.data or {}
    return AlarmOut(
        id=e.id,
        ts=e.ts,
        site_id=e.site_id,
        site=site,
        device_id=e.device_id,
        device=device,
        severity=e.severity,
        code=e.code,
        message=e.message,
        cleared_at=e.cleared_at,
        ack_at=e.ack_at,
        ack_by=e.ack_by,
        repeats=int(data.get("repeats", 0)),
        notes=[Note.model_validate(n) for n in data.get("notes", [])],
        maintenance=bool(data.get("maintenance")),
    )


def _base(org_id: str) -> Select[EventRow, str, str]:
    return (
        select(EventRow, SiteRow.code, DeviceRow.name)
        .outerjoin(SiteRow, SiteRow.id == EventRow.site_id)
        .outerjoin(DeviceRow, DeviceRow.id == EventRow.device_id)
        .where(EventRow.org_id == org_id, EventRow.kind == KIND)
    )


@router.get("/alarms", response_model=AlarmPage)
async def list_alarms(
    site_id: int | None = None,
    device_id: int | None = None,
    severity: str | None = Query(None, description="comma separated: critical,warning,info"),
    state: State = "active",
    limit: int = Query(100, ge=1, le=500),
    before_id: int | None = None,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> AlarmPage:
    q = _base(user.org_id)
    if site_id is not None:
        q = q.where(EventRow.site_id == site_id)
    if device_id is not None:
        q = q.where(EventRow.device_id == device_id)
    if severity:
        sev = [s for s in severity.split(",") if s]
        if any(s not in SEVERITIES for s in sev):
            raise HTTPException(422, f"önem: {', '.join(SEVERITIES)}")
        q = q.where(EventRow.severity.in_(sev))
    if state == "open":
        q = q.where(EventRow.cleared_at.is_(None), EventRow.ack_at.is_(None))
    elif state == "acked":
        q = q.where(EventRow.cleared_at.is_(None), EventRow.ack_at.is_not(None))
    elif state == "active":
        q = q.where(EventRow.cleared_at.is_(None))
    elif state == "closed":
        q = q.where(EventRow.cleared_at.is_not(None))
    if before_id is not None:
        q = q.where(EventRow.id < before_id)
    rows = (await session.execute(q.order_by(EventRow.id.desc()).limit(limit + 1))).all()
    items = [_out(e, s, d) for e, s, d in rows[:limit]]
    return AlarmPage(items=items, next_before_id=items[-1].id if len(rows) > limit else None)


@router.get("/alarms/summary", response_model=list[SiteAlarmCount])
async def alarm_summary(
    user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[SiteAlarmCount]:
    """Active alarms per site by severity (fleet cards)."""
    rows = await session.execute(
        select(
            EventRow.site_id,
            EventRow.severity,
            func.count(),
            func.count().filter(EventRow.ack_at.is_(None)),
        )
        .where(
            EventRow.org_id == user.org_id,
            EventRow.kind == KIND,
            EventRow.cleared_at.is_(None),
            EventRow.site_id.is_not(None),
        )
        .group_by(EventRow.site_id, EventRow.severity)
    )
    out: dict[int, SiteAlarmCount] = {}
    for site_id, sev, n, unacked in rows.all():
        if site_id is None:
            continue
        c = out.setdefault(site_id, SiteAlarmCount(site_id=site_id, critical=0, warning=0, info=0, unacked=0))
        if sev in SEVERITIES:
            setattr(c, sev, getattr(c, sev) + n)
        c.unacked += unacked
    return [out[k] for k in sorted(out)]


async def _get(session: AsyncSession, org_id: str, alarm_id: int) -> tuple[EventRow, str | None, str | None]:
    row = (await session.execute(_base(org_id).where(EventRow.id == alarm_id))).first()
    if row is None:
        raise HTTPException(404, "alarm bulunamadı")
    return row[0], row[1], row[2]


@router.get("/alarms/{alarm_id}", response_model=AlarmOut)
async def get_alarm(
    alarm_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> AlarmOut:
    return _out(*await _get(session, user.org_id, alarm_id))


@router.post("/alarms/{alarm_id}/ack", response_model=AlarmOut)
async def ack_alarm(
    alarm_id: int, user: CurrentUser = Depends(operator), session: AsyncSession = Depends(get_session)
) -> AlarmOut:
    e, site, dev = await _get(session, user.org_id, alarm_id)
    if e.ack_at is None:
        e.ack_at, e.ack_by = datetime.now(UTC), user.email
        audit(session, user.org_id, user.email, "alarm.acked", f"alarm:{e.id}", code=e.code, message=e.message)
        await session.commit()
    return _out(e, site, dev)


@router.post("/alarms/{alarm_id}/notes", response_model=AlarmOut)
async def add_note(
    alarm_id: int,
    body: NoteIn,
    user: CurrentUser = Depends(operator),
    session: AsyncSession = Depends(get_session),
) -> AlarmOut:
    e, site, dev = await _get(session, user.org_id, alarm_id)
    data: dict[str, Any] = dict(e.data or {})
    note = {"ts": datetime.now(UTC).isoformat(), "by": user.email, "text": body.text.strip()}
    data["notes"] = [*data.get("notes", []), note]
    e.data = data
    audit(session, user.org_id, user.email, "alarm.note", f"alarm:{e.id}", text=note["text"])
    await session.commit()
    return _out(e, site, dev)
