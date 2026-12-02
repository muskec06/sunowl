"""Audit log: filtered list and CSV export (admin only). The table itself is append-only (migration 0006)."""

from __future__ import annotations

import csv
import io
import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.schema import AuditRow

router = APIRouter(tags=["audit"])
admin_only = require_role(Role.ADMIN)
LOCAL_TZ = ZoneInfo("Europe/Istanbul")
CSV_MAX = 100_000


class AuditOut(BaseModel):
    id: int
    ts: datetime
    actor: str
    action: str
    target: str | None
    data: dict[str, Any] | None


class AuditPage(BaseModel):
    items: list[AuditOut]
    next_before_id: int | None


class Filters:
    def __init__(
        self,
        actor: str | None = None,
        action: str | None = Query(None, description="exact action or prefix ending with '.' (e.g. 'command.')"),
        target: str | None = None,
        from_: datetime | None = Query(None, alias="from"),
        to: datetime | None = None,
    ) -> None:
        for t in (from_, to):
            if t is not None and t.tzinfo is None:
                raise HTTPException(422, "from/to saat dilimi içermeli")
        self.actor, self.action, self.target, self.from_, self.to = actor, action, target, from_, to

    def apply(self, q: Select[AuditRow], org_id: str) -> Select[AuditRow]:
        q = q.where(AuditRow.org_id == org_id)
        if self.actor:
            q = q.where(AuditRow.actor.ilike(f"%{self.actor.strip()}%"))
        if self.action:
            a = self.action.strip()
            q = q.where(AuditRow.action.startswith(a) if a.endswith(".") else AuditRow.action == a)
        if self.target:
            q = q.where(AuditRow.target == self.target.strip())
        if self.from_ is not None:
            q = q.where(AuditRow.ts >= self.from_)
        if self.to is not None:
            q = q.where(AuditRow.ts < self.to)
        return q


def _out(r: AuditRow) -> AuditOut:
    return AuditOut(id=r.id, ts=r.ts, actor=r.actor, action=r.action, target=r.target, data=r.data)


@router.get("/audit", response_model=AuditPage)
async def list_audit(
    f: Filters = Depends(),
    limit: int = Query(100, ge=1, le=500),
    before_id: int | None = None,
    user: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> AuditPage:
    q = f.apply(select(AuditRow), user.org_id)
    if before_id is not None:
        q = q.where(AuditRow.id < before_id)
    rows = list(await session.scalars(q.order_by(AuditRow.id.desc()).limit(limit + 1)))
    more = len(rows) > limit
    rows = rows[:limit]
    return AuditPage(items=[_out(r) for r in rows], next_before_id=rows[-1].id if more else None)


@router.get("/audit.csv")
async def audit_csv(
    f: Filters = Depends(), user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> StreamingResponse:
    """UTF-8 (BOM) CSV, oldest first; UTC and Europe/Istanbul timestamps (like the charts CSV, D-046)."""
    rows = (await session.scalars(f.apply(select(AuditRow), user.org_id).order_by(AuditRow.id).limit(CSV_MAX))).all()

    async def body() -> AsyncIterator[str]:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(["id", "ts_utc", "ts_local", "actor", "action", "target", "data"])
        yield "﻿" + buf.getvalue()
        for i in range(0, len(rows), 1000):
            buf.seek(0)
            buf.truncate()
            for r in rows[i : i + 1000]:
                w.writerow(
                    [
                        r.id,
                        r.ts.isoformat(),
                        r.ts.astimezone(LOCAL_TZ).strftime("%Y-%m-%d %H:%M:%S"),
                        r.actor,
                        r.action,
                        r.target or "",
                        json.dumps(r.data, ensure_ascii=False, sort_keys=True) if r.data else "",
                    ]
                )
            yield buf.getvalue()

    return StreamingResponse(
        body(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="sunowl_audit.csv"'},
    )
