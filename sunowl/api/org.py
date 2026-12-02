"""The caller's own org: status, plan limits and usage (admin). Orgs are managed by the platform operator via CLI."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.orgs import get_org, usage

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
    )
