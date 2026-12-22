"""Holidays of the org, used by calendar rules with ``holidays: skip | only`` (ek/14). Writes are admin + audited."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user, require_role
from sunowl.api.deps import get_session
from sunowl.api.licensing import writable
from sunowl.api.security import Role
from sunowl.db.audit import audit
from sunowl.db.holidays import holiday_names, store_holidays
from sunowl.db.schema import OrgRow

router = APIRouter(prefix="/holidays", tags=["curtail"])
admin_only = require_role(Role.ADMIN)
MAX_DAYS = 1000


class Holiday(BaseModel):
    day: date
    name: str = Field(default="", max_length=64)


class HolidaysIn(BaseModel):
    days: list[Holiday] = Field(min_length=1, max_length=366)


def _out(org: OrgRow | None) -> list[Holiday]:
    return [Holiday(day=d, name=n) for d, n in holiday_names(org).items()]


async def _locked(session: AsyncSession, org_id: str) -> OrgRow:
    """Row lock: settings are changed read-modify-write."""
    org = await session.get(OrgRow, org_id, with_for_update=True, populate_existing=True)
    if org is None:
        raise HTTPException(404, "kuruluş bulunamadı")
    return org


@router.get("")
async def list_holidays(
    user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[Holiday]:
    return _out(await session.get(OrgRow, user.org_id))


@router.post("", dependencies=[Depends(writable)])
async def add_holidays(
    body: HolidaysIn, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> list[Holiday]:
    """Add days; a day already in the list only gets the new name (if one is given)."""
    org = await _locked(session, user.org_id)
    names = holiday_names(org)
    before = dict(names)
    for h in body.days:
        names[h.day] = h.name.strip() or names.get(h.day, "")
    if len(names) > MAX_DAYS:
        raise HTTPException(422, f"en fazla {MAX_DAYS} tatil günü")
    if names != before:
        store_holidays(org, names)
        changed = [d.isoformat() for d in sorted(names) if before.get(d) != names[d]]
        audit(session, org.id, user.email, "org.holidays_added", f"org:{org.id}", days=", ".join(changed))
        await session.commit()
    return _out(org)


@router.delete("/{day}", dependencies=[Depends(writable)])
async def remove_holiday(
    day: date, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> list[Holiday]:
    org = await _locked(session, user.org_id)
    names = holiday_names(org)
    if day not in names:
        raise HTTPException(404, "bu gün listede yok")
    name = names.pop(day)
    store_holidays(org, names)
    audit(session, org.id, user.email, "org.holiday_removed", f"org:{org.id}", days=day.isoformat(), name=name)
    await session.commit()
    return _out(org)
