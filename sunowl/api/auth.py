"""Login/refresh/logout/me endpoints and the current-user / role dependencies.

Tokens travel in httpOnly cookies (web) or an ``Authorization: Bearer`` header (scripts).
Every query must be scoped by ``user.org_id``; resources of another org answer 404.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api import totp
from sunowl.api.deps import get_session
from sunowl.api.security import (
    REFRESH_TTL,
    Role,
    TokenType,
    create_token,
    decode_token,
    hash_password,
    verify_password,
)
from sunowl.api.settings import Settings
from sunowl.api.throttle import Throttle
from sunowl.db.audit import audit
from sunowl.db.schema import OrgRow, RevokedSessionRow, UserRow

ACCESS_COOKIE = "sunowl_access"
REFRESH_COOKIE = "sunowl_refresh"
TOO_MANY = "çok fazla hatalı deneme; 15 dakika sonra yeniden deneyin"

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
    active: bool = True
    totp_enabled: bool = False
    mfa_setup_required: bool = False  # org requires 2FA for this role and it is not set up: only /auth/* works
    password_change_required: bool = False  # signed in with a temporary password: only /auth/* works


class MfaChallenge(BaseModel):
    mfa_required: bool = True
    mfa_token: str  # short-lived; POST /auth/login/2fa with a TOTP or backup code


class MfaLoginIn(BaseModel):
    mfa_token: str
    code: str = Field(min_length=6, max_length=16)


def _settings(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


def client_ip(request: Request) -> str | None:
    """The caller's address; behind a proxy uvicorn takes it from X-Forwarded-For (FORWARDED_ALLOW_IPS)."""
    return request.client.host if request.client else None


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
    if user.must_change_password and not request.url.path.startswith(SETUP_ALLOWED):
        raise HTTPException(403, "önce geçici şifrenizi değiştirin")
    return CurrentUser(user.id, user.org_id, Role.parse(user.role), user.email)


SETUP_ALLOWED = ("/auth/",)  # while 2FA setup or a password change is pending (me, 2fa/setup, password, logout)


async def valid_user(session: AsyncSession, claims: dict[str, Any]) -> UserRow | None:
    """The token's user if it still exists, is active, belongs to the token's org and that org is not suspended."""
    try:
        user = await session.get(UserRow, int(claims["sub"]))
    except (KeyError, TypeError, ValueError):
        return None
    if user is None or not user.active or user.org_id != claims.get("org"):
        return None
    if claims.get("ep", 0) != user.session_epoch:  # password changed or reset since
        return None
    if await session.get(RevokedSessionRow, str(claims.get("sid", ""))) is not None:  # signed out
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


def set_cookies(response: Response, settings: Settings, user: UserRow, sid: str | None = None) -> None:
    """``sid``: keep the running session's id (refresh); None starts a new one."""
    secure = not settings.loopback
    sid = sid or secrets.token_hex(16)

    def token(kind: TokenType) -> str:
        return create_token(
            settings.jwt_secret, user.id, user.org_id, user.role, kind, epoch=user.session_epoch, sid=sid
        )

    access, refresh = token("access"), token("refresh")
    response.set_cookie(ACCESS_COOKIE, access, httponly=True, samesite="lax", secure=secure, max_age=15 * 60)
    response.set_cookie(
        # path "/": browsers call /api/auth/refresh (the proxy strips /api), so "/auth" would never be sent (D-102)
        REFRESH_COOKIE,
        refresh,
        httponly=True,
        samesite="strict",
        secure=secure,
        path="/",
        max_age=7 * 86400,
    )


def _out(u: UserRow, setup_required: bool = False) -> UserOut:
    return UserOut(id=u.id, org_id=u.org_id, email=u.email, name=u.name, role=u.role, totp_enabled=u.totp_enabled,
                   mfa_setup_required=setup_required, password_change_required=u.must_change_password)  # fmt: skip


