"""User administration within the caller's org (admin only)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.admin import add_user, reset_password
from sunowl.api.auth import CurrentUser, UserOut, current_user, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role, temporary_password
from sunowl.db.audit import audit
from sunowl.db.orgs import OrgLimitError, check_limits
from sunowl.db.schema import UserRow

router = APIRouter(prefix="/users", tags=["users"])
admin_only = require_role(Role.ADMIN)


class RoleIn(BaseModel):
    role: str


class UserIn(BaseModel):
    email: str = Field(max_length=254)
    password: str | None = None  # None: a temporary password is generated and returned once
    role: str = "viewer"
    name: str = ""


class UserCreatedOut(UserOut):
    temporary_password: str | None = None


class ActiveIn(BaseModel):
    active: bool


def _out(u: UserRow) -> UserOut:
    return UserOut(id=u.id, org_id=u.org_id, email=u.email, name=u.name, role=u.role, totp_enabled=u.totp_enabled,
                   password_change_required=u.must_change_password, active=u.active)  # fmt: skip


async def _get_in_org(session: AsyncSession, user_id: int, org_id: str) -> UserRow:
    row = await session.get(UserRow, user_id)
    if row is None or row.org_id != org_id:  # other orgs' resources do not exist for the caller
        raise HTTPException(404, "kullanıcı bulunamadı")
    return row


@router.get("")
async def list_users(
    user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> list[UserOut]:
    rows = await session.scalars(select(UserRow).where(UserRow.org_id == user.org_id).order_by(UserRow.id))
    return [_out(r) for r in rows]


@router.get("/{user_id}")
async def get_user(
    user_id: int,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    row = await _get_in_org(session, user_id, user.org_id)
    if user.role < Role.ADMIN and row.id != user.id:
        raise HTTPException(403, "yetki yetersiz")
    return _out(row)


@router.put("/{user_id}/role")
async def set_role(
    user_id: int,
    body: RoleIn,
    user: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    try:
        role = Role.parse(body.role)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    row = await _get_in_org(session, user_id, user.org_id)
    if row.id == user.id:  # with the same rule for /active every org keeps an active admin
        raise HTTPException(409, "kendi rolünüzü değiştiremezsiniz")
    old = row.role
    row.role = role.name.lower()
    audit(
        session, user.org_id, user.email, "user.role_changed", f"user:{row.id}", email=row.email, old=old, new=row.role
    )
    await session.commit()
    return _out(row)


@router.post("", status_code=201)
async def create_user(
    body: UserIn, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> UserCreatedOut:
    """Create a user in the caller's org (the org's user limit applies)."""
    temp = temporary_password() if body.password is None else None
    try:
        row = await add_user(
            session, email=body.email, password=temp or body.password or "", org_id=user.org_id, role=body.role,
            name=body.name, actor=user.email, temporary=temp is not None,
        )  # fmt: skip
    except OrgLimitError as e:
        raise HTTPException(409, str(e)) from None
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    await session.commit()
    return UserCreatedOut(**_out(row).model_dump(), temporary_password=temp)


@router.put("/{user_id}/active")
async def set_active(
    user_id: int,
    body: ActiveIn,
    user: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    row = await _get_in_org(session, user_id, user.org_id)
    if row.id == user.id and not body.active:
        raise HTTPException(409, "kendi hesabınızı devre dışı bırakamazsınız")
    row.active = body.active
    try:
        await session.flush()
        await check_limits(session, user.org_id)
    except OrgLimitError as e:
        await session.rollback()
        raise HTTPException(409, str(e)) from None
    audit(session, user.org_id, user.email, "user.activated" if body.active else "user.deactivated", f"user:{row.id}",
          email=row.email)  # fmt: skip
    await session.commit()
    return _out(row)


class TempPasswordOut(BaseModel):
    temporary_password: str  # shown once; only its hash is stored


@router.post("/{user_id}/password/reset")
async def reset_user_password(
    user_id: int, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> TempPasswordOut:
    """Temporary password for another user (forgotten password): their sessions end, they choose a new one at login."""
    row = await _get_in_org(session, user_id, user.org_id)
    if row.id == user.id:
        raise HTTPException(409, "kendi şifrenizi Ayarlar ekranından değiştirin")
    temp = reset_password(session, row, actor=user.email)
    await session.commit()
    return TempPasswordOut(temporary_password=temp)


@router.post("/{user_id}/2fa/reset")
async def reset_2fa(
    user_id: int, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> UserOut:
    """Turn off another user's 2FA (lost phone); they set it up again at next login if the org requires it."""
    from sunowl.api.mfa import clear

    row = await _get_in_org(session, user_id, user.org_id)
    if row.id == user.id:
        raise HTTPException(409, "kendi iki adımlı doğrulamanızı profil ekranından yönetin")
    clear(row)
    audit(session, user.org_id, user.email, "user.2fa_reset", f"user:{row.id}", email=row.email)
    await session.commit()
    return _out(row)
