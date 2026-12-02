"""Report e-mail delivery (Faz 7/04b): outbox rows per site, period and mailing list, then send with retries.

At ``send_at`` (local) the daily report of yesterday is queued, and on the 1st the monthly report of the last
month. Queueing is idempotent (unique key), so restarts and several ticks never send twice. A failed send is
retried with backoff (1, 2, 4 … min) and given up after ``max_attempts``.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sunowl.alarms.channels import ChannelError
from sunowl.core.models import ReportPolicy
from sunowl.db.schema import ReportDeliveryRow, SiteRow
from sunowl.reports.data import build_site_report
from sunowl.reports.render import LABELS, num, title, to_pdf, to_xlsx

log = logging.getLogger(__name__)
RETRY_S = 60
BATCH = 20
MIME = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
Attachment = tuple[str, str, bytes]


class Mailer(Protocol):
    async def send(self, to: str, subject: str, text: str, attachments: Sequence[Attachment] = ()) -> None: ...


@dataclass
class FakeMailer:
    sent: list[tuple[str, str, str, list[str]]] = field(default_factory=lambda: [])
    fail: bool = False

    async def send(self, to: str, subject: str, text: str, attachments: Sequence[Attachment] = ()) -> None:
        if self.fail:
            raise ChannelError("fake: simulated failure")
        self.sent.append((to, subject, text, [a[0] for a in attachments]))


def due_periods(now: datetime, policy: ReportPolicy) -> list[tuple[str, date, date]]:
    """(kind, start, end) whose send time has passed today: yesterday, and on the 1st the last month."""
    loc = now.astimezone(ZoneInfo(policy.tz))
    h, m = (int(x) for x in policy.send_at.split(":"))
    if loc.time() < time(h, m):
        return []
    y = loc.date() - timedelta(days=1)
    out = [("daily", y, y)]
    if loc.day == 1:
        out.append(("monthly", y.replace(day=1), y))
    return out


def body_text(rep_title: str, energy_kwh: float, loss_kwh: float, avail: float | None, lang: str) -> str:
    L = LABELS[lang]
    return (
        f"{rep_title}\n\n{L['energy']}: {num(energy_kwh, 1, lang)}\n{L['loss']}: {num(loss_kwh, 1, lang)}\n"
        f"{L['availability']}: {num(avail, 1, lang)}\n\n— SunOwl"
    )


class ReportDelivery:
    def __init__(
        self,
        org_id: str,
        policy: ReportPolicy,
        mailer: Mailer,
        sessions: async_sessionmaker[AsyncSession],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.org_id = org_id
        self.policy = policy
        self.mailer = mailer
        self.sessions = sessions
        self.now = now

    async def queue(self) -> int:
        t = self.now()
        periods = due_periods(t, self.policy)
        if not periods or not self.policy.recipients:
            return 0
        n = 0
        async with self.sessions() as s, s.begin():
            codes = list(
                await s.scalars(select(SiteRow.code).where(SiteRow.org_id == self.org_id, SiteRow.active.is_(True)))
            )
            for kind, start, end in periods:
                for rc in self.policy.recipients:
                    if not (rc.daily if kind == "daily" else rc.monthly):
                        continue
                    who = hashlib.sha1(",".join(sorted(rc.to)).encode()).hexdigest()[:12]
                    for code in sorted(codes):
                        if rc.sites and code not in rc.sites:
                            continue
                        stmt = insert(ReportDeliveryRow).values(
                            org_id=self.org_id, key=f"{self.org_id}|{kind}|{start}|{code}|{who}", kind=kind,
                            site_code=code, start=start, end=end, recipients=list(rc.to),
                            formats=list(rc.formats), lang=rc.lang, created_at=t, next_try=t,
                        )  # fmt: skip
                        res = await s.execute(stmt.on_conflict_do_nothing(index_elements=["key"]))
                        n += int(getattr(res, "rowcount", 0) or 0)
        return n

    async def process(self) -> tuple[int, int]:
        """Send due rows; returns (sent, failed attempts)."""
        t = self.now()
        sent = errors = 0
        async with self.sessions() as s:
            rows = list(
                await s.scalars(
                    select(ReportDeliveryRow)
                    .where(
                        ReportDeliveryRow.org_id == self.org_id,
                        ReportDeliveryRow.sent_at.is_(None),
                        ReportDeliveryRow.failed.is_(False),
                        ReportDeliveryRow.next_try <= t,
                    )
                    .order_by(ReportDeliveryRow.id)
                    .limit(BATCH)
                )
            )
        for row in rows:
            try:
                await self._send(row)
                ok, err = True, None
            except Exception as e:  # rendering or SMTP: retry later
                log.warning("report %s: %s", row.key, e)
                ok, err = False, f"{type(e).__name__}: {e}"[:300]
            async with self.sessions() as s, s.begin():
                r = await s.get(ReportDeliveryRow, row.id)
                assert r is not None
                r.attempts += 1
                if ok:
                    r.sent_at, r.last_error = self.now(), None
                    sent += 1
                else:
                    errors += 1
                    r.last_error = err
                    r.failed = r.attempts >= self.policy.max_attempts
                    r.next_try = self.now() + timedelta(seconds=RETRY_S * 2 ** (r.attempts - 1))
        return sent, errors

    async def _send(self, row: ReportDeliveryRow) -> None:
        async with self.sessions() as s:
            site_id = await s.scalar(
                select(SiteRow.id).where(SiteRow.org_id == self.org_id, SiteRow.code == row.site_code)
            )
            if site_id is None:
                raise LookupError(f"saha yok: {row.site_code}")
            rep = await build_site_report(s, self.org_id, site_id, row.start, row.end, self.now())
        files: list[Attachment] = []
        for fmt in row.formats:
            render = to_pdf if fmt == "pdf" else to_xlsx
            data = await asyncio.to_thread(render, rep, row.lang)
            files.append((f"sunowl-{rep.site_code}-{rep.period}.{fmt}", MIME[fmt], data))
        subject = title(rep, row.lang)
        text = body_text(subject, rep.total.energy_kwh, rep.total.loss_kwh, rep.total.availability_pct, row.lang)
        await self.mailer.send(", ".join(row.recipients), subject, text, files)

    async def tick(self) -> tuple[int, int, int]:
        q = await self.queue()
        sent, errors = await self.process()
        return q, sent, errors

    async def run(self, stop: asyncio.Event, period_s: float = 60) -> None:
        while not stop.is_set():
            try:
                q, sent, errors = await self.tick()
                if q or sent or errors:
                    log.info("reports: queued %d, sent %d, errors %d", q, sent, errors)
            except Exception:
                log.exception("reports")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), period_s)
