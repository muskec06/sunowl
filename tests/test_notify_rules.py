"""Notification rules in the database: web edits win over fleet.yaml and reach a running notifier (ek/15)."""

import asyncio
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from sunowl.alarms.channels import ChannelError, EmailChannel, FakeChannel
from sunowl.alarms.notify import Notifier
from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.notify import ADDRESS, get_channels
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import NotifyPolicy, NotifyRule
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import OrgRow
from sunowl.db.sync import sync_fleet

PW = "correct-horse-1"
FILE = NotifyPolicy(rules=(NotifyRule(name="ops", channel="telegram", to=("-100",)),), max_attempts=3)


async def test_bad_address_does_not_stop_the_notifier() -> None:
    em = EmailChannel("smtp.test", 587, "sunowl@x.io")
    with pytest.raises(ChannelError):  # was a ValueError that ended the whole tick
        await em.send("a@x.io\nBcc: b@x.io", "s", "t")


def test_addresses() -> None:
    ok = {"telegram": ["-1001234567890", "42", "@sunowl_ops"], "email": ["a.b+c@x-y.com.tr"]}
    bad = {"telegram": ["", "a", "1 2", "@ab"], "email": ["a", "a@x", "a@x.io\n", "a@x.io,b@x.io", "A <a@x.io>"]}
    for ch, rx in ADDRESS.items():
        assert all(rx.fullmatch(x) for x in ok[ch]) and not any(rx.fullmatch(x) for x in bad[ch])


async def test_web_rules_win_and_reach_the_notifier(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    fleet = sim_fleet(2, 1).model_copy(update={"notify": FILE})
    async with sf() as s, s.begin():
        await sync_fleet(s, fleet)
        await add_user(s, email="admin@a.io", password=PW, org_id="demo")
        await add_user(s, email="op@a.io", password=PW, org_id="demo", role="operator")
    tg = FakeChannel("telegram")
    noon = datetime(2026, 6, 21, 9, tzinfo=UTC)
    notifier = Notifier("demo", FILE, {"telegram": tg}, sf, now=lambda: noon)
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))
    app.dependency_overrides[get_channels] = lambda: {"telegram": tg}

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        await c.post("/auth/login", json={"email": "op@a.io", "password": PW})
        assert (await c.get("/org/notify")).status_code == 403
        await c.post("/auth/login", json={"email": "admin@a.io", "password": PW})
        cur: dict[str, Any] = (await c.get("/org/notify")).json()
        assert cur["source"] == "file" and [r["name"] for r in cur["rules"]] == ["ops"]
        assert cur["channels"] == {"telegram": True, "email": False}

        async def put(**change: Any) -> httpx.Response:
            body = {k: cur[k] for k in ("version", "rules", "quiet_hours", "quiet_min_severity", "summary_at")}
            return await c.put("/org/notify", json={**body, **change})

        boss = {"name": "boss", "channel": "telegram", "to": ["7"], "sites": ["GES02"], "escalate_after_min": 30}
        for rules, text in (
            ([boss, boss], "farklı"),
            ([{**boss, "to": ["a b"]}], "geçersiz alıcı"),
            ([{**boss, "sites": ["GES99"]}], "GES99"),
            ([{**boss, "to": []}], ""),
            ([{**boss, "hours": "7-9"}], ""),
        ):
            r = await put(rules=rules)
            assert r.status_code == 422 and text in r.text, r.text
        assert (await notifier.effective()).rules[0].name == "ops"  # nothing saved yet
        r = await put(rules=[*cur["rules"], boss], quiet_hours=None, summary_at="09:30")
        assert r.status_code == 200 and r.json()["source"] == "web" and r.json()["version"] == cur["version"] + 1
        assert (await put(rules=[])).status_code == 409  # started from the old version

        await notifier.tick()
        assert [x.name for x in notifier.policy.rules] == ["ops", "boss"] and notifier.policy.quiet_hours is None
        assert notifier.policy.max_attempts == 3  # not in the form: kept
        async with sf() as s, s.begin():
            await sync_fleet(s, fleet)  # fleet.yaml does not take over again
        assert len((await c.get("/org/notify")).json()["rules"]) == 2

        tg.sent.clear()
        assert (await c.post("/org/notify/test", json={"rule": "boss"})).json() == [
            {"to": "7", "ok": True, "error": None}
        ]
        assert [x[0] for x in tg.sent] == ["7"]
        tg.fail = True
        assert (await c.post("/org/notify/test", json={"rule": "boss"})).json()[0]["ok"] is False
        assert (await c.post("/org/notify/test", json={"rule": "x"})).status_code == 404
        log = (await c.get("/audit", params={"action": "org.notify_changed"})).json()["items"]
        assert log[0]["data"]["rules"] == "boss (telegram: 7)"

    async with sf() as s, s.begin():  # malformed rules in the DB: keep the last good ones
        org = await s.get(OrgRow, "demo")
        assert org is not None
        org.settings = {**org.settings, "notify": {"source": "web", "version": 9, "policy": {"rules": 5}}}
    tg.fail = False
    await notifier.tick()
    assert len(notifier.policy.rules) == 2
    await eng.dispose()
