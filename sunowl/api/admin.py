"""User creation helper shared by the CLI (`sunowl user add`) and tests."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.security import Role, hash_password
from sunowl.db.audit import audit
from sunowl.db.orgs import check_limits
from sunowl.db.schema import OrgRow, UserRow


async def add_user(
    session: AsyncSession,
    *,
    email: str,
    password: str,
    org_id: str,
    role: str = "viewer",
    name: str = "",
    actor: str = "cli",
) -> UserRow:
    """Create a user. The very first user of an org is always admin; a missing org is created."""
    r = Role.parse(role)
    email = email.strip().lower()
    if "@" not in email:
        raise ValueError(f"geçersiz e-posta: {email}")
    if await session.scalar(select(UserRow.id).where(UserRow.email == email)):
        raise ValueError(f"kullanıcı zaten var: {email}")
    org = await session.get(OrgRow, org_id)
    if org is None:
        session.add(OrgRow(id=org_id, name=org_id))
        await session.flush()
    elif not org.active:
        raise ValueError(f"org askıda: {org_id}")
    first = not await session.scalar(select(func.count()).select_from(UserRow).where(UserRow.org_id == org_id))
    user = UserRow(
        org_id=org_id,
        email=email,
        name=name,
        role=(Role.ADMIN if first else r).name.lower(),
        password_hash=hash_password(password),
    )
    session.add(user)
    await session.flush()
    await check_limits(session, org_id)
    audit(session, org_id, actor, "user.created", f"user:{user.id}", email=email, role=user.role)
    return user
