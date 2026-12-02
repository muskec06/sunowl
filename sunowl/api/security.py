"""Password hashing (argon2) and JWT access/refresh tokens."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import IntEnum
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ACCESS_TTL = timedelta(minutes=15)
REFRESH_TTL = timedelta(days=7)
MFA_TTL = timedelta(minutes=5)  # password ok, second factor pending
ALGO = "HS256"

_hasher = PasswordHasher()


class Role(IntEnum):
    VIEWER = 1
    OPERATOR = 2
    ADMIN = 3

    @classmethod
    def parse(cls, name: str) -> Role:
        try:
            return cls[name.upper()]
        except KeyError:
            raise ValueError(f"bilinmeyen rol: {name} (viewer|operator|admin)") from None


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("şifre en az 8 karakter olmalı")
    return _hasher.hash(password)


def verify_password(hashed: str | None, password: str) -> bool:
    if not hashed:
        return False
    try:
        return _hasher.verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


TokenType = Literal["access", "refresh", "mfa"]


def create_token(
    secret: str, user_id: int, org_id: str, role: str, kind: TokenType, now: datetime | None = None
) -> str:
    now = now or datetime.now(UTC)
    ttl = {"access": ACCESS_TTL, "refresh": REFRESH_TTL, "mfa": MFA_TTL}[kind]
    payload = {"sub": str(user_id), "org": org_id, "role": role, "typ": kind, "iat": now, "exp": now + ttl}
    return jwt.encode(payload, secret, algorithm=ALGO)


def decode_token(secret: str, token: str, kind: TokenType) -> dict[str, Any] | None:
    try:
        data: dict[str, Any] = jwt.decode(token, secret, algorithms=[ALGO])
    except jwt.PyJWTError:
        return None
    return data if data.get("typ") == kind else None
