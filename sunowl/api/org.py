"""The caller's own org: status, plan limits and usage (admin). Orgs are managed by the platform operator via CLI."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.audit import audit
from sunowl.db.orgs import get_org, usage
from sunowl.db.schema import UserRow

router = APIRouter(prefix="/org", tags=["org"])
admin_only = require_role(Role.ADMIN)


class Limit(BaseModel):
    used: int
    max: int | None  # None = unlimited


class OrgOut(BaseModel):
    id: str
    name: str
    active: bool
    sites: Limit
    devices: Limit
    users: Limit
    require_2fa: bool


class SecurityIn(BaseModel):
    require_2fa: bool  # for operators and admins


@router.get("")
async def my_org(user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)) -> OrgOut:
    org = await get_org(session, user.org_id)
    u = await usage(session, user.org_id)
    return OrgOut(
        id=org.id,
        name=org.name,
        active=org.active,
        sites=Limit(used=u.sites, max=org.max_sites),
        devices=Limit(used=u.devices, max=org.max_devices),
        users=Limit(used=u.users, max=org.max_users),
        require_2fa=org.require_2fa,
    )


@router.put("/security")
async def set_security(
    body: SecurityIn, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> OrgOut:
    """Require 2FA for operators and admins; those without it can only reach the setup flow until they enable it."""
    if body.require_2fa:
        me = await session.get(UserRow, user.id)
        if me is None or not me.totp_enabled:
            raise HTTPException(409, "önce kendi hesabınızda iki adımlı doğrulamayı açın")
    org = await get_org(session, user.org_id)
    if org.require_2fa != body.require_2fa:
        org.require_2fa = body.require_2fa
        audit(session, org.id, user.email, "org.security", f"org:{org.id}", require_2fa=body.require_2fa)
        await session.commit()
    return await my_org(user, session)
