"""Alarm escalation (ek/05, D-096): unacknowledged alarms reach an escalation rule after its delay, once."""

import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from sunowl.alarms.channels import FakeChannel
from sunowl.alarms.engine import AlarmKey, Change
from sunowl.alarms.notify import Item, Notifier, escalation_min, format_item, skip_reason
from sunowl.alarms.store import AlarmStore
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import NotifyPolicy, NotifyRule
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import EventRow, NotificationRow
from sunowl.db.sync import sync_fleet

T0 = datetime(2026, 6, 21, 20, 0, tzinfo=UTC)  # 23:00 local: inside quiet hours
OPS = NotifyRule(name="ops", channel="telegram", to=("-1",), min_severity="warning")
BOSS = NotifyRule(name="boss", channel="telegram", to=("-2",), min_severity="critical", escalate_after_min=30)
CEO = NotifyRule(name="ceo", channel="email", to=("c@x.io",), min_severity="critical", escalate_after_min=120)


def test_rule_routing() -> None:
    pol = NotifyPolicy(rules=(OPS, BOSS))
    local = T0.time()
    esc = Item(1, "escalate", T0, "critical", "riso", "x", "GES01", escalate_min=30)
    opened = Item(1, "open", T0, "critical", "riso", "x", "GES01")
    assert skip_reason(OPS, esc, pol, local) == "not-escalation"
    assert skip_reason(BOSS, opened, pol, local) == "escalation-only"
    assert skip_reason(BOSS, esc, pol, local) is None  # quiet hours do not stop an escalation
    assert skip_reason(CEO, esc, pol, local) == "escalation-delay"
    assert skip_reason(BOSS, Item(1, "summary", T0), pol, local) == "escalation-only"
    assert escalation_min("esc:5:0:30") == 30 and escalation_min("summary:x") is None
    assert "⏫ Eskalasyon · Kritik · GES01 · 30 dk onaylanmadı" in format_item(esc, ZoneInfo("Europe/Istanbul"))[1]


async def test_escalates_once_unless_acked_or_cleared(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    store = AlarmStore("demo")
    riso = AlarmKey("GES01", "GES01-GW1/11", "alarm:38")
    comm = AlarmKey("GES01", "GES01-GW1/12", "comm")
    low = AlarmKey("GES02", "GES02-GW1/11", "underperf")
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 2))
        await store.apply(
            s,
            [
                Change("open", riso, T0, "critical", "Riso Low"),
                Change("open", comm, T0, "critical", "iletişim yok"),
                Change("open", low, T0, "warning", "düşük üretim"),
            ],
        )
    tg, mail = FakeChannel("telegram"), FakeChannel("email")
    clock = [T0 + timedelta(minutes=10)]
    n = Notifier(
        "demo",
        NotifyPolicy(rules=(OPS, BOSS, CEO), summary_at=None),
        {"telegram": tg, "email": mail},
        sf,
        lambda: clock[0],
    )
    await n.tick()
    assert sorted(to for to, _, _ in tg.sent) == ["-1", "-1"], tg.sent  # quiet hours: ops gets the two criticals only
    tg.sent.clear()

    clock[0] = T0 + timedelta(minutes=31)
    async with sf() as s, s.begin():  # comm acknowledged before the deadline: no escalation for it
        await s.execute(update(EventRow).where(EventRow.code == "comm").values(ack_at=clock[0], ack_by="op"))
    await n.tick()
    assert [(to, txt.splitlines()[1]) for to, _, txt in tg.sent] == [("-2", "Riso Low")] and mail.sent == []
    await n.tick()
    assert len(tg.sent) == 1  # idempotent

    clock[0] = T0 + timedelta(minutes=121)
    await n.tick()
    assert [to for to, _, _ in mail.sent] == ["c@x.io"] and len(tg.sent) == 1

    async with sf() as s, s.begin():  # cleared, reopened (repeats=1): a new opening gets its own escalation clock
        await store.apply(s, [Change("clear", riso, clock[0])])
        await store.apply(s, [Change("open", riso, clock[0] + timedelta(minutes=1), "critical", "Riso Low")])
    clock[0] += timedelta(minutes=20)
    await n.tick()
    assert len(tg.sent) == 3  # ops: clear + reopen; no escalation yet (20 < 30 min since reopening)
    clock[0] += timedelta(minutes=15)
    await n.tick()
    assert tg.sent[-1][0] == "-2" and len(tg.sent) == 4
    async with sf() as s:
        keys = sorted(k for k in await s.scalars(select(NotificationRow.key)) if k and k.startswith("esc:"))
    assert len(keys) == 3 and all(k.endswith((":30", ":120")) for k in keys)
    await eng.dispose()


async def test_resolved_before_send_is_dropped(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    k = AlarmKey("GES01", "GES01-GW1/11", "alarm:38")
    async with sf() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 1))
        await AlarmStore("demo").apply(s, [Change("open", k, T0, "critical", "Riso Low")])
    tg = FakeChannel("telegram")
    clock = [T0 + timedelta(minutes=40)]
    n = Notifier("demo", NotifyPolicy(rules=(BOSS,)), {"telegram": tg}, sf, lambda: clock[0])
    assert await n.queue_escalations() == 1
    async with sf() as s, s.begin():
        await s.execute(update(EventRow).values(ack_at=clock[0], ack_by="op"))
    r = await n.process()
    assert tg.sent == [] and r["closed"] >= 1
    await eng.dispose()
