import asyncio
import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import pytest

from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Org
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.sync import sync_fleet

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "gate_faz2.py"


def _gate() -> Any:
    spec = importlib.util.spec_from_file_location("gate_faz2", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["gate_faz2"] = mod
    spec.loader.exec_module(mod)
    return mod


async def test_authorization_matrix(db_url: str) -> None:
    """Every endpoint x role (anon/viewer/operator/admin/other org) without live data."""
    g = _gate()
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 2))
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        users, ids = await g.seed_users(s, "demo")
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as http,
    ):
        tokens = await g.login_tokens(http, users)
        site_list = (await http.get("/sites", headers={"Authorization": f"Bearer {tokens['admin']}"})).json()
        ids["site"] = site_list[0]["id"]
        devs = await http.get(f"/sites/{ids['site']}/devices", headers={"Authorization": f"Bearer {tokens['admin']}"})
        ids["dev"] = devs.json()[0]["id"]
        now = datetime.now(UTC)
        ids["t0"] = (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        ids["t1"] = now.isoformat().replace("+00:00", "Z")
        fails = await g.check_matrix(http, ids, tokens)
    assert fails == []


@pytest.mark.slow
async def test_gate_small_fleet() -> None:
    res = await _gate().run_gate(sites=2, inverters=5, duration_s=10, warmup_s=12)
    assert res["passed"], res
