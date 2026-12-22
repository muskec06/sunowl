"""Two-factor authentication management for the signed-in user (TOTP + backup codes), D-081.

setup -> (scan QR / type secret) -> enable with a first code -> backup codes shown once.
Admins can reset another user's 2FA in their org (lost phone): POST /users/{id}/2fa/reset.
"""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api import totp
from sunowl.api.auth import (
    LOCKED_MSG,
    CurrentUser,
    check_password,
    check_second_factor,
    count_failure,
    current_user,
    locked,
)
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.audit import audit
from sunowl.db.schema import OrgRow, UserRow

router = APIRouter(prefix="/auth/2fa", tags=["auth"])


class SetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=16)


class DisableIn(CodeIn):
    password: str


class BackupOut(BaseModel):
    backup_codes: list[str]  # shown once; only hashes are stored


async def _row(session: AsyncSession, user: CurrentUser) -> UserRow:
    row = await session.get(UserRow, user.id)
    assert row is not None  # current_user checked it
    return row


def _new_backup(row: UserRow) -> list[str]:
    codes = totp.new_backup_codes()
    row.totp_backup = [totp.hash_backup(c) for c in codes]
    return codes


def _check(row: UserRow, code: str) -> str:
    how = check_second_factor(row, code)
    if how is None:
        raise HTTPException(403, LOCKED_MSG if locked(row) else "doğrulama kodu hatalı")
    return how


@router.post("/setup")
async def setup(user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)) -> SetupOut:
    """Start (or restart) enrolment: a new secret, not active until /enable confirms a code from it."""
    row = await _row(session, user)
    if row.totp_enabled:
        raise HTTPException(409, "iki adımlı doğrulama zaten açık")
    secret = totp.new_secret()
    row.totp_secret, row.totp_last_step, row.mfa_failures, row.mfa_locked_until = secret, None, 0, None
    await session.commit()
    return SetupOut(secret=secret, otpauth_uri=totp.otpauth_uri(secret, row.email))


@router.post("/enable")
async def enable(
    body: CodeIn,
    request: Request,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> BackupOut:
    row = await _row(session, user)
    if row.totp_enabled:
        raise HTTPException(409, "iki adımlı doğrulama zaten açık")
    if not row.totp_secret:
        raise HTTPException(409, "önce kurulum başlatın")
    if locked(row):
        raise HTTPException(403, LOCKED_MSG)
    step = totp.verify(row.totp_secret, body.code, row.totp_last_step)
    if step is None:
        count_failure(row, datetime.now(UTC))
        await session.commit()
        raise HTTPException(403, "doğrulama kodu hatalı")  # not 401: clients would refresh and send it again
    row.totp_enabled, row.totp_last_step, row.mfa_failures = True, step, 0
    codes = _new_backup(row)
    ip = request.client.host if request.client else None
    audit(session, row.org_id, row.email, "auth.2fa_enabled", f"user:{row.id}", ip=ip)
    await session.commit()
    return BackupOut(backup_codes=codes)


@router.post("/backup-codes")
async def regenerate_backup(
    body: CodeIn, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> BackupOut:
    """New backup codes (old ones stop working); needs a current code."""
    row = await _row(session, user)
    if not row.totp_enabled:
        raise HTTPException(409, "iki adımlı doğrulama kapalı")
    try:
        _check(row, body.code)
    finally:
        await session.commit()  # failure counters
    codes = _new_backup(row)
    audit(session, row.org_id, row.email, "auth.2fa_backup_regenerated", f"user:{row.id}")
    await session.commit()
    return BackupOut(backup_codes=codes)


@router.post("/disable", status_code=204)
async def disable(
    body: DisableIn,
    request: Request,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    row = await _row(session, user)
    if not row.totp_enabled:
        raise HTTPException(409, "iki adımlı doğrulama kapalı")
    org = await session.get(OrgRow, row.org_id)
    if org is not None and org.require_2fa and user.role >= Role.OPERATOR:
        raise HTTPException(409, "kuruluşunuz bu rol için iki adımlı doğrulamayı zorunlu tutuyor")
    check_password(request, row, body.password)
    try:
        _check(row, body.code)
    finally:
        await session.commit()
    clear(row)
    audit(session, row.org_id, row.email, "auth.2fa_disabled", f"user:{row.id}")
    await session.commit()


def clear(row: UserRow) -> None:
    row.totp_enabled, row.totp_secret, row.totp_last_step, row.totp_backup = False, None, None, []
    row.mfa_failures, row.mfa_locked_until = 0, None
