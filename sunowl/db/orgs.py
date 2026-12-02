"""Org (tenant) administration: status, plan limits and usage.

Orgs are created and limited by the platform operator (CLI on the server, D-080); there is no cross-org role in the
web API. Limits are checked where things are added: config sync (sites, devices) and user creation (users).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.db.audit import audit
from sunowl.db.schema import DeviceRow, GatewayRow, OrgRow, SiteRow, UserRow

ORG_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


class OrgLimitError(ValueError):
    """An org would exceed one of its plan limits."""


@dataclass(frozen=True)
class Usage:
    sites: int
    devices: int
    users: int


async def usage(session: AsyncSession, org_id: str) -> Usage:
    sites = await session.scalar(
        select(func.count()).select_from(SiteRow).where(SiteRow.org_id == org_id, SiteRow.active)
    )
    devices = await session.scalar(
        select(func.count())
        .select_from(DeviceRow)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .join(SiteRow, SiteRow.id == GatewayRow.site_id)
        .where(DeviceRow.org_id == org_id, DeviceRow.enabled, GatewayRow.active, SiteRow.active)
    )
    users = await session.scalar(
        select(func.count()).select_from(UserRow).where(UserRow.org_id == org_id, UserRow.active)
    )
    return Usage(sites or 0, devices or 0, users or 0)


def limit_errors(org: OrgRow, u: Usage) -> list[str]:
    out: list[str] = []
    for what, used, cap in (
        ("saha", u.sites, org.max_sites),
        ("cihaz", u.devices, org.max_devices),
        ("kullanıcı", u.users, org.max_users),
    ):
        if cap is not None and used > cap:
            out.append(f"{what} sınırı aşıldı: {used} > {cap}")
    return out


async def check_limits(session: AsyncSession, org_id: str) -> Usage:
    """Raise OrgLimitError if the org's current (flushed) state exceeds a limit; the caller's transaction rolls back."""
    org = await session.get(OrgRow, org_id)
    u = await usage(session, org_id)
    if org is not None and (errs := limit_errors(org, u)):
        raise OrgLimitError(f"org {org_id}: " + "; ".join(errs))
    return u


async def create_org(session: AsyncSession, org_id: str, name: str = "", actor: str = "cli") -> OrgRow:
    if not ORG_ID.match(org_id):
        raise ValueError(f"geçersiz org kimliği: {org_id!r} (küçük harf, rakam, - _; en fazla 32)")
    if await session.get(OrgRow, org_id) is not None:
        raise ValueError(f"org zaten var: {org_id}")
    org = OrgRow(id=org_id, name=name or org_id)
    session.add(org)
    await session.flush()
    audit(session, org_id, actor, "org.created", f"org:{org_id}", name=org.name)
    return org


async def get_org(session: AsyncSession, org_id: str) -> OrgRow:
    org = await session.get(OrgRow, org_id)
    if org is None:
        raise ValueError(f"org yok: {org_id}")
    return org


async def set_limits(
    session: AsyncSession,
    org_id: str,
    *,
    max_sites: int | None,
    max_devices: int | None,
    max_users: int | None,
    actor: str = "cli",
) -> OrgRow:
    """Set limits (None = unlimited). Lowering below current usage is allowed (nothing is removed) but reported."""
    org = await get_org(session, org_id)
    for v in (max_sites, max_devices, max_users):
        if v is not None and v < 0:
            raise ValueError("sınır negatif olamaz")
    old = {"max_sites": org.max_sites, "max_devices": org.max_devices, "max_users": org.max_users}
    org.max_sites, org.max_devices, org.max_users = max_sites, max_devices, max_users
    audit(session, org_id, actor, "org.limits", f"org:{org_id}", old=old,
          new={"max_sites": max_sites, "max_devices": max_devices, "max_users": max_users})  # fmt: skip
    return org


async def set_active(session: AsyncSession, org_id: str, active: bool, actor: str = "cli") -> OrgRow:
    org = await get_org(session, org_id)
    org.active = active
    audit(session, org_id, actor, "org.resumed" if active else "org.suspended", f"org:{org_id}")
    return org


async def list_orgs(session: AsyncSession) -> list[tuple[OrgRow, Usage]]:
    orgs = list(await session.scalars(select(OrgRow).order_by(OrgRow.id)))
    return [(o, await usage(session, o.id)) for o in orgs]
