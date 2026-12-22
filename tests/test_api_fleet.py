import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Org
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import (
    CommandRow,
    CurtailmentRow,
    DeviceRow,
    DeviceStatusRow,
    EventRow,
    GatewayHealthRow,
    MeasurementRow,
    SiteRow,
)
from sunowl.db.sync import sync_fleet

PW = "correct-horse-1"
T0 = datetime(2026, 6, 21, 6, 0, tzinfo=UTC)


@pytest.fixture
async def api(db_url: str) -> AsyncIterator[tuple[httpx.AsyncClient, dict[str, int]]]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    ids: dict[str, int] = {}
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 3))
        other = sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")})
        await sync_fleet(s, other)
        await add_user(s, email="a@demo.io", password=PW, org_id="demo")
        await add_user(s, email="z@zz.io", password=PW, org_id="zz")
        ids["site"] = (await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "demo", SiteRow.code == "GES01"))) or 0
        ids["zsite"] = (await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "zz"))) or 0
        devs = list(await s.scalars(select(DeviceRow).where(DeviceRow.org_id == "demo").order_by(DeviceRow.id)))
        ids["dev"] = devs[0].id
        ids["zdev"] = (await s.scalar(select(DeviceRow.id).where(DeviceRow.org_id == "zz"))) or 0
        for i, d in enumerate(devs[:3]):
            s.add(
                DeviceStatusRow(
                    device_id=d.id,
                    org_id="demo",
                    status="online" if i < 2 else "offline",
                    last_seen=T0,
                    consecutive_failures=0,
                    last_values={"ac_power_w": 1000.0 * (i + 1), "energy_day_wh": 500.0},
                    static_info={"serial_number": f"SN{i}"},
                )
            )
        for m in range(24 * 60):  # one day of 1-minute data for device 0
            s.add(
                MeasurementRow(
                    ts=T0 + timedelta(minutes=m),
                    device_id=devs[0].id,
                    org_id="demo",
                    ac_power_w=float(m),
                    energy_total_wh=1000.0 + m,
                    extra={"x_pt100_c": 20.0},
                )
            )
        for k in range(5):
            s.add(
                EventRow(
                    org_id="demo",
                    ts=T0 + timedelta(minutes=k),
                    site_id=ids["site"],
                    device_id=devs[0].id,
                    kind="alarm" if k < 2 else "comm",
                    severity="warning",
                    message=f"e{k}",
                    cleared_at=None if k == 0 else T0,
                )
            )
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        r = await c.post("/auth/login", json={"email": "a@demo.io", "password": PW})
        assert r.status_code == 200
        yield c, ids


