"""Login/refresh/logout/me endpoints and the current-user / role dependencies.

Tokens travel in httpOnly cookies (web) or an ``Authorization: Bearer`` header (scripts).
Every query must be scoped by ``user.org_id``; resources of another org answer 404.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.deps import get_session
from sunowl.api.security import Role, create_token, decode_token, verify_password
from sunowl.api.settings import Settings
from sunowl.db.audit import audit
from sunowl.db.schema import OrgRow, UserRow

ACCESS_COOKIE = "sunowl_access"
REFRESH_COOKIE = "sunowl_refresh"

router = APIRouter(prefix="/auth", tags=["auth"])


@dataclass(frozen=True)
class CurrentUser:
    id: int
    org_id: str
    role: Role
    email: str


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    org_id: str
    email: str
    name: str
    role: str


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


def _token_from(request: Request) -> str | None:
    h = request.headers.get("authorization", "")
    if h.lower().startswith("bearer "):
        return h[7:].strip()
    return request.cookies.get(ACCESS_COOKIE)


async def current_user(request: Request, session: AsyncSession = Depends(get_session)) -> CurrentUser:
    token = _token_from(request)
    data = decode_token(_settings(request).jwt_secret, token, "access") if token else None
    if data is None:
        raise HTTPException(401, "oturum gerekli")
    user = await valid_user(session, data)
    if user is None:
        raise HTTPException(401, "oturum geçersiz")
    return CurrentUser(user.id, user.org_id, Role.parse(user.role), user.email)


async def valid_user(session: AsyncSession, claims: dict[str, Any]) -> UserRow | None:
    """The token's user if it still exists, is active, belongs to the token's org and that org is not suspended."""
    try:
        user = await session.get(UserRow, int(claims["sub"]))
    except (KeyError, TypeError, ValueError):
        return None
    if user is None or not user.active or user.org_id != claims.get("org"):
        return None
    return user if await org_active(session, user.org_id) else None


async def org_active(session: AsyncSession, org_id: str) -> bool:
    org = await session.get(OrgRow, org_id)
    return org is not None and org.active


def require_role(minimum: Role):  # type: ignore[no-untyped-def]  # returns a FastAPI dependency
    async def dep(user: CurrentUser = Depends(current_user)) -> CurrentUser:
        if user.role < minimum:
            raise HTTPException(403, "yetki yetersiz")
        return user

    return dep


def _set_cookies(response: Response, settings: Settings, user: UserRow) -> None:
    secure = not settings.host.startswith("127.") and settings.host != "localhost"
    access = create_token(settings.jwt_secret, user.id, user.org_id, user.role, "access")
    refresh = create_token(settings.jwt_secret, user.id, user.org_id, user.role, "refresh")
    response.set_cookie(ACCESS_COOKIE, access, httponly=True, samesite="lax", secure=secure, max_age=15 * 60)
    response.set_cookie(
        REFRESH_COOKIE, refresh, httponly=True, samesite="strict", secure=secure, path="/auth", max_age=7 * 86400
    )


def _out(u: UserRow) -> UserOut:
    return UserOut(id=u.id, org_id=u.org_id, email=u.email, name=u.name, role=u.role)


@router.post("/login")
async def login(
    body: LoginIn, request: Request, response: Response, session: AsyncSession = Depends(get_session)
) -> UserOut:
    user = await session.scalar(select(UserRow).where(UserRow.email == body.email.strip().lower()))
    ip = request.client.host if request.client else None
    if user is None or not user.active or not verify_password(user.password_hash, body.password):
        if user is not None:  # unknown e-mails have no org to log under
            audit(session, user.org_id, user.email, "auth.login_failed", f"user:{user.id}", ip=ip)
            await session.commit()
        raise HTTPException(401, "e-posta veya şifre hatalı")
    if not await org_active(session, user.org_id):
        audit(session, user.org_id, user.email, "auth.login_failed", f"user:{user.id}", ip=ip, reason="org_suspended")
        await session.commit()
        raise HTTPException(403, "kuruluş hesabı askıda")
    audit(session, user.org_id, user.email, "auth.login", f"user:{user.id}", ip=ip)
    await session.commit()
    _set_cookies(response, _settings(request), user)
    return _out(user)


@router.post("/refresh")
async def refresh(request: Request, response: Response, session: AsyncSession = Depends(get_session)) -> UserOut:
    token = request.cookies.get(REFRESH_COOKIE)
    data = decode_token(_settings(request).jwt_secret, token, "refresh") if token else None
    user = await valid_user(session, data) if data else None
    if user is None:
        raise HTTPException(401, "oturum yenilenemedi")
    _set_cookies(response, _settings(request), user)
    return _out(user)


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE)
    response.delete_cookie(REFRESH_COOKIE, path="/auth")


@router.get("/me")
async def me(user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)) -> UserOut:
    row = await session.get(UserRow, user.id)
    assert row is not None
    return _out(row)
