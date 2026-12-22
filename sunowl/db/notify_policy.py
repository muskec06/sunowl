"""Notification rules of an org in the database: ``orgs.settings["notify"]`` (ek/15, D-103).

``{"source": "file" | "web", "version": n, "policy": {...NotifyPolicy}}``. The fleet.yaml rules are published here
(source ``file``) so the web can show them; once saved in the web (source ``web``) the stored rules win and the ones
in fleet.yaml are ignored.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.core.models import NotifyPolicy
from sunowl.db.schema import OrgRow

log = logging.getLogger(__name__)
Source = Literal["none", "file", "web"]


@dataclass(frozen=True)
class StoredPolicy:
    source: Source = "none"
    version: int = 0
    policy: NotifyPolicy = field(default_factory=NotifyPolicy)


def stored_policy(org: OrgRow | None) -> StoredPolicy:
    """Raises ValidationError when the stored rules are malformed."""
    raw: Any = (org.settings or {}).get("notify") if org is not None else None
    if not raw:
        return StoredPolicy()
    return StoredPolicy(raw["source"], int(raw["version"]), NotifyPolicy.model_validate(raw["policy"]))


def store_policy(org: OrgRow, source: Source, policy: NotifyPolicy, version: int) -> StoredPolicy:
    value = {"source": source, "version": version, "policy": policy.model_dump(mode="json")}
    org.settings = {**(org.settings or {}), "notify": value}  # a new dict: JSONB changes in place are not tracked
    return StoredPolicy(source, version, policy)


def publish_file_policy(org: OrgRow, policy: NotifyPolicy) -> bool:
    """Show the fleet.yaml rules in the web unless rules were saved there. The caller holds the row lock."""
    try:
        cur = stored_policy(org)
    except (ValidationError, KeyError, TypeError, ValueError):
        log.exception("stored notification rules are invalid; left as they are")
        return False
    if cur.source == "web":
        if policy.rules and policy != cur.policy:
            log.warning("notification rules were saved in the web: notify in fleet.yaml is ignored")
        return False
    if cur.source == "file" and cur.policy == policy:
        return False
    store_policy(org, "file", policy, cur.version + 1)
    return True


async def effective_policy(session: AsyncSession, org_id: str, file_policy: NotifyPolicy) -> NotifyPolicy:
    """What the notifier applies: the web's rules, else those of its own fleet.yaml."""
    cur = stored_policy(await session.get(OrgRow, org_id, populate_existing=True))
    return cur.policy if cur.source == "web" else file_policy
