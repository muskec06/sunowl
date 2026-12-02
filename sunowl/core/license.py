"""Signed installation licence (D-085): installed PV capacity (MWp) + expiry, verified offline with Ed25519.

Text form: ``SUNOWL1.<base64url(payload JSON)>.<base64url(signature)>``. The vendor signs with a private key kept
outside the product (``sunowl license keygen`` / ``issue``); servers trust only the public keys packaged in
``license_keys.txt``, so a customer cannot mint their own licence. With no packaged key the check is off
(development builds).

Policy (user decision, 2026-12-02): expired, missing/invalid or over capacity -> 14 days of warnings, then
read-only: monitoring and data collection continue, writes to devices (except releasing limits), curtailment
automation and configuration growth stop.
"""

from __future__ import annotations

import base64
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

PREFIX = "SUNOWL1"
GRACE = timedelta(days=14)
EXPIRY_WARNING = timedelta(days=30)
KEYS_FILE = Path(__file__).with_name("license_keys.txt")


class LicenseError(ValueError):
    pass


@dataclass(frozen=True)
class LicenseData:
    id: str
    licensee: str
    max_mwp: float
    issued_at: date
    expires_at: date  # last valid day (inclusive)
    note: str = ""

    def payload(self) -> bytes:
        d = asdict(self) | {"issued_at": self.issued_at.isoformat(), "expires_at": self.expires_at.isoformat()}
        return json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def keygen() -> tuple[bytes, str]:
    """(private key PEM, public key base64url line for license_keys.txt)."""
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return pem, public_line(key.public_key())


def public_line(pub: Ed25519PublicKey) -> str:
    return _b64(pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def load_private(pem: bytes) -> Ed25519PrivateKey:
    key = serialization.load_pem_private_key(pem, password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise LicenseError("Ed25519 özel anahtarı değil")
    return key


def sign(data: LicenseData, key: Ed25519PrivateKey) -> str:
    body = data.payload()
    return f"{PREFIX}.{_b64(body)}.{_b64(key.sign(body))}"


def trusted_keys() -> list[Ed25519PublicKey]:
    if not KEYS_FILE.exists():
        return []
    out: list[Ed25519PublicKey] = []
    for line in KEYS_FILE.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            out.append(Ed25519PublicKey.from_public_bytes(_unb64(line)))
    return out


def parse(text: str, keys: list[Ed25519PublicKey]) -> LicenseData:
    parts = text.strip().split(".")
    if len(parts) != 3 or parts[0] != PREFIX:
        raise LicenseError("lisans biçimi tanınmadı")
    try:
        body, sig = _unb64(parts[1]), _unb64(parts[2])
    except ValueError:
        raise LicenseError("lisans biçimi bozuk") from None
    for k in keys:
        try:
            k.verify(sig, body)
            break
        except InvalidSignature:
            continue
    else:
        raise LicenseError("lisans imzası geçersiz")
    try:
        d = json.loads(body)
        return LicenseData(
            id=str(d["id"]),
            licensee=str(d["licensee"]),
            max_mwp=float(d["max_mwp"]),
            issued_at=date.fromisoformat(d["issued_at"]),
            expires_at=date.fromisoformat(d["expires_at"]),
            note=str(d.get("note", "")),
        )
    except (KeyError, ValueError, TypeError) as e:
        raise LicenseError(f"lisans içeriği bozuk: {e}") from None


class State(StrEnum):
    UNENFORCED = "unenforced"  # no vendor key packaged (development build)
    VALID = "valid"
    GRACE = "grace"  # a problem, writes still allowed until grace_until
    READONLY = "readonly"


@dataclass
class Status:
    state: State
    problems: list[str] = field(default_factory=list[str])  # codes: missing, invalid, expired, over_capacity
    warnings: list[str] = field(default_factory=list[str])  # codes: expiring
    grace_until: datetime | None = None
    license: LicenseData | None = None
    usage_mwp: float = 0.0
    error: str | None = None

    @property
    def writes_allowed(self) -> bool:
        return self.state is not State.READONLY

    @property
    def days_left(self) -> int | None:
        if self.license is None:
            return None
        return (self.license.expires_at - datetime.now(UTC).date()).days


def _end_of(d: date) -> datetime:
    return datetime.combine(d + timedelta(days=1), datetime.min.time(), UTC)


def evaluate(
    lic: LicenseData | None,
    *,
    usage_mwp: float,
    now: datetime,
    first_seen: datetime,
    over_since: datetime | None,
    enforced: bool = True,
    error: str | None = None,
) -> Status:
    """Pure licence decision; ``over_since`` is when usage first exceeded the licensed capacity (persisted)."""
    st = Status(State.VALID, license=lic, usage_mwp=usage_mwp, error=error)
    if not enforced:
        st.state = State.UNENFORCED
        return st
    starts: list[datetime] = []
    if lic is None:
        st.problems.append("invalid" if error else "missing")
        starts.append(first_seen)
    else:
        end = _end_of(lic.expires_at)
        if now >= end:
            st.problems.append("expired")
            starts.append(end)
        elif end - now <= EXPIRY_WARNING:
            st.warnings.append("expiring")
        if usage_mwp > lic.max_mwp + 1e-9:
            st.problems.append("over_capacity")
            starts.append(over_since or now)
    if starts:
        st.grace_until = min(starts) + GRACE
        st.state = State.GRACE if now < st.grace_until else State.READONLY
    return st
