"""Maintenance windows / alarm mutes (ek/03, D-091): no notifications inside, one summary after, planned outage."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import func, select

from sunowl.alarms.channels import FakeChannel
from sunowl.alarms.engine import AlarmKey, Change
from sunowl.alarms.maintenance import (
    MaintenanceError,
    Window,
    create_window,
    end_window,
    matching,
    queue_end_summaries,
)
from sunowl.alarms.notify import Notifier
from sunowl.alarms.store import AlarmStore
from sunowl.analytics.energy import SLOT, DeviceInfo, site_day_stats, slot_starts
from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import NotifyPolicy, NotifyRule
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, DeviceRow, EventRow, GatewayRow, NotificationRow, SiteRow
from sunowl.db.sync import sync_fleet

TZ = ZoneInfo("Europe/Istanbul")
T0 = datetime(2026, 6, 21, 7, 0, tzinfo=UTC)  # 10:00 local
PW = "correct-horse-1"
GW = "GES01-GW1"


def test_scope_matching() -> None:
    end = T0 + timedelta(hours=2)
    site = Window(1, 10, None, None, None, T0, end)
    gw = Window(2, 10, 5, None, None, T0, end)
    dev = Window(3, 10, None, 7, None, T0, end)
    mute = Window(4, 10, None, None, "string_low", T0, end)
    assert site.covers(10, 5, 7, "x") and not site.covers(11, 5, 7, "x")
    assert gw.covers(10, 5, 8, "x") and not gw.covers(10, 6, 8, "x")
    assert dev.covers(10, 5, 7, "x") and not dev.covers(10, 5, 8, "x")
    assert mute.covers(10, 5, 7, "string_low") and not mute.covers(10, 5, 7, "riso")
    assert matching([gw], T0 + timedelta(hours=1), 10, 5, 1, "x") is gw
    assert matching([gw], end, 10, 5, 1, "x") is None  # end is exclusive
    assert matching([gw], T0 - timedelta(seconds=1), 10, 5, 1, "x") is None


def test_planned_outage_does_not_hurt_availability() -> None:
    day = date(2026, 6, 21)
    devs = [DeviceInfo(1, 27600), DeviceInfo(2, 27600), DeviceInfo(3, 27600)]
    slots = slot_starts(day, TZ)
    sunny = [t for t in slots if 6 <= t.astimezone(TZ).hour < 18]
    power: dict[int, dict[datetime, float]] = {i: {t: 15000.0 for t in sunny} for i in (1, 2, 3)}
    w_start, w_end = sunny[8], sunny[16]  # device 3 off for 2 h for maintenance
    for t in sunny[8:16]:
        del power[3][t]
    plain = site_day_stats(devs, power, {}, {}, day, TZ)[3]
    st = site_day_stats(devs, power, {}, {}, day, TZ, {3: [(w_start, w_end)]})[3]
    assert plain.planned_out_slots == 0 and plain.availability is not None and plain.availability < 1
    assert st.planned_out_slots == 8 and st.available_slots == plain.available_slots
    assert st.availability == pytest.approx(1.0)
    assert timedelta(minutes=15) == SLOT


@pytest.fixture
async def sf(db_url: str) -> AsyncIterator[Any]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    f = session_factory(eng)
    async with f() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 3))
        await add_user(s, email="op@demo.io", password=PW, org_id="demo", role="operator")
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
    yield f
    await eng.dispose()


async def _ids(s: Any) -> dict[str, int]:
    out: dict[str, int] = {}
    for sid, code in await s.execute(select(SiteRow.id, SiteRow.code)):
        out[code] = sid
    for gid, code in await s.execute(select(GatewayRow.id, GatewayRow.code)):
        out[code] = gid
    for did, name in await s.execute(select(DeviceRow.id, DeviceRow.name)):
        out[name] = did
    return out


async def _outbox(s: Any) -> int:
    return int(await s.scalar(select(func.count()).select_from(NotificationRow)) or 0)


async def test_alarms_silenced_inside_and_summary_after(sf: Any) -> None:
    store = AlarmStore("demo")
    k11 = AlarmKey("GES01", f"{GW}/11", "alarm:38")
    k12 = AlarmKey("GES01", f"{GW}/12", "string_low")
    k13 = AlarmKey("GES01", f"{GW}/13", "string_low")
    k2 = AlarmKey("GES02", "GES02-GW1/11", "alarm:38")
    async with sf() as s, s.begin():
        ids = await _ids(s)
        w = await create_window(
            s,
            org_id="demo",
            actor="op",
            site_id=ids["GES01"],
            starts_at=T0,
            ends_at=T0 + timedelta(hours=2),
            reason="inverter değişimi",
            now=T0,
        )
        await create_window(  # mute: only this code on this device, for a week
            s,
            org_id="demo",
            actor="op",
            site_id=ids["GES01"],
            device_id=ids["GES01-INV13"],
            code="string_low",
            starts_at=T0,
            ends_at=T0 + timedelta(days=7),
            reason="bilinen arızalı string",
            now=T0,
        )
    t1 = T0 + timedelta(minutes=30)
    async with sf() as s, s.begin():
        n = await store.apply(
            s,
            [
                Change("open", k11, t1, "critical", "Riso Low"),
                Change("open", k12, t1, "warning", "string"),
                Change("open", k2, t1, "critical", "Riso Low"),  # other site: notified
            ],
        )
        assert n["opened"] == 3 and n["silenced"] == 2
        assert await _outbox(s) == 1
        ev = await s.scalar(select(EventRow).where(EventRow.code == "alarm:38", EventRow.site_id == ids["GES01"]))
        assert ev is not None and ev.data is not None and ev.data["maintenance"] == w.id
        await store.apply(s, [Change("clear", k12, t1 + timedelta(minutes=5))])  # clear inside: silent too
        assert await _outbox(s) == 1

    # After the window: the alarm still open is summarised once; a new alarm on INV13 with the muted code stays
    # silent, another code is notified.
    t2 = T0 + timedelta(hours=2, minutes=1)
    async with sf() as s, s.begin():
        assert await queue_end_summaries(s, "demo", t2) == 1
        assert await queue_end_summaries(s, "demo", t2) == 0  # idempotent
        summary = await s.scalar(select(EventRow).where(EventRow.code == "MAINT_END"))
        assert summary is not None and summary.severity == "critical" and "hâlâ açık 1 alarm" in summary.message
        assert await _outbox(s) == 2
        n = await store.apply(
            s,
            [
                Change("open", k13, t2, "warning", "string"),
                Change("open", AlarmKey("GES01", f"{GW}/13", "riso"), t2, "critical", "x"),
            ],
        )
        assert n["silenced"] == 1 and await _outbox(s) == 3
        # the maintenance-opened alarm clears after the window: its clear is not sent (its open never was)
        await store.apply(s, [Change("clear", k11, t2 + timedelta(minutes=1))])
        assert await _outbox(s) == 3


async def test_notifier_sends_summary_and_early_end(sf: Any) -> None:
    store = AlarmStore("demo")
    async with sf() as s, s.begin():
        ids = await _ids(s)
        w = await create_window(
            s,
            org_id="demo",
            actor="op",
            site_id=ids["GES01"],
            gateway_id=ids[GW],
            starts_at=T0,
            ends_at=T0 + timedelta(days=1),
            reason="pano bakımı",
            now=T0,
        )
        await store.apply(s, [Change("open", AlarmKey("GES01", f"{GW}/11", "comm"), T0, "critical", "iletişim yok")])
    ch = FakeChannel("telegram")
    rule = NotifyRule(name="ops", channel="telegram", to=("-1",), min_severity="warning")
    policy = NotifyPolicy(rules=(rule,), summary_at=None)
    clock = [T0 + timedelta(hours=1)]
    n = Notifier("demo", policy, {"telegram": ch}, sf, now=lambda: clock[0])
    await n.tick()
    assert ch.sent == []  # in maintenance
    async with sf() as s, s.begin():
        await end_window(s, org_id="demo", actor="op", window_id=w.id, now=clock[0])
        with pytest.raises(MaintenanceError):
            await end_window(s, org_id="demo", actor="op", window_id=w.id, now=clock[0])
    await n.tick()
    assert len(ch.sent) == 1 and "Bakım bitti (GES01 / GES01-GW1)" in ch.sent[0][2]


async def test_validation(sf: Any) -> None:
    async with sf() as s, s.begin():
        ids = await _ids(s)
        base: dict[str, Any] = {"org_id": "demo", "actor": "op", "site_id": ids["GES01"], "now": T0, "reason": "x"}
        with pytest.raises(MaintenanceError, match="31"):
            await create_window(s, **base, starts_at=T0, ends_at=T0 + timedelta(days=32))
        with pytest.raises(MaintenanceError):
            await create_window(s, **base, starts_at=T0 - timedelta(hours=2), ends_at=T0 - timedelta(hours=1))
        with pytest.raises(MaintenanceError, match="neden"):
            await create_window(s, **{**base, "reason": " "}, starts_at=T0, ends_at=T0 + timedelta(hours=1))
        with pytest.raises(LookupError):  # device of another site
            await create_window(s, **base, device_id=ids["GES02-INV11"], starts_at=T0, ends_at=T0 + timedelta(hours=1))
        with pytest.raises(LookupError):
            await create_window(s, **base, gateway_id=ids["GES02-GW1"], starts_at=T0, ends_at=T0 + timedelta(hours=1))


async def test_api(db_url: str, sf: Any) -> None:
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})
        site = next(x["id"] for x in (await c.get("/sites")).json() if x["code"] == "GES01")
        body = {"site_id": site, "hours": 4, "reason": "panel temizliği"}
        assert (await c.post("/maintenance", json=body)).status_code == 403  # viewer
        c.cookies.clear()
        await c.post("/auth/login", json={"email": "op@demo.io", "password": PW})
        r = await c.post("/maintenance", json=body)
        assert r.status_code == 201, r.text
        m = r.json()
        assert m["kind"] == "maintenance" and m["active"] and m["scope"] == "GES01" and m["created_by"] == "op@demo.io"
        assert (await c.post("/maintenance", json={"site_id": site, "reason": "x"})).status_code == 422
        assert (await c.post("/maintenance", json={**body, "hours": 800})).status_code == 422
        mute = await c.post("/maintenance", json={**body, "code": "string_low", "hours": 24})
        assert mute.json()["kind"] == "mute"
        assert sorted(x["id"] for x in (await c.get("/maintenance")).json()) == sorted([mute.json()["id"], m["id"]])
        r = await c.post(f"/maintenance/{m['id']}/end")
        assert r.status_code == 200 and not r.json()["active"]
        assert (await c.post(f"/maintenance/{m['id']}/end")).status_code == 409
        assert [x["id"] for x in (await c.get("/maintenance")).json()] == [mute.json()["id"]]
        assert len((await c.get("/maintenance", params={"state": "all"})).json()) == 2
    async with sf() as s:
        acts = list(await s.scalars(select(AuditRow.action).where(AuditRow.action.like("maintenance.%"))))
        assert sorted(acts) == ["maintenance.create", "maintenance.end", "maintenance.mute"]
