"""Login/refresh/logout/me endpoints and the current-user / role dependencies.

Tokens travel in httpOnly cookies (web) or an ``Authorization: Bearer`` header (scripts).
Every query must be scoped by ``user.org_id``; resources of another org answer 404.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api import totp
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
    totp_enabled: bool = False
    mfa_setup_required: bool = False  # org requires 2FA for this role and it is not set up: only /auth/* works


class MfaChallenge(BaseModel):
    mfa_required: bool = True
    mfa_token: str  # short-lived; POST /auth/login/2fa with a TOTP or backup code


class MfaLoginIn(BaseModel):
    mfa_token: str
    code: str = Field(min_length=6, max_length=16)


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
    if not request.url.path.startswith(SETUP_ALLOWED) and await needs_2fa_setup(session, user):
        raise HTTPException(403, "iki adımlı doğrulama kurulumu gerekli")
    return CurrentUser(user.id, user.org_id, Role.parse(user.role), user.email)


SETUP_ALLOWED = ("/auth/",)  # while 2FA setup is pending (me, 2fa/setup, 2fa/enable, logout)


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


async def needs_2fa_setup(session: AsyncSession, user: UserRow) -> bool:
    """The org requires 2FA for operators and admins and this one has not enabled it yet."""
    if user.totp_enabled or Role.parse(user.role) < Role.OPERATOR:
        return False
    org = await session.get(OrgRow, user.org_id)
    return org is not None and org.require_2fa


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


def _out(u: UserRow, setup_required: bool = False) -> UserOut:
    return UserOut(id=u.id, org_id=u.org_id, email=u.email, name=u.name, role=u.role, totp_enabled=u.totp_enabled,
                   mfa_setup_required=setup_required)  # fmt: skip


@router.post("/login")
async def login(
    body: LoginIn, request: Request, response: Response, session: AsyncSession = Depends(get_session)
) -> UserOut | MfaChallenge:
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
    if user.totp_enabled:  # password ok; the session starts only after the second factor
        settings = _settings(request)
        response.status_code = 202
        return MfaChallenge(mfa_token=create_token(settings.jwt_secret, user.id, user.org_id, user.role, "mfa"))
    audit(session, user.org_id, user.email, "auth.login", f"user:{user.id}", ip=ip)
    await session.commit()
    _set_cookies(response, _settings(request), user)
    return _out(user, await needs_2fa_setup(session, user))


@router.post("/login/2fa")
async def login_2fa(
    body: MfaLoginIn, request: Request, response: Response, session: AsyncSession = Depends(get_session)
) -> UserOut:
    data = decode_token(_settings(request).jwt_secret, body.mfa_token, "mfa")
    user = await valid_user(session, data) if data else None
    if user is None or not user.totp_enabled:
        raise HTTPException(401, "doğrulama süresi doldu, yeniden giriş yapın")
    ip = request.client.host if request.client else None
    how = check_second_factor(user, body.code)
    if how is None:
        audit(session, user.org_id, user.email, "auth.2fa_failed", f"user:{user.id}", ip=ip)
        await session.commit()
        raise HTTPException(401, "doğrulama kodu hatalı" if not locked(user) else LOCKED_MSG)
    audit(session, user.org_id, user.email, "auth.login", f"user:{user.id}", ip=ip, second_factor=how)
    await session.commit()
    _set_cookies(response, _settings(request), user)
    return _out(user)


MAX_MFA_FAILURES = 5
MFA_LOCK = timedelta(minutes=15)
LOCKED_MSG = "çok fazla hatalı kod; 15 dakika sonra yeniden deneyin"


def locked(user: UserRow, now: datetime | None = None) -> bool:
    return user.mfa_locked_until is not None and user.mfa_locked_until > (now or datetime.now(UTC))


def check_second_factor(user: UserRow, code: str, now: datetime | None = None) -> str | None:
    """'totp' or 'backup' and the user's counters updated; None on a wrong code (failures counted, lock after 5)."""
    now = now or datetime.now(UTC)
    if locked(user, now) or not user.totp_secret:
        return None
    how: str | None = None
    step = totp.verify(user.totp_secret, code, user.totp_last_step, now.timestamp())
    if step is not None:
        user.totp_last_step, how = step, "totp"
    elif (rest := totp.use_backup(list(user.totp_backup or []), code)) is not None:
        user.totp_backup, how = rest, "backup"
    if how is None:
        user.mfa_failures += 1
        if user.mfa_failures >= MAX_MFA_FAILURES:
            user.mfa_locked_until, user.mfa_failures = now + MFA_LOCK, 0
        return None
    user.mfa_failures, user.mfa_locked_until = 0, None
    return how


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
    return _out(row, await needs_2fa_setup(session, row))