async def test_sites_and_summary(api: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, ids = api
    sites = (await c.get("/sites")).json()
    assert [s["code"] for s in sites] == ["GES01", "GES02"]
    s = (await c.get(f"/sites/{ids['site']}/summary")).json()
    assert s["devices"] == 3 and s["online"] == 2 and s["offline"] == 1 and s["unknown"] == 0
    assert s["power_w"] == 3000.0 and s["energy_today_wh"] == 1500.0 and s["active_alarms"] == 1
    assert s["worst_alarm"] == "warning" and s["curtailed"] == 0 and s["curtail_min_pct"] is None
    assert (await c.get(f"/sites/{ids['zsite']}/summary")).status_code == 404
    assert (await c.get("/sites/999999/summary")).status_code == 404


async def test_summary_shows_live_curtailment_only(db_url: str, api: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, ids = api
    now = datetime.now(UTC)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        devs = list(await s.scalars(select(DeviceRow.id).where(DeviceRow.org_id == "demo").order_by(DeviceRow.id)))[:3]
        rows = [
            ("dynamic", 30.0, now),
            ("permanent", 60.0, now - timedelta(days=2)),  # stays on the device until reset
            ("dynamic", 10.0, now - timedelta(hours=1)),  # not refreshed: the inverter is back at 100 %
        ]
        for dev, (mode, pct, at) in zip(devs, rows, strict=True):
            s.add(
                CurtailmentRow(
                    device_id=dev, org_id="demo", site_id=ids["site"], mode=mode, pct=pct, set_at=at, refreshed_at=at
                )
            )
        s.add(
            EventRow(
                org_id="demo",
                ts=now,
                site_id=ids["site"],
                kind="alarm",
                severity="critical",
                message="x",
                cleared_at=None,
            )
        )
    await eng.dispose()
    r = (await c.get(f"/sites/{ids['site']}/summary")).json()
    assert (r["curtailed"], r["curtail_min_pct"], r["curtail_max_pct"]) == (2, 30, 60)
    assert r["worst_alarm"] == "critical" and r["active_alarms"] == 2


async def test_devices(api: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, ids = api
    devs = (await c.get(f"/sites/{ids['site']}/devices")).json()
    assert len(devs) == 3 and devs[0]["status"] == "online" and devs[0]["last_values"] is None
    d = (await c.get(f"/devices/{ids['dev']}")).json()
    assert d["static_info"] == {"serial_number": "SN0"} and d["gateway"] == "GES01-GW1"
    assert (await c.get(f"/devices/{ids['zdev']}")).status_code == 404


async def test_series(api: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, ids = api
    url = f"/devices/{ids['dev']}/series"

    def q(start: datetime, end: datetime, **kw: str) -> dict[str, str]:
        return {"point": "ac_power_w", "from": start.isoformat(), "to": end.isoformat(), **kw}

    r = (await c.get(url, params=q(T0, T0 + timedelta(hours=1)))).json()
    assert r["bucket"] == "raw" and len(r["points"]) == 60 and r["unit"] == "W"
    r = (await c.get(url, params=q(T0, T0 + timedelta(days=1)))).json()
    assert r["bucket"] == "5m" and len(r["points"]) == 288 and r["points"][0][1] == pytest.approx(2.0)
    r = (await c.get(url, params=q(T0, T0 + timedelta(days=1), bucket="1h") | {"point": "energy_total_wh"})).json()
    assert r["points"][0][1] == 1059.0  # counters use max
    r = (await c.get(url, params=q(T0, T0 + timedelta(hours=2)) | {"point": "x_pt100_c"})).json()
    assert r["points"][0][1] == 20.0  # extra jsonb point
    bad = await c.get(url, params=q(T0, T0 + timedelta(days=365), bucket="5m"))
    assert bad.status_code == 422 and "en fazla" in bad.json()["error"]["message"]
    assert (await c.get(url, params=q(T0 + timedelta(hours=1), T0))).status_code == 422
    naive = {"point": "ac_power_w", "from": "2026-06-21T06:00:00", "to": "2026-06-21T07:00:00"}
    assert (await c.get(url, params=naive)).status_code == 422
    assert (await c.get(f"/devices/{ids['zdev']}/series", params=q(T0, T0 + timedelta(hours=1)))).status_code == 404


async def test_events_paging(api: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, _ = api
    p1 = (await c.get("/events", params={"limit": 2})).json()
    assert [e["message"] for e in p1["items"]] == ["e4", "e3"] and p1["next_before_id"]
    p2 = (await c.get("/events", params={"limit": 10, "before_id": p1["next_before_id"]})).json()
    assert [e["message"] for e in p2["items"]] == ["e2", "e1", "e0"] and p2["next_before_id"] is None
    act = (await c.get("/events", params={"kind": "alarm", "active": "true"})).json()
    assert [e["message"] for e in act["items"]] == ["e0"]
    assert json.dumps(p1)  # serialisable


async def test_site_gateways_and_power(api: tuple[httpx.AsyncClient, dict[str, int]], db_url: str) -> None:
    c, ids = api
    gws = (await c.get(f"/sites/{ids['site']}/gateways")).json()
    assert [g["code"] for g in gws] == ["GES01-GW1"] and gws[0]["connected"] is None  # no health report yet
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        s.add(
            GatewayHealthRow(
                gateway_id=gws[0]["gateway_id"],
                org_id="demo",
                ts=T0,
                connected=True,
                p50_ms=40.0,
                p95_ms=55.0,
                error_rate=0.01,
                fast_round_s=4.5,
                last_ok_at=T0,
                devices_online=3,
                requests=100,
            )
        )
    await eng.dispose()
    g = (await c.get(f"/sites/{ids['site']}/gateways")).json()[0]
    assert g["connected"] is True and g["p95_ms"] == 55.0 and g["devices_online"] == 3

    t1 = T0 + timedelta(hours=1)
    params = {"from": T0.isoformat(), "to": t1.isoformat()}
    r = (await c.get(f"/sites/{ids['site']}/power", params=params)).json()
    assert r["bucket"] == "5m" and r["unit"] == "W" and len(r["points"]) == 12
    assert r["points"][0][1] == 2.0 and r["points"][1][1] == 7.0  # avg of minutes 0..4, 5..9
    day = (
        await c.get(
            f"/sites/{ids['site']}/power", params={"from": T0.isoformat(), "to": (T0 + timedelta(days=1)).isoformat()}
        )
    ).json()
    assert len(day["points"]) == 288
    assert (await c.get(f"/sites/{ids['zsite']}/power", params=params)).status_code == 404
    assert (await c.get(f"/sites/{ids['zsite']}/gateways")).status_code == 404
    bad = await c.get(f"/sites/{ids['site']}/power", params={"from": "2026-06-21T00:00:00", "to": t1.isoformat()})
    assert bad.status_code == 422


async def test_device_setpoint(api: tuple[httpx.AsyncClient, dict[str, int]], db_url: str) -> None:
    c, ids = api
    sp = (await c.get(f"/devices/{ids['dev']}/setpoint")).json()
    assert sp["target_pct"] is None and sp["actual_pct"] is None
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        for pct in (80, 60):
            s.add(
                CommandRow(
                    org_id="demo",
                    requested_by="a@demo.io",
                    device_id=ids["dev"],
                    cmd_type="set_power",
                    target={"devices": [ids["dev"]]},
                    params={"pct": pct},
                )
            )
        st = await s.get(DeviceStatusRow, ids["dev"])
        assert st is not None
        st.last_values = {**(st.last_values or {}), "active_power_limit_pct": 60.0}
    await eng.dispose()
    sp = (await c.get(f"/devices/{ids['dev']}/setpoint")).json()
    assert sp["target_pct"] == 60 and sp["target_status"] == "requested" and sp["actual_pct"] == 60.0
    assert sp["actual_at"] is not None
    assert (await c.get(f"/devices/{ids['zdev']}/setpoint")).status_code == 404


async def test_profile_enums(api: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, _ = api
    e = (await c.get("/profiles/abb_trio_gt05/enums")).json()
    assert e["state"]["6"] == "Run" and e["alarm"]["0"] == "No Alarm" and "dc1_state" in e
    tr = (await c.get("/profiles/abb_trio_gt05/enums", params={"lang": "tr"})).json()
    assert tr["state"]["6"] == "Çalışıyor" and tr["alarm"]["38"] == "İzolasyon direnci düşük (E025)"
    assert set(tr["alarm"]) == set(e["alarm"]) and tr["x_reactive_mode"]["0"] == "Sabit cos φ"
    assert (await c.get("/profiles/nope/enums")).status_code == 404
    s = (await c.get("/profiles/abb_trio_gt05/strings")).json()
    assert len(s) == 10 and s["1A"] == "string1_current_a" and s["2E"] == "string10_current_a"
    assert (await c.get("/profiles/nope/strings")).status_code == 404


async def test_requires_login(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    app = create_app(Settings(database_url=db_url))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        for path in ("/sites", "/events", "/devices/1"):
            assert (await c.get(path)).status_code == 401
