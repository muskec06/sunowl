"""Notifier: sends the ``notifications`` outbox through channels according to rules (Faz 5/03).

Rules filter by severity, site and local hour window; quiet hours let only ``quiet_min_severity`` through
(the rest still shows in the daily summary). Each rule's outcome is kept in ``result`` so a retry only resends
what failed; after ``max_attempts`` the row is closed with its errors.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import Row, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sunowl.alarms.channels import Channel, ChannelError
from sunowl.alarms.maintenance import queue_end_summaries
from sunowl.core.models import NotifyPolicy, NotifyRule
from sunowl.db.notify_policy import effective_policy
from sunowl.db.schema import DeviceRow, EventRow, NotificationRow, SiteRow

log = logging.getLogger(__name__)

RANK = {"info": 0, "warning": 1, "critical": 2}
SEV_TR = {"critical": ("■", "Kritik"), "warning": ("▲", "Uyarı"), "info": ("●", "Bilgi")}
SENT = "sent"
RETRY_S = 60


def _hm(s: str) -> time:
    h, m = s.split(":")
    return time(int(h), int(m))


def in_window(window: str | None, t: time) -> bool:
    """``"HH:MM-HH:MM"`` contains local time ``t``; a window may wrap midnight; None = always."""
    if window is None:
        return True
    a, b = (_hm(x) for x in window.split("-"))
    return a <= t < b if a <= b else t >= a or t < b


@dataclass(frozen=True)
class Item:
    id: int
    change: str  # open | reopen | clear | summary | escalate
    ts: datetime
    severity: str = "info"
    code: str | None = None
    message: str = ""
    site: str | None = None
    device: str | None = None
    repeats: int = 0
    escalate_min: int | None = None  # escalate rows: the delay of the rules they are for


def escalation_key(event_id: int, repeats: int, minutes: int) -> str:
    return f"esc:{event_id}:{repeats}:{minutes}"


def escalation_min(key: str | None) -> int | None:
    if key is None or not key.startswith("esc:"):
        return None
    return int(key.rsplit(":", 1)[1])


def format_item(item: Item, tz: ZoneInfo) -> tuple[str, str]:
    """(subject, text) in Turkish."""
    glyph, sev = SEV_TR.get(item.severity, SEV_TR["info"])
    where = item.site or "-"
    when = item.ts.astimezone(tz).strftime("%d.%m %H:%M")
    if item.change == "clear":
        head = f"✓ Kapandı · {sev} · {where}"
    elif item.change == "escalate":
        head = f"⏫ Eskalasyon · {sev} · {where} · {item.escalate_min} dk onaylanmadı"
    elif item.change == "reopen":
        head = f"{glyph} {sev} · {where} (tekrar, {item.repeats}. kez)"
    else:
        head = f"{glyph} {sev} · {where}"
    text = f"{head}\n{item.message}\n{when} · {item.code or ''}".rstrip(" ·")
    return f"[SunOwl] {head} · {item.message}"[:150], text


def skip_reason(rule: NotifyRule, item: Item, policy: NotifyPolicy, local: time) -> str | None:
    if (item.change == "escalate") != (rule.escalate_after_min is not None):
        return "escalation-only" if rule.escalate_after_min is not None else "not-escalation"
    if item.change == "escalate" and item.escalate_min != rule.escalate_after_min:
        return "escalation-delay"
    if item.change == "summary":
        return None if rule.summary else "summary-off"
    if RANK.get(item.severity, 0) < RANK[rule.min_severity]:
        return "severity"
    if rule.sites and item.site not in rule.sites:
        return "site"
    if item.change == "clear" and not rule.on_clear:
        return "clear-off"
    if not in_window(rule.hours, local):
        return "hours"
    if item.change == "escalate":
        return None  # escalations ignore quiet hours: that is their point
    quiet = policy.quiet_hours is not None and in_window(policy.quiet_hours, local)
    if quiet and RANK.get(item.severity, 0) < RANK[policy.quiet_min_severity]:
        return "quiet"
    return None


class Notifier:
    def __init__(
        self,
        org_id: str,
        policy: NotifyPolicy,
        channels: Mapping[str, Channel],
        sessions: async_sessionmaker[AsyncSession],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.org_id, self.policy, self.channels, self.sessions, self.now = org_id, policy, channels, sessions, now
        self.file_policy = policy
        self.tz = ZoneInfo(policy.tz)

    async def effective(self) -> NotifyPolicy:
        async with self.sessions() as s:
            return await effective_policy(s, self.org_id, self.file_policy)

    async def reload(self) -> None:
        """Take over rules changed in the web without a restart; malformed ones leave the last good rules active."""
        try:
            policy = await self.effective()
        except (ValidationError, KeyError, TypeError, ValueError) as e:
            log.error("stored notification rules are invalid, keeping the previous ones: %s", type(e).__name__)
            return
        if policy != self.policy:
            log.info("notification rules changed: %s", ", ".join(r.name for r in policy.rules) or "none")
            self.policy, self.tz = policy, ZoneInfo(policy.tz)

    async def tick(self) -> dict[str, int]:
        await self.reload()
        await self.queue_summary()
        async with self.sessions() as s, s.begin():  # ended maintenance windows -> one summary each (ek/03)
            await queue_end_summaries(s, self.org_id, self.now())
        await self.queue_escalations()
        return await self.process()

    async def queue_escalations(self) -> int:
        """One ``escalate`` row per (alarm opening, escalation delay) once the alarm has stayed open and
        unacknowledged that long; idempotent through ``key``. Alarms opened in maintenance never escalate."""
        delays = sorted({r.escalate_after_min for r in self.policy.rules if r.escalate_after_min is not None})
        if not delays:
            return 0
        now = self.now()
        n = 0
        async with self.sessions() as s, s.begin():
            for minutes in delays:
                cutoff = now - timedelta(minutes=minutes)
                floor = min(RANK[r.min_severity] for r in self.policy.rules if r.escalate_after_min == minutes)
                severities = [v for v, k in RANK.items() if k >= floor]
                rows = await s.execute(
                    select(EventRow.id, EventRow.ts, EventRow.data).where(
                        EventRow.org_id == self.org_id,
                        EventRow.kind == "alarm",
                        EventRow.cleared_at.is_(None),
                        EventRow.ack_at.is_(None),
                        EventRow.ts <= cutoff,
                        EventRow.severity.in_(severities),
                        or_(EventRow.data.is_(None), ~EventRow.data.has_key("maintenance")),
                    )
                )
                for event_id, ts, data in rows.all():
                    d: dict[str, Any] = dict(data or {})
                    opened = datetime.fromisoformat(d["last_open"]) if "last_open" in d else ts
                    if opened > cutoff:
                        continue  # reopened recently: its own clock
                    key = escalation_key(event_id, int(d.get("repeats", 0)), minutes)
                    res = await s.execute(
                        insert(NotificationRow)
                        .values(org_id=self.org_id, event_id=event_id, change="escalate", ts=now, key=key, attempts=0)
                        .on_conflict_do_nothing(index_elements=["key"])
                        .returning(NotificationRow.id)
                    )
                    n += res.first() is not None
        return n

    async def queue_summary(self) -> bool:
        """Queue today's summary once (idempotent through ``key``) after ``summary_at`` local."""
        if self.policy.summary_at is None or not any(r.summary for r in self.policy.rules):
            return False
        now = self.now()
        local = now.astimezone(self.tz)
        if local.time() < _hm(self.policy.summary_at):
            return False
        key = f"summary:{self.org_id}:{local.date().isoformat()}"
        async with self.sessions() as s, s.begin():
            res = await s.execute(
                insert(NotificationRow)
                .values(org_id=self.org_id, change="summary", ts=now, key=key, attempts=0)
                .on_conflict_do_nothing(index_elements=["key"])
                .returning(NotificationRow.id)
            )
            return res.first() is not None

    async def summary_text(self, s: AsyncSession, sites: tuple[str, ...], now: datetime) -> str:
        since = now - timedelta(hours=24)
        base = (
            select(SiteRow.code, EventRow.severity, func.count())
            .join(SiteRow, SiteRow.id == EventRow.site_id)
            .where(EventRow.org_id == self.org_id, EventRow.kind == "alarm")
            .group_by(SiteRow.code, EventRow.severity)
        )
        if sites:
            base = base.where(SiteRow.code.in_(sites))
        new = (await s.execute(base.where(EventRow.ts >= since))).all()
        active = (await s.execute(base.where(EventRow.cleared_at.is_(None)))).all()

        def total(rows: Sequence[Row[str, str, int]], sev: str) -> int:
            return sum(int(n) for _, v, n in rows if v == sev)

        lines = [
            f"SunOwl günlük özet · {now.astimezone(self.tz).strftime('%d.%m.%Y')}",
            "Son 24 saatte açılan: "
            + ", ".join(f"{SEV_TR[v][1]} {total(new, v)}" for v in ("critical", "warning", "info")),
            "Şu an açık: " + ", ".join(f"{SEV_TR[v][1]} {total(active, v)}" for v in ("critical", "warning", "info")),
        ]
        per_site: dict[str, list[str]] = {}
        for site, sev, n in sorted(active, key=lambda r: (str(r[0]), -RANK.get(str(r[1]), 0))):
            per_site.setdefault(str(site), []).append(f"{SEV_TR.get(str(sev), SEV_TR['info'])[1]} {n}")
        lines += [f"  {site}: {', '.join(v)}" for site, v in per_site.items()]
        if not active:
            lines.append("Açık alarm yok.")
        return "\n".join(lines)

    async def process(self, limit: int = 100) -> dict[str, int]:
        """Send pending outbox rows; returns counts (sent messages, failed sends, closed rows)."""
        n = {"sent": 0, "failed": 0, "closed": 0}
        now = self.now()
        local = now.astimezone(self.tz).time()
        async with self.sessions() as s, s.begin():
            rows = (
                await s.execute(
                    select(NotificationRow, EventRow, SiteRow.code, DeviceRow.name)
                    .outerjoin(EventRow, EventRow.id == NotificationRow.event_id)
                    .outerjoin(SiteRow, SiteRow.id == EventRow.site_id)
                    .outerjoin(DeviceRow, DeviceRow.id == EventRow.device_id)
                    .where(NotificationRow.org_id == self.org_id, NotificationRow.sent_at.is_(None))
                    .order_by(NotificationRow.id)
                    .limit(limit)
                    .with_for_update(of=NotificationRow, skip_locked=True)
                )
            ).all()
            for row, ev, site, dev in rows:
                if row.attempts and now < row.ts + timedelta(seconds=RETRY_S * 2 ** (row.attempts - 1)):
                    continue  # back off: 60, 120, 240, 480 s after the change
                item = Item(
                    id=row.id,
                    change=row.change,
                    ts=row.ts,
                    severity=ev.severity if ev else "info",
                    code=ev.code if ev else None,
                    message=ev.message if ev else "",
                    site=site,
                    device=dev,
                    repeats=int((ev.data or {}).get("repeats", 0)) if ev else 0,
                    escalate_min=escalation_min(row.key),
                )
                if row.change == "escalate" and ev and (ev.cleared_at is not None or ev.ack_at is not None):
                    row.sent_at, row.result = now, {"*": "skipped:resolved"}  # acked/cleared before it went out
                    n["closed"] += 1
                    continue
                result: dict[str, Any] = dict(row.result or {})
                errors = 0
                for rule in self.policy.rules:
                    if result.get(rule.name) == SENT or str(result.get(rule.name, "")).startswith("skipped"):
                        continue
                    reason = skip_reason(rule, item, self.policy, local)
                    channel = self.channels.get(rule.channel)
                    if reason is None and channel is None:
                        reason = "no-channel"
                        log.warning("rule %s: channel %s is not configured (.env)", rule.name, rule.channel)
                    if reason is not None:
                        result[rule.name] = f"skipped:{reason}"
                        continue
                    assert channel is not None
                    if item.change == "summary":
                        text = await self.summary_text(s, rule.sites, now)
                        subject = "[SunOwl] " + text.splitlines()[0]
                    else:
                        subject, text = format_item(item, self.tz)
                    try:
                        for to in rule.to:
                            await channel.send(to, subject, text)
                        result[rule.name] = SENT
                        n["sent"] += 1
                    except ChannelError as e:
                        result[rule.name] = f"error:{e}"
                        errors += 1
                        n["failed"] += 1
                        log.warning("notify %s via %s: %s", row.id, rule.name, e)
                row.attempts += 1
                row.result = result
                if errors == 0 or row.attempts >= self.policy.max_attempts:
                    row.sent_at = now
                    n["closed"] += 1
        return n

    async def run(self, stop: asyncio.Event, poll_s: float = 5.0) -> None:
        while not stop.is_set():
            try:
                await self.tick()
            except Exception:
                log.exception("notifier tick")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), poll_s)