@router.post("/login")
async def login(
    body: LoginIn, request: Request, response: Response, session: AsyncSession = Depends(get_session)
) -> UserOut | MfaChallenge:
    email = body.email.strip().lower()
    user = await session.scalar(select(UserRow).where(UserRow.email == email))
    ip = client_ip(request)
    throttle: Throttle = request.app.state.throttle
    if not throttle.attempt(email, ip):  # answered without checking the password, whoever asks
        if user is not None and throttle.first_refusal(email, ip):
            audit(session, user.org_id, user.email, "auth.login_blocked", f"user:{user.id}", ip=ip)
            await session.commit()
        raise HTTPException(429, TOO_MANY)
    ok = verify_password(user.password_hash if user else None, body.password)
    if user is None or not user.active or not ok:
        if user is not None:  # unknown e-mails have no org to log under
            audit(session, user.org_id, user.email, "auth.login_failed", f"user:{user.id}", ip=ip)
            await session.commit()
        raise HTTPException(401, "e-posta veya şifre hatalı")
    throttle.success(email, ip)
    if not await org_active(session, user.org_id):
        audit(session, user.org_id, user.email, "auth.login_failed", f"user:{user.id}", ip=ip, reason="org_suspended")
        await session.commit()
        raise HTTPException(403, "kuruluş hesabı askıda")
    if user.totp_enabled:  # password ok; the session starts only after the second factor
        settings = _settings(request)
        response.status_code = 202
        return MfaChallenge(
            mfa_token=create_token(
                settings.jwt_secret, user.id, user.org_id, user.role, "mfa", epoch=user.session_epoch
            )
        )
    audit(session, user.org_id, user.email, "auth.login", f"user:{user.id}", ip=ip)
    await session.commit()
    set_cookies(response, _settings(request), user)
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
    set_cookies(response, _settings(request), user)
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
        count_failure(user, now)
        return None
    user.mfa_failures, user.mfa_locked_until = 0, None
    return how


def count_failure(user: UserRow, now: datetime) -> None:
    user.mfa_failures += 1
    if user.mfa_failures >= MAX_MFA_FAILURES:
        user.mfa_locked_until, user.mfa_failures = now + MFA_LOCK, 0


@router.post("/refresh")
async def refresh(request: Request, response: Response, session: AsyncSession = Depends(get_session)) -> UserOut:
    token = request.cookies.get(REFRESH_COOKIE)
    data = decode_token(_settings(request).jwt_secret, token, "refresh") if token else None
    user = await valid_user(session, data) if data else None
    if user is None or data is None:
        raise HTTPException(401, "oturum yenilenemedi")
    set_cookies(response, _settings(request), user, sid=data.get("sid"))
    return _out(user, await needs_2fa_setup(session, user))


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response, session: AsyncSession = Depends(get_session)) -> None:
    """End this session on the server too: a copied token stops working. Other devices stay signed in."""
    secret = _settings(request).jwt_secret
    access, refresh = _token_from(request), request.cookies.get(REFRESH_COOKIE)
    data = (decode_token(secret, refresh, "refresh") if refresh else None) or (
        decode_token(secret, access, "access") if access else None
    )
    if data is not None and data.get("sid"):
        now = datetime.now(UTC)
        await session.execute(delete(RevokedSessionRow).where(RevokedSessionRow.expires_at < now))
        await session.execute(
            insert(RevokedSessionRow)
            .values(sid=str(data["sid"]), expires_at=now + REFRESH_TTL)
            .on_conflict_do_nothing()
        )
        await session.commit()
    response.delete_cookie(ACCESS_COOKIE)
    response.delete_cookie(REFRESH_COOKIE)


class PasswordIn(BaseModel):
    current: str
    new: str = Field(max_length=200)


@router.post("/password")
async def change_password(
    body: PasswordIn,
    request: Request,
    response: Response,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    """Change one's own password; every other session of the user ends, this one continues with new cookies."""
    row = await session.get(UserRow, user.id)
    assert row is not None  # current_user checked it
    check_password(request, row, body.current)
    if body.new == body.current:
        raise HTTPException(422, "yeni şifre eskisinden farklı olmalı")
    try:
        row.password_hash = hash_password(body.new)
    except ValueError as e:
        raise HTTPException(422, str(e)) from None
    row.must_change_password = False
    row.session_epoch += 1
    audit(session, row.org_id, row.email, "auth.password_changed", f"user:{row.id}", ip=client_ip(request))
    await session.commit()
    set_cookies(response, _settings(request), row)
    return _out(row, await needs_2fa_setup(session, row))


def check_password(request: Request, row: UserRow, password: str) -> None:
    """Re-check the signed-in user's password, with the same attempt limit as the login."""
    throttle: Throttle = request.app.state.throttle
    key, ip = f"session:{row.id}", client_ip(request)
    if not throttle.attempt(key, ip):
        raise HTTPException(429, TOO_MANY)
    if not verify_password(row.password_hash, password):
        raise HTTPException(403, "şifre hatalı")  # not 401: the session itself is fine
    throttle.success(key, ip)


@router.get("/me")
async def me(user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)) -> UserOut:
    row = await session.get(UserRow, user.id)
    assert row is not None
    return _out(row, await needs_2fa_setup(session, row))
