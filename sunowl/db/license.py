"""Licence state in the database (D-085): install the signed text, evaluate it against installed capacity."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.core import license as lic
from sunowl.db.audit import audit
from sunowl.db.schema import LicenseRow, SiteRow

READONLY_MSG = "lisans salt okuma modunda: cihaza yazma ve yapılandırma değişikliği kapalı (yalnız sınır kaldırma)"


async def usage_mwp(session: AsyncSession) -> float:
    """Installed DC capacity of all active sites (all orgs); AC nominal where DC is not recorded."""
    kw = await session.scalar(
        select(func.coalesce(func.sum(func.coalesce(SiteRow.dc_kwp, SiteRow.installed_kw)), 0.0)).where(SiteRow.active)
    )
    return float(kw or 0.0) / 1000


class LicenseReadOnly(PermissionError):
    pass


def is_release(cmd_type: str, params: dict[str, Any] | None) -> bool:
    """Commands that only lift a limit stay allowed in read-only mode (never trap a plant curtailed)."""
    if cmd_type == "reset_power":
        return True
    return cmd_type == "set_power" and float((params or {}).get("pct", 0)) >= 100


async def _row(session: AsyncSession, now: datetime) -> LicenseRow:
    row = await session.get(LicenseRow, 1)
    if row is None:  # concurrent first calls: one insert wins, the rest read it
        await session.execute(insert(LicenseRow).values(id=1, first_seen=now).on_conflict_do_nothing())
        row = await session.get(LicenseRow, 1)
        assert row is not None
    return row


async def license_status(
    session: AsyncSession, now: datetime | None = None, keys: list[Ed25519PublicKey] | None = None
) -> lic.Status:
    """Evaluate the installed licence; persists first_seen/over_since in the caller's transaction."""
    now = now or datetime.now(UTC)
    keys = lic.trusted_keys() if keys is None else keys
    row = await _row(session, now)
    data, error = None, None
    if row.raw and keys:
        try:
            data = lic.parse(row.raw, keys)
        except lic.LicenseError as e:
            error = str(e)
    used = await usage_mwp(session)
    over = data is not None and used > data.max_mwp + 1e-9
    if over and row.over_since is None:
        row.over_since = now
    elif not over and row.over_since is not None:
        row.over_since = None
    return lic.evaluate(data, usage_mwp=used, now=now, first_seen=row.first_seen, over_since=row.over_since,
                        enforced=bool(keys), error=error)  # fmt: skip


async def check_writable(session: AsyncSession) -> None:
    """Raise LicenseReadOnly when the licence has fallen to read-only (after the 14-day grace)."""
    if not (await license_status(session)).writes_allowed:
        raise LicenseReadOnly(READONLY_MSG)


async def install_license(
    session: AsyncSession, text: str, actor: str = "cli", keys: list[Ed25519PublicKey] | None = None
) -> lic.LicenseData:
    keys = lic.trusted_keys() if keys is None else keys
    if not keys:
        raise lic.LicenseError("bu sürümde lisans anahtarı yok (geliştirme sürümü); lisans gerekmez")
    data = lic.parse(text, keys)
    now = datetime.now(UTC)
    row = await _row(session, now)
    row.raw, row.installed_at, row.installed_by = text.strip(), now, actor
    audit(session, "platform", actor, "license.installed", f"license:{data.id}", licensee=data.licensee,
          max_mwp=data.max_mwp, expires_at=data.expires_at.isoformat())  # fmt: skip
    return data
