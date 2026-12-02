"""Audit log helper. The table is append-only (triggers, migration 0006)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.db.schema import AuditRow


def audit(session: AsyncSession, org_id: str, actor: str, action: str, target: str | None = None, **data: Any) -> None:
    """Add an audit row to the caller's transaction (written on commit)."""
    session.add(AuditRow(org_id=org_id, actor=actor, action=action, target=target, data=data or None))
