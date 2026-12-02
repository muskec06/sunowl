"""Time-based one-time passwords (RFC 6238, HMAC-SHA1, 6 digits, 30 s) and single-use backup codes.

No third-party dependency: the algorithm is a few lines over hmac. A code is accepted for the current step +-1
(clock drift) and only for a step later than the last accepted one (no replay).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote, urlencode

STEP_S = 30
DIGITS = 6
WINDOW = 1  # accepted steps either side of now
ISSUER = "SunOwl"
BACKUP_COUNT = 10
_BACKUP_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no 0/o, 1/l/i


def new_secret() -> str:
    """160-bit secret, base32 without padding (what authenticator apps expect)."""
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")


def _key(secret: str) -> bytes:
    s = secret.strip().replace(" ", "").upper()
    return base64.b32decode(s + "=" * (-len(s) % 8))


def code_at(secret: str, step: int) -> str:
    mac = hmac.new(_key(secret), struct.pack(">Q", step), hashlib.sha1).digest()
    off = mac[-1] & 0x0F
    n = (struct.unpack(">I", mac[off : off + 4])[0] & 0x7FFFFFFF) % 10**DIGITS
    return f"{n:0{DIGITS}d}"


def step_of(t: float) -> int:
    return int(t // STEP_S)


def verify(secret: str, code: str, last_step: int | None = None, now: float | None = None) -> int | None:
    """The matched step if ``code`` is valid now and newer than ``last_step``; else None."""
    code = code.strip().replace(" ", "")
    if len(code) != DIGITS or not code.isdigit():
        return None
    now_step = step_of(time.time() if now is None else now)
    for step in range(now_step - WINDOW, now_step + WINDOW + 1):
        if (last_step is None or step > last_step) and hmac.compare_digest(code_at(secret, step), code):
            return step
    return None


def otpauth_uri(secret: str, account: str, issuer: str = ISSUER) -> str:
    label = quote(f"{issuer}:{account}")
    q = urlencode({"secret": secret, "issuer": issuer, "algorithm": "SHA1", "digits": DIGITS, "period": STEP_S})
    return f"otpauth://totp/{label}?{q}"


def new_backup_codes(n: int = BACKUP_COUNT) -> list[str]:
    """Readable single-use codes, ``xxxxx-xxxxx`` (~49 bits each)."""
    out: list[str] = []
    for _ in range(n):
        raw = "".join(secrets.choice(_BACKUP_ALPHABET) for _ in range(10))
        out.append(f"{raw[:5]}-{raw[5:]}")
    return out


def hash_backup(code: str) -> str:
    """Backup codes are random (not user-chosen), so a plain SHA-256 is enough to store them."""
    norm = code.strip().lower().replace("-", "").replace(" ", "")
    return hashlib.sha256(norm.encode()).hexdigest()


def use_backup(hashes: list[str], code: str) -> list[str] | None:
    """Remaining hashes after consuming ``code``; None if it is not one of them."""
    h = hash_backup(code)
    for i, x in enumerate(hashes):
        if hmac.compare_digest(x, h):
            return hashes[:i] + hashes[i + 1 :]
    return None
