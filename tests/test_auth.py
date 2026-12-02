import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.security import create_token, decode_token, hash_password, verify_password
from sunowl.api.settings import Settings
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade

PW = "correct-horse-1"
SECRET = "test-secret-0123456789abcdef0123456789"
S = "s" * 32


@pytest.fixture
async def ctx(db_url: str) -> AsyncIterator[tuple[httpx.AsyncClient, dict[str, int]]]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    ids: dict[str, int] = {}
    async with session_factory(eng)() as s, s.begin():
        ids["admin"] = (await add_user(s, email="Admin@A.com", password=PW, org_id="a", role="viewer")).id
        ids["op"] = (await add_user(s, email="op@a.com", password=PW, org_id="a", role="operator")).id
        ids["viewer"] = (await add_user(s, email="v@a.com", password=PW, org_id="a", role="viewer")).id
        ids["other"] = (await add_user(s, email="b@b.com", password=PW, org_id="b", role="admin")).id
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret=SECRET))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            yield c, ids


async def _login(c: httpx.AsyncClient, email: str) -> None:
    c.cookies.clear()
    r = await c.post("/auth/login", json={"email": email, "password": PW})
    assert r.status_code == 200, r.text


def test_password_and_tokens() -> None:
    h = hash_password(PW)
    assert verify_password(h, PW) and not verify_password(h, "nope") and not verify_password(None, PW)
    with pytest.raises(ValueError):
        hash_password("short")
    t = create_token(S, 1, "a", "admin", "access")
    assert decode_token(S, t, "access")["org"] == "a"  # type: ignore[index]
    assert decode_token(S, t, "refresh") is None and decode_token("x" * 32, t, "access") is None
    old = create_token(S, 1, "a", "admin", "access", now=datetime.now(UTC) - timedelta(hours=1))
    assert decode_token(S, old, "access") is None


async def test_login_me_refresh_logout(ctx: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, ids = ctx
    assert (await c.get("/auth/me")).status_code == 401
    r = await c.post("/auth/login", json={"email": "admin@a.com", "password": "wrong-pass"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"
    await _login(c, "ADMIN@a.com")
    me = (await c.get("/auth/me")).json()
    assert me["role"] == "admin" and me["id"] == ids["admin"]  # first user of org forced to admin
    assert (await c.post("/auth/refresh")).status_code == 200
    assert (await c.post("/auth/logout")).status_code == 204
    c.cookies.clear()
    assert (await c.get("/auth/me")).status_code == 401


async def test_bearer_header(ctx: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, ids = ctx
    tok = create_token(SECRET, ids["op"], "a", "operator", "access")
    r = await c.get("/auth/me", headers={"authorization": f"Bearer {tok}"})
    assert r.status_code == 200 and r.json()["email"] == "op@a.com"
    forged = create_token(SECRET, ids["op"], "b", "operator", "access")  # org claim mismatch
    assert (await c.get("/auth/me", headers={"authorization": f"Bearer {forged}"})).status_code == 401


async def test_roles_and_org_isolation(ctx: tuple[httpx.AsyncClient, dict[str, int]]) -> None:
    c, ids = ctx
    await _login(c, "v@a.com")
    assert (await c.get("/users")).status_code == 403
    assert (await c.get(f"/users/{ids['viewer']}")).status_code == 200
    assert (await c.get(f"/users/{ids['op']}")).status_code == 403
    assert (await c.get(f"/users/{ids['other']}")).status_code == 404  # other org: invisible

    await _login(c, "admin@a.com")
    users = (await c.get("/users")).json()
    assert {u["email"] for u in users} == {"admin@a.com", "op@a.com", "v@a.com"}
    assert (await c.get(f"/users/{ids['other']}")).status_code == 404
    assert (await c.put(f"/users/{ids['other']}/role", json={"role": "viewer"})).status_code == 404
    r = await c.put(f"/users/{ids['viewer']}/role", json={"role": "operator"})
    assert r.status_code == 200 and r.json()["role"] == "operator"
    assert (await c.put(f"/users/{ids['viewer']}/role", json={"role": "god"})).status_code == 422

    await _login(c, "b@b.com")
    assert {u["email"] for u in (await c.get("/users")).json()} == {"b@b.com"}
