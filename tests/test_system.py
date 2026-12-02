"""Operations: process heartbeats, Prometheus /metrics, /system/health."""

import asyncio
import json
import re
import time
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import httpx
import pytest
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Org
from sunowl.db.backup import backup_status
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.heartbeat import Heartbeat, beat
from sunowl.db.migrate import upgrade
from sunowl.db.schema import GatewayHealthRow, GatewayRow
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import plain_dsn

PW = "correct-horse-1"
TOKEN = "m" * 40


async def _seed(url: str, tmp: Path) -> None:
    await asyncio.to_thread(upgrade, url)
    eng = make_engine(url)
    now = datetime.now(UTC)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        await add_user(s, email="admin@demo.io", password=PW, org_id="demo")
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        for org, ok in (("demo", True), ("zz", False)):
            gw = await s.scalar(select(GatewayRow.id).where(GatewayRow.org_id == org))
            assert gw
            s.add(
                GatewayHealthRow(
                    gateway_id=gw,
                    org_id=org,
                    ts=now,
                    connected=ok,
                    p95_ms=42.0,
                    error_rate=0.01,
                    last_ok_at=now - timedelta(seconds=5),
                    devices_online=2,
                )
            )
    await eng.dispose()
    (tmp / "sunowl-20261201-233000.dump").write_bytes(b"x")
    (tmp / "sunowl-20261201-233000.json").write_text(
        json.dumps(
            {
                "file": "sunowl-20261201-233000.dump",
                "created_at": (now - timedelta(hours=3)).isoformat(),
                "bytes": 1234,
                "sha256": "0" * 64,
                "schema_version": "0017",
                "counts": {"sites": 2},
                "seconds": 0.1,
            }
        )
    )
    (tmp / "last_verify.json").write_text(json.dumps({"file": "x", "ok": True, "problems": []}))
    await beat(url, "backup", backup_status(tmp, "02:30"), interval=60)
    await beat(url, "collector", {"gateways": 1}, org_id="demo")
    await beat(url, "collector", {"secret": "zz-internal"}, org_id="zz", instance="other:1")
    await beat(url, "schedule", {}, org_id="demo", instance="stale:1")
    conn = await asyncpg.connect(plain_dsn(url))
    try:  # an old heartbeat: down
        await conn.execute(
            "UPDATE service_heartbeats SET last_seen = now() - interval '10 minutes' WHERE instance = 'stale:1'"
        )
    finally:
        await conn.close()


@pytest.fixture
async def client(db_url: str, tmp_path: Path) -> AsyncIterator[httpx.AsyncClient]:
    await _seed(db_url, tmp_path)
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, metrics_token=TOKEN, heartbeat=False))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        yield c


def sample(text: str, name: str, **labels: str) -> float:
    for line in text.splitlines():
        if line.startswith(name + "{") or line.startswith(name + " "):
            lab = dict(re.findall(r'(\w+)="([^"]*)"', line.rsplit(" ", 1)[0])) if "{" in line else {}
            if all(lab.get(k) == v for k, v in labels.items()):
                return float(line.rsplit(" ", 1)[1])
    raise KeyError((name, labels))


async def test_metrics(client: httpx.AsyncClient) -> None:
    c = client
    assert (await c.get("/metrics")).status_code == 401
    assert (await c.get("/metrics", headers={"authorization": "Bearer nope"})).status_code == 401
    await c.post("/auth/login", json={"email": "admin@demo.io", "password": PW})
    for _ in range(3):
        assert (await c.get("/sites")).status_code == 200
    assert (await c.get("/sites/999999/summary")).status_code == 404
    r = await c.get("/metrics", headers={"authorization": f"Bearer {TOKEN}"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    t = r.text
    assert sample(t, "sunowl_http_requests_total", method="GET", route="/sites", status="2xx") == 3
    assert sample(t, "sunowl_http_requests_total", route="/sites/{site_id}/summary", status="4xx") == 1
    assert sample(t, "sunowl_http_request_duration_seconds_bucket", route="/sites", le="+Inf") == 3
    assert sample(t, "sunowl_service_up", service="backup") == 1
    assert sample(t, "sunowl_service_up", service="schedule") == 0
    assert sample(t, "sunowl_service_heartbeat_age_seconds", service="schedule") > 500
    assert sample(t, "sunowl_gateway_connected", org="demo") == 1
    assert sample(t, "sunowl_gateway_connected", org="zz") == 0
    assert sample(t, "sunowl_gateway_p95_ms", org="demo") == 42
    assert sample(t, "sunowl_devices", org="demo", status="unknown") == 2
    assert 3 * 3600 - 60 < sample(t, "sunowl_backup_age_seconds") < 3 * 3600 + 60
    assert sample(t, "sunowl_backup_verify_ok") == 1
    assert sample(t, "sunowl_db_size_bytes") > 0
    assert "# TYPE sunowl_http_requests_total counter" in t


async def test_metrics_disabled_without_token(db_url: str, tmp_path: Path) -> None:
    await _seed(db_url, tmp_path)
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        assert (await c.get("/metrics", headers={"authorization": "Bearer "})).status_code == 404


async def test_system_health(client: httpx.AsyncClient) -> None:
    c = client
    await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})
    assert (await c.get("/system/health")).status_code == 403
    c.cookies.clear()
    await c.post("/auth/login", json={"email": "admin@demo.io", "password": PW})
    h = (await c.get("/system/health")).json()
    svc = {(s["service"], s["instance"].split(":")[0]): s for s in h["services"]}
    assert ("collector", "other") not in svc and "zz-internal" not in json.dumps(h)  # other org's process
    assert svc[("schedule", "stale")]["up"] is False
    assert any(s["service"] == "collector" and s["up"] for s in h["services"])
    assert [g["gateway"] for g in h["gateways"]] == ["GES01-GW1"] and h["gateways"][0]["connected"] is True
    assert h["backup"]["file"] == "sunowl-20261201-233000.dump" and h["backup"]["verify_ok"] is True
    assert h["backup"]["count"] == 1 and h["devices"] == {"unknown": 2} and h["db_bytes"] > 0


def test_heartbeat_thread(db_url: str) -> None:
    asyncio.run(asyncio.to_thread(upgrade, db_url))
    hb = Heartbeat(db_url, "rollup", org_id="demo", interval=0.2, info=lambda: {"n": time.monotonic()}).start()

    async def rows() -> list[tuple[str, str]]:
        conn = await asyncpg.connect(plain_dsn(db_url))
        try:
            return [(r["service"], r["info"]) for r in await conn.fetch("SELECT service, info FROM service_heartbeats")]
        finally:
            await conn.close()

    deadline = time.monotonic() + 5
    first: list[tuple[str, str]] = []
    while time.monotonic() < deadline and not first:
        first = asyncio.run(rows())
        time.sleep(0.05)
    time.sleep(0.5)
    second = asyncio.run(rows())
    hb.stop()
    assert first and first[0][0] == "rollup" and len(second) == 1  # one row per instance, updated in place
    assert json.loads(second[0][1])["n"] > json.loads(first[0][1])["n"]
