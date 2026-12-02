"""Notification rules, outbox processing, channels (fake / Telegram mock / SMTP mock)."""

import asyncio
import json
from datetime import UTC, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from sunowl.alarms.channels import ChannelError, EmailChannel, FakeChannel, TelegramChannel
from sunowl.alarms.engine import AlarmKey, Change
from sunowl.alarms.notify import Item, Notifier, format_item, in_window, skip_reason
from sunowl.alarms.store import AlarmStore
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import NotifyPolicy, NotifyRule
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import NotificationRow
from sunowl.db.sync import sync_fleet

TZ = ZoneInfo("Europe/Istanbul")
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)  # 12:50 local
NIGHT = datetime(2026, 6, 21, 21, 0, tzinfo=UTC)  # 00:00 local, quiet hours
GW = "GES01-GW1"


def _item(**kw: Any) -> Item:
    base: dict[str, Any] = {"id": 1, "change": "open", "ts": NOON, "severity": "critical", "code": "alarm:38"}
    return Item(**{**base, "message": "GES01-INV11: Riso Low (E025)", "site": "GES01", **kw})


def test_window_and_rules() -> None:
    assert in_window("07:00-19:00", time(12)) and not in_window("07:00-19:00", time(19))
    assert (
        in_window("22:00-07:00", time(23, 30))
        and in_window("22:00-07:00", time(6))
        and not in_window("22:00-07:00", time(7))
    )
    p = NotifyPolicy()
    rule = NotifyRule(name="ops", channel="fake", to=("1",), min_severity="warning", sites=("GES01",))
    assert skip_reason(rule, _item(), p, time(12)) is None
    assert skip_reason(rule, _item(severity="info"), p, time(12)) == "severity"
    assert skip_reason(rule, _item(site="GES02"), p, time(12)) == "site"
    assert skip_reason(rule, _item(severity="warning"), p, time(23)) == "quiet"
    assert skip_reason(rule, _item(), p, time(23)) is None  # critical passes quiet hours
    day = rule.model_copy(update={"hours": "07:00-19:00", "on_clear": False})
    assert skip_reason(day, _item(), p, time(20)) == "hours"
    assert skip_reason(day, _item(change="clear"), p, time(12)) == "clear-off"
    assert skip_reason(day.model_copy(update={"summary": False}), _item(change="summary"), p, time(8)) == "summary-off"
    with pytest.raises(ValueError):
        NotifyRule(name="x", channel="fake", to=("1",), hours="25:00-07:00")


def test_format() -> None:
    subj, text = format_item(_item(), TZ)
    assert text == "■ Kritik · GES01\nGES01-INV11: Riso Low (E025)\n21.06 12:50 · alarm:38"
    assert subj.startswith("[SunOwl] ■ Kritik · GES01 · GES01-INV11")
    assert format_item(_item(change="reopen", repeats=2), TZ)[1].startswith("■ Kritik · GES01 (tekrar, 2. kez)")
    assert format_item(_item(change="clear", severity="warning"), TZ)[1].startswith("✓ Kapandı · Uyarı · GES01")


async def test_telegram_and_email_channels() -> None:
    seen: list[dict[str, Any]] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append({"path": req.url.path, **json.loads(req.content)})
        if seen[-1]["chat_id"] == "bad":
            return httpx.Response(400, json={"ok": False, "description": "Bad Request: chat not found"})
        return httpx.Response(200, json={"ok": True})

    tg = TelegramChannel("123:ABC", httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    await tg.send("-100", "s", "merhaba")
    assert seen[0] == {"path": "/bot123:ABC/sendMessage", "chat_id": "-100", "text": "merhaba",
                       "disable_web_page_preview": True}  # fmt: skip
    with pytest.raises(ChannelError, match="chat not found") as e:
        await tg.send("bad", "s", "x")
    assert "ABC" not in str(e.value)
    await tg.aclose()

    log: list[Any] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: float) -> None:
            log.append(("connect", host, port))

        def __enter__(self) -> "FakeSMTP":
            return self

        def __exit__(self, *a: object) -> None:
            log.append("quit")

        def starttls(self) -> None:
            log.append("starttls")

        def login(self, u: str, p: str) -> None:
            log.append(("login", u))

        def send_message(self, m: Any) -> None:
            log.append(("send", m["To"], m["Subject"], m.get_content().strip()))

    em = EmailChannel("smtp.test", 587, "sunowl@x.io", "u", "p", smtp=FakeSMTP)  # type: ignore[arg-type]
    await em.send("op@x.io", "[SunOwl] Kritik", "gövde ş")
    assert log == [("connect", "smtp.test", 587), "starttls", ("login", "u"), ("send", "op@x.io", "[SunOwl] Kritik",
                   "gövde ş"), "quit"]  # fmt: skip


