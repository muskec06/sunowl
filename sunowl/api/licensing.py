"""Installation licence state for the UI banner (all users) and details (admins). Installing is CLI-only (D-085)."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.license import LicenseReadOnly, check_writable, license_status

router = APIRouter(prefix="/license", tags=["license"])


class LicenseDetails(BaseModel):
    id: str
    licensee: str
    max_mwp: float
    issued_at: date
    expires_at: date


class LicenseOut(BaseModel):
    state: str  # unenforced | valid | grace | readonly
    writes_allowed: bool
    problems: list[str]
    warnings: list[str]
    grace_until: datetime | None
    days_left: int | None
    # admins only:
    usage_mwp: float | None = None
    license: LicenseDetails | None = None
    error: str | None = None


@router.get("/status", response_model=LicenseOut)
async def status(user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)) -> LicenseOut:
    st = await license_status(session)
    await session.commit()  # first_seen / over_since
    out = LicenseOut(
        state=st.state.value,
        writes_allowed=st.writes_allowed,
        problems=st.problems,
        warnings=st.warnings,
        grace_until=st.grace_until,
        days_left=st.days_left,
    )
    if user.role >= Role.ADMIN:
        lic = st.license
        out.usage_mwp = round(st.usage_mwp, 3)
        out.error = st.error
        if lic:
            out.license = LicenseDetails(
                id=lic.id,
                licensee=lic.licensee,
                max_mwp=lic.max_mwp,
                issued_at=lic.issued_at,
                expires_at=lic.expires_at,
            )
    return out


async def writable(session: AsyncSession = Depends(get_session)) -> None:
    """Route dependency: 403 while the licence is read-only (curtailment automation, prices, config writes)."""
    try:
        await check_writable(session)
    except LicenseReadOnly as e:
        raise HTTPException(403, str(e)) from None
