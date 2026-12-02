"""Report e-mail delivery: due periods, idempotent queue, attachments, retry and give-up."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select

from sunowl.alarms.channels import EmailChannel
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import ReportPolicy, ReportRecipients
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import ReportDeliveryRow
from sunowl.db.sync import sync_fleet
from sunowl.reports.delivery import FakeMailer, ReportDelivery, due_periods

TZ = ZoneInfo("Europe/Istanbul")


def L(d: date, h: int, m: int = 0) -> datetime:
    return datetime.combine(d, time(h, m), TZ).astimezone(UTC)


def test_due_periods() -> None:
    p = ReportPolicy(send_at="07:00")
    assert due_periods(L(date(2026, 4, 15), 6, 59), p) == []
    assert due_periods(L(date(2026, 4, 15), 7, 0), p) == [("daily", date(2026, 4, 14), date(2026, 4, 14))]
    assert due_periods(L(date(2026, 5, 1), 9), p) == [
        ("daily", date(2026, 4, 30), date(2026, 4, 30)),
        ("monthly", date(2026, 4, 1), date(2026, 4, 30)),
    ]


def test_email_attachments() -> None:
    ch = EmailChannel("smtp.invalid", 587, "sunowl@example.com")
    m = ch.message("a@example.com, b@example.com", "Rapor", "metin", [("r.pdf", "application/pdf", b"%PDF-1")])
    files = [(p.get_filename(), p.get_content_type()) for p in m.iter_attachments()]
    assert files == [("r.pdf", "application/pdf")] and m["To"] == "a@example.com, b@example.com"


class Clock:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def __call__(self) -> datetime:
        return self.t


async def test_queue_send_and_retry(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 1))
    policy = ReportPolicy(
        recipients=(
            ReportRecipients(to=("ops@example.com",)),
            ReportRecipients(to=("owner@example.com",), sites=("GES02",), daily=False, formats=("pdf",), lang="en"),
        ),
        max_attempts=2,
    )
    clock = Clock(L(date(2026, 5, 1), 6))
    mail = FakeMailer()
    rd = ReportDelivery("demo", policy, mail, sf, now=clock)
    assert await rd.tick() == (0, 0, 0)  # before send_at
    clock.t = L(date(2026, 5, 1), 7, 5)
    assert await rd.tick() == (5, 5, 0)  # daily: ops x 2 sites; monthly: ops x 2 + owner x GES02
    assert await rd.tick() == (0, 0, 0)  # idempotent
    subjects = sorted((to, subj, tuple(files)) for to, subj, _, files in mail.sent)
    assert subjects[0] == (
        "ops@example.com",
        "Aylık saha raporu — GES01 — 2026-04",
        ("sunowl-GES01-2026-04.pdf", "sunowl-GES01-2026-04.xlsx"),
    )
    assert ("owner@example.com", "Monthly site report — GES02 — 2026-04", ("sunowl-GES02-2026-04.pdf",)) in subjects
    assert "Günlük saha raporu — GES02 — 2026-04-30" in {s for _, s, _ in subjects}
    # next day: an SMTP failure is retried with backoff, then given up after max_attempts
    mail.fail = True
    clock.t = L(date(2026, 5, 2), 7, 5)
    assert await rd.tick() == (2, 0, 2)
    assert await rd.tick() == (0, 0, 0)  # not yet due again
    clock.t += timedelta(seconds=61)
    assert await rd.tick() == (0, 0, 2)
    mail.fail = False
    clock.t += timedelta(hours=1)
    assert await rd.tick() == (0, 0, 0)  # failed rows stay failed
    async with sf() as s:
        rows = list(await s.scalars(select(ReportDeliveryRow).where(ReportDeliveryRow.start == date(2026, 5, 1))))
    assert [(r.attempts, r.failed, r.sent_at) for r in rows] == [(2, True, None), (2, True, None)]
    assert rows[0].last_error == "ChannelError: fake: simulated failure"
    await eng.dispose()
