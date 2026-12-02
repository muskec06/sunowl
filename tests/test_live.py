import asyncio
import json
import time

import asyncpg
from fastapi.testclient import TestClient
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.live import delta
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Org
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import plain_dsn

PW = "correct-horse-1"


def test_delta_only_changed_fields() -> None:
    assert delta(None, {"a": 1}) == {"a": 1}
    assert delta({"a": 1, "b": 2}, {"a": 1, "b": 3}) == {"b": 3}
    assert delta({"a": 1}, {"a": 1}) == {}


async def _seed(db_url: str) -> dict[str, int]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 2))
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        await add_user(s, email="a@demo.io", password=PW, org_id="demo")
        site = await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "demo", SiteRow.code == "GES01"))
        zsite = await s.scalar(select(SiteRow.id).where(SiteRow.org_id == "zz"))
    await eng.dispose()
    return {"site": site or 0, "zsite": zsite or 0}


async def _set_status(db_url: str, dev: int, power: float) -> None:
    conn = await asyncpg.connect(plain_dsn(db_url))
    try:
        await conn.execute(
            """INSERT INTO device_status (device_id, org_id, status, last_seen, consecutive_failures, last_values)
            VALUES ($1, 'demo', 'online', now(), 0, $2::jsonb)
            ON CONFLICT (device_id) DO UPDATE SET last_values = EXCLUDED.last_values, last_seen = EXCLUDED.last_seen""",
            dev,
            json.dumps({"ac_power_w": power, "energy_day_wh": 10.0}),
        )
        await conn.execute("SELECT pg_notify('live', $1)", json.dumps({"org": "demo", "devices": [dev]}))
    finally:
        await conn.close()


def _first_device_of_site(db_url: str, site: int) -> int:
    async def q() -> int:
        conn = await asyncpg.connect(plain_dsn(db_url))
        try:
            return await conn.fetchval(
                "SELECT d.id FROM devices d JOIN gateways g ON g.id = d.gateway_id WHERE g.site_id = $1 ORDER BY d.id",
                site,
            )
        finally:
            await conn.close()

    return asyncio.run(q())


def test_ws_snapshot_and_delta(db_url: str) -> None:
    ids = asyncio.run(_seed(db_url))
    dev = _first_device_of_site(db_url, ids["site"])
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    with TestClient(app) as tc:
        # unauthenticated -> closed
        try:
            with tc.websocket_connect("/ws") as ws:
                ws.receive_json()
            raise AssertionError("expected close")
        except Exception as e:  # WebSocketDisconnect
            assert getattr(e, "code", None) == 4401
        r = tc.post("/auth/login", json={"email": "a@demo.io", "password": PW})
        assert r.status_code == 200
        with tc.websocket_connect("/ws") as ws:
            ws.send_json({"subscribe": "x"})
            assert ws.receive_json()["type"] == "error"
            # other org's site is silently dropped
            ws.send_json({"subscribe": [ids["site"], ids["zsite"]]})
            snap = ws.receive_json()
            assert snap["type"] == "snapshot" and snap["sites"] == [ids["site"]]
            assert len(snap["devices"]) == 2 and snap["devices"][str(dev)]["status"] == "unknown"
            assert snap["devices"][str(dev)]["site_id"] == ids["site"]
            time.sleep(0.3)  # let the hub's LISTEN connection come up
            asyncio.run(_set_status(db_url, dev, 1234.0))
            msg = ws.receive_json()
            assert msg["type"] == "delta"
            d = msg["devices"][str(dev)]
            assert d["ac_power_w"] == 1234.0 and d["status"] == "online"
            assert "temp_inverter_c" not in d  # unchanged (None -> None) fields are not sent
            asyncio.run(_set_status(db_url, dev, 1300.0))
            d2 = ws.receive_json()["devices"][str(dev)]
            assert (
                d2["ac_power_w"] == 1300.0 and "status" not in d2 and "energy_day_wh" not in d2 and "site_id" not in d2
            )