async def test_outbox_rules_retry_and_summary(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    store = AlarmStore("demo")
    k1 = AlarmKey("GES01", f"{GW}/11", "alarm:38")
    k2 = AlarmKey("GES02", "GES02-GW1/11", "underperf")
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 2))
        await store.apply(
            s,
            [
                Change("open", k1, NOON, "critical", "GES01-INV11: Riso Low (E025)"),
                Change("open", k2, NOON, "warning", "GES02-INV11: düşük üretim"),
            ],
        )
    ops, mail = FakeChannel("telegram"), FakeChannel("email")
    policy = NotifyPolicy(
        rules=(
            NotifyRule(name="ops", channel="telegram", to=("-100",), min_severity="warning"),
            NotifyRule(name="mgr", channel="email", to=("m@x.io", "n@x.io"), min_severity="critical", sites=("GES01",)),
            NotifyRule(name="sms", channel="telegram", to=("1",), min_severity="info", hours="00:00-01:00"),
        ),
        summary_at="08:00",
    )
    clock = [NOON]
    n = Notifier("demo", policy, {"telegram": ops, "email": mail}, sf, now=lambda: clock[0])
    assert await n.process() == {"sent": 3, "failed": 0, "closed": 2}
    assert [t for t, _, _ in ops.sent] == ["-100", "-100"]
    assert [t for t, _, _ in mail.sent] == ["m@x.io", "n@x.io"] and "Riso Low" in mail.sent[0][2]
    assert await n.process() == {"sent": 0, "failed": 0, "closed": 0}  # nothing pending

    # Clear at night (quiet hours): the warning clear is held back; an email failure is retried with backoff.
    clock[0] = NIGHT
    async with sf() as s, s.begin():
        await store.apply(s, [Change("clear", k1, NIGHT), Change("clear", k2, NIGHT)])
    mail.fail = True
    assert await n.process() == {"sent": 2, "failed": 1, "closed": 1}  # ops + sms for the critical clear
    clock[0] = NIGHT + timedelta(seconds=30)
    assert (await n.process())["failed"] == 0  # backing off
    mail.fail = False
    clock[0] = NIGHT + timedelta(seconds=61)
    assert await n.process() == {"sent": 1, "failed": 0, "closed": 1}
    async with sf() as s:
        rows = list(await s.scalars(select(NotificationRow).order_by(NotificationRow.id)))
    assert [r.change for r in rows] == ["open", "open", "clear", "clear"]
    assert rows[2].result == {"ops": "sent", "mgr": "sent", "sms": "sent"} and rows[2].attempts == 2
    assert rows[3].result == {"ops": "skipped:quiet", "mgr": "skipped:severity", "sms": "skipped:quiet"}
    assert len(ops.sent) == 4 and ops.sent[-1][2].startswith("✓ Kapandı · Kritik · GES01")

    # Daily summary: once per local day after 08:00.
    clock[0] = datetime(2026, 6, 22, 4, 0, tzinfo=UTC)  # 07:00 local
    assert not await n.queue_summary()
    clock[0] = datetime(2026, 6, 22, 5, 1, tzinfo=UTC)  # 08:01 local
    await n.tick()
    assert not await n.queue_summary()  # already queued today
    summary = ops.sent[-1][2]
    assert summary.startswith("SunOwl günlük özet · 22.06.2026") and "Açık alarm yok." in summary
    assert "Son 24 saatte açılan: Kritik 1, Uyarı 1, Bilgi 0" in summary
    assert "Son 24 saatte açılan: Kritik 1, Uyarı 0" in mail.sent[-1][2]  # mgr: GES01 only
    await eng.dispose()


async def test_gives_up_after_max_attempts(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 1))
        await AlarmStore("demo").apply(
            s, [Change("open", AlarmKey("GES01", GW, "gateway_down"), NOON, "critical", "gw")]
        )
    bad = FakeChannel("telegram", fail=True)
    policy = NotifyPolicy(rules=(NotifyRule(name="ops", channel="telegram", to=("1",)),), max_attempts=2)
    clock = [NOON]
    n = Notifier("demo", policy, {"telegram": bad}, sf, now=lambda: clock[0])
    assert (await n.process())["closed"] == 0
    clock[0] = NOON + timedelta(minutes=2)
    assert (await n.process())["closed"] == 1
    async with sf() as s:
        row = await s.scalar(select(NotificationRow))
        assert row is not None and row.sent_at is not None and str((row.result or {})["ops"]).startswith("error:")
    # A rule whose channel has no secrets configured is skipped, not retried.
    n2 = Notifier("demo", NotifyPolicy(rules=(NotifyRule(name="m", channel="email", to=("a@x",)),)), {}, sf)
    async with sf() as s, s.begin():
        await AlarmStore("demo").apply(s, [Change("open", AlarmKey("GES01", GW, "x"), NOON, "critical", "x")])
    assert (await n2.process())["closed"] == 1
    await eng.dispose()
