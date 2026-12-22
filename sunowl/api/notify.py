"""Notification rules in the web (ek/15, D-103): who gets which alarm messages. Admin only, audited.

Channel secrets (bot token, SMTP password) stay in .env; the API only tells whether a channel is configured.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator, Mapping
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.alarms.channels import Channel, ChannelError, NotifySecrets, TelegramChannel, build_channels
from sunowl.api.auth import CurrentUser, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.core.models import HHMM, NotifyPolicy, NotifyRule, Window
from sunowl.db.audit import audit
from sunowl.db.notify_policy import StoredPolicy, store_policy, stored_policy
from sunowl.db.schema import OrgRow, SiteRow

router = APIRouter(prefix="/org/notify", tags=["org"])
admin_only = require_role(Role.ADMIN)
MAX_RULES, MAX_TO = 50, 20
# strict on purpose: a line break in an address would break the message headers
ADDRESS = {
    "telegram": re.compile(r"-?\d{1,20}|@[A-Za-z][A-Za-z0-9_]{3,63}"),
    "email": re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+"),
}
Severity = Literal["info", "warning", "critical"]


class NotifyIn(BaseModel):
    version: int  # the version the edit started from: two admins cannot overwrite each other
    rules: list[NotifyRule] = Field(max_length=MAX_RULES)
    quiet_hours: Window | None
    quiet_min_severity: Severity
    summary_at: Annotated[str, Field(pattern=HHMM)] | None


class NotifyOut(NotifyIn):
    source: Literal["none", "file", "web"]
    channels: dict[str, bool]  # configured on the server?


class TestIn(BaseModel):
    rule: str


class TestResult(BaseModel):
    to: str
    ok: bool
    error: str | None = None


async def get_channels() -> AsyncIterator[Mapping[str, Channel]]:
    channels = build_channels(NotifySecrets())
    try:
        yield channels
    finally:
        for ch in channels.values():
            if isinstance(ch, TelegramChannel):
                await ch.aclose()


def _out(p: StoredPolicy, channels: Mapping[str, Channel]) -> NotifyOut:
    return NotifyOut(
        version=p.version,
        source=p.source,
        rules=list(p.policy.rules),
        quiet_hours=p.policy.quiet_hours,
        quiet_min_severity=p.policy.quiet_min_severity,
        summary_at=p.policy.summary_at,
        channels={n: n in channels for n in ("telegram", "email")},
    )


def _describe(old: NotifyPolicy, new: NotifyPolicy) -> str:
    """Changed rules with their recipients: redirecting alarms must be traceable."""
    before, after = {r.name: r for r in old.rules}, {r.name: r for r in new.rules}
    out = [f"{n} ({r.channel}: {', '.join(r.to)})" for n, r in after.items() if before.get(n) != r]
    out += [f"−{n}" for n in before if n not in after]
    return "; ".join(out)


async def _check(session: AsyncSession, org_id: str, body: NotifyIn) -> None:
    names = [r.name for r in body.rules]
    if len(set(names)) != len(names):  # results are kept per rule name
        raise HTTPException(422, "kural adları birbirinden farklı olmalı")
    codes = set(await session.scalars(select(SiteRow.code).where(SiteRow.org_id == org_id)))
    for r in body.rules:
        if len(r.to) > MAX_TO:
            raise HTTPException(422, f"{r.name}: en fazla {MAX_TO} alıcı")
        pattern = ADDRESS.get(r.channel)
        if pattern and (bad := [x for x in r.to if not pattern.fullmatch(x)]):
            raise HTTPException(422, f"{r.name}: geçersiz alıcı: {', '.join(bad)}")
        if unknown := [c for c in r.sites if c not in codes]:
            raise HTTPException(422, f"{r.name}: bilinmeyen saha: {', '.join(unknown)}")


@router.get("")
async def get_rules(
    user: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
    channels: Mapping[str, Channel] = Depends(get_channels),
) -> NotifyOut:
    return _out(stored_policy(await session.get(OrgRow, user.org_id)), channels)


@router.put("")
async def set_rules(
    body: NotifyIn,
    user: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
    channels: Mapping[str, Channel] = Depends(get_channels),
) -> NotifyOut:
    """Replace the rules; from now on they win over fleet.yaml. The notifier takes them over within seconds."""
    await _check(session, user.org_id, body)
    org = await session.get(OrgRow, user.org_id, with_for_update=True, populate_existing=True)
    cur = stored_policy(org)
    if org is None or body.version != cur.version:
        raise HTTPException(409, "bildirim ayarları bu arada değişti; sayfayı yenileyip yeniden deneyin")
    new = cur.policy.model_copy(
        update={
            "rules": tuple(body.rules),
            "quiet_hours": body.quiet_hours,
            "quiet_min_severity": body.quiet_min_severity,
            "summary_at": body.summary_at,
        }
    )
    saved = store_policy(org, "web", new, cur.version + 1)
    data = {"quiet_hours": new.quiet_hours or "—", "summary_at": new.summary_at or "—"}
    if changed := _describe(cur.policy, new):
        data["rules"] = changed
    audit(session, org.id, user.email, "org.notify_changed", f"org:{org.id}", **data)
    await session.commit()
    return _out(saved, channels)


@router.post("/test")
async def send_test(
    body: TestIn,
    user: CurrentUser = Depends(admin_only),
    session: AsyncSession = Depends(get_session),
    channels: Mapping[str, Channel] = Depends(get_channels),
) -> list[TestResult]:
    """Send a test message to the recipients of a saved rule (never to addresses from the request)."""
    policy = stored_policy(await session.get(OrgRow, user.org_id)).policy
    rule = next((r for r in policy.rules if r.name == body.rule), None)
    if rule is None:
        raise HTTPException(404, "kural bulunamadı")
    channel = channels.get(rule.channel)
    if channel is None:
        raise HTTPException(409, f"{rule.channel} kanalı sunucuda ayarlı değil (.env)")
    audit(session, user.org_id, user.email, "org.notify_test", f"org:{user.org_id}", name=rule.name)
    await session.commit()  # before the sends: no transaction is held open while waiting for a server
    out: list[TestResult] = []
    for to in rule.to:
        try:
            await channel.send(to, "[SunOwl] Deneme", f"SunOwl deneme mesajı ({rule.name})")
            out.append(TestResult(to=to, ok=True))
        except ChannelError as e:
            out.append(TestResult(to=to, ok=False, error=str(e)))
    return out
