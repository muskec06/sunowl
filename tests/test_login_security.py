"""Login security (ek/12, D-102): signing key, attempt limit, password change/reset, session revocation."""

import asyncio
from collections.abc import AsyncIterator

import asyncpg
import httpx
import pytest

from sunowl.api.admin import add_user, reset_password
from sunowl.api.app import create_app
from sunowl.api.security import temporary_password, verify_password
from sunowl.api.settings import Settings, effective_secret
from sunowl.api.throttle import PER_ACCOUNT, PER_ADDRESS, WINDOW_S, Throttle
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import UserRow
from sunowl.db.writer import plain_dsn

PW = "correct-horse-1"
NEW = "battery-staple-2"


def test_signing_key_is_never_a_known_one() -> None:
    good = "k" * 48
    assert effective_secret(Settings(jwt_secret=good, host="0.0.0.0")) == good
    for bad in ("", "short", "change-me-to-64-random-characters-xxxxxxxxxxxxxxxx"):
        with pytest.raises(ValueError, match="SUNOWL_JWT_SECRET"):
            create_app(Settings(jwt_secret=bad, host="0.0.0.0"))
        a, b = (effective_secret(Settings(jwt_secret=bad, host="127.0.0.1")) for _ in range(2))
        assert a != b and bad not in (a, b) and len(a) == 64  # loopback: random per process


def test_throttle_window_and_scope() -> None:
    now = [0.0]
    t = Throttle(lambda: now[0])
    assert all(t.attempt("a@x", "1") for _ in range(PER_ACCOUNT)) and not t.attempt("a@x", "1")
    assert t.first_refusal("a@x", "1") and not t.first_refusal("a@x", "1")
    assert t.attempt("a@x", "2")  # the real user elsewhere is not locked out
    now[0] = WINDOW_S + 1
    assert t.attempt("a@x", "1")
    t.success("a@x", "1")
    assert all(t.attempt(f"u{i}@x", "1") for i in range(PER_ADDRESS)) and not t.attempt("new@x", "1")
    for _ in range(100):  # correct logins never add up
        assert t.attempt("b@x", "3")
        t.success("b@x", "3")


def test_temporary_password() -> None:
    a, b = temporary_password(), temporary_password()
    assert a != b and len(a) == 17 and not set(a) & set("01oil")
    assert not verify_password(None, a)


@pytest.fixture
async def ctx(db_url: str) -> AsyncIterator[tuple[httpx.AsyncClient, httpx.AsyncClient, str]]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await add_user(s, email="admin@a.com", password=PW, org_id="a")
        await add_user(s, email="op@a.com", password=PW, org_id="a", role="operator")
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as one,
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as two,
    ):
        yield one, two, db_url


async def login(c: httpx.AsyncClient, pw: str = PW, email: str = "op@a.com") -> httpx.Response:
    c.cookies.clear()
    return await c.post("/auth/login", json={"email": email, "password": pw})


async def actions(url: str) -> list[str]:
    conn = await asyncpg.connect(plain_dsn(url))
    try:
        return [r["action"] for r in await conn.fetch("SELECT action FROM audit_log ORDER BY id")]
    finally:
        await conn.close()


async def test_attempt_limit(ctx: tuple[httpx.AsyncClient, httpx.AsyncClient, str]) -> None:
    c, _, url = ctx
    for email in ("op@a.com", "nobody@a.com"):  # same answers: the limit does not reveal which accounts exist
        assert [(await login(c, "wrong", email)).status_code for _ in range(PER_ACCOUNT)] == [401] * PER_ACCOUNT
        r = await login(c, PW, email)  # even the right password waits now
        assert r.status_code == 429 and r.json()["error"]["code"] == "too_many_attempts"
        assert (await login(c, PW, email)).status_code == 429
    assert (await login(c, email="admin@a.com")).status_code == 200
    assert (await actions(url)).count("auth.login_blocked") == 1


async def test_refresh_cookie_reaches_the_web_path_and_logout_revokes(
    ctx: tuple[httpx.AsyncClient, httpx.AsyncClient, str],
) -> None:
    c, other, _ = ctx
    r = await login(c)
    cookies = r.headers.get_list("set-cookie")
    assert any(x.startswith("sunowl_refresh=") and "Path=/;" in x + ";" and "HttpOnly" in x for x in cookies)
    assert (await login(other)).status_code == 200
    access, refresh = c.cookies["sunowl_access"], c.cookies["sunowl_refresh"]
    assert (await c.post("/auth/refresh")).status_code == 200
    renewed = c.cookies["sunowl_access"]
    assert (await c.post("/auth/logout")).status_code == 204
    c.cookies.clear()
    for token in (access, renewed):  # copies of the session's tokens are dead, before and after the refresh
        assert (await c.get("/auth/me", headers={"authorization": f"Bearer {token}"})).status_code == 401
    c.cookies.set("sunowl_refresh", refresh)
    assert (await c.post("/auth/refresh")).status_code == 401
    assert (await other.get("/auth/me")).status_code == 200  # another device stays signed in


async def test_change_password_ends_other_sessions(ctx: tuple[httpx.AsyncClient, httpx.AsyncClient, str]) -> None:
    c, other, url = ctx
    assert (await login(c)).status_code == (await login(other)).status_code == 200
    assert (await c.post("/auth/password", json={"current": "nope", "new": NEW})).status_code == 403
    assert (await c.post("/auth/password", json={"current": PW, "new": "short"})).status_code == 422
    assert (await c.post("/auth/password", json={"current": PW, "new": PW})).status_code == 422
    assert (await c.post("/auth/password", json={"current": PW, "new": NEW})).status_code == 200
    assert (await c.get("/auth/me")).status_code == 200  # this one goes on
    assert (await other.get("/auth/me")).status_code == 401
    assert (await other.post("/auth/refresh")).status_code == 401
    assert (await login(other)).status_code == 401 and (await login(other, NEW)).status_code == 200
    assert "auth.password_changed" in await actions(url)
    for _ in range(PER_ACCOUNT):
        assert (await c.post("/auth/password", json={"current": "nope", "new": PW})).status_code == 403
    assert (await c.post("/auth/password", json={"current": NEW, "new": PW})).status_code == 429


async def test_temporary_password_must_be_replaced(ctx: tuple[httpx.AsyncClient, httpx.AsyncClient, str]) -> None:
    c, other, url = ctx
    assert (await login(other)).status_code == 200
    eng = make_engine(url)
    async with session_factory(eng)() as s, s.begin():
        u = await s.get(UserRow, (await other.get("/auth/me")).json()["id"])
        assert u is not None
        temp = reset_password(s, u, actor="cli")
    await eng.dispose()
    assert (await other.get("/auth/me")).status_code == 401  # open sessions ended
    r = await login(c, temp)
    assert r.status_code == 200 and r.json()["password_change_required"] is True
    r = await c.get("/sites")
    assert r.status_code == 403 and "geçici" in r.json()["error"]["message"]
    r = await c.post("/auth/password", json={"current": temp, "new": NEW})
    assert r.status_code == 200 and r.json()["password_change_required"] is False
    assert (await c.get("/sites")).status_code == 200
    assert "user.password_reset" in await actions(url)


async def test_admin_resets_another_users_password(ctx: tuple[httpx.AsyncClient, httpx.AsyncClient, str]) -> None:
    c, admin, _ = ctx
    op = (await login(c)).json()["id"]
    me = (await login(admin, email="admin@a.com")).json()["id"]
    assert (await c.post(f"/users/{me}/password/reset")).status_code == 403  # admins only
    assert (await admin.post(f"/users/{me}/password/reset")).status_code == 409  # not yourself
    temp = (await admin.post(f"/users/{op}/password/reset")).json()["temporary_password"]
    assert (await c.get("/auth/me")).status_code == 401 and (await login(c)).status_code == 401
    assert (await login(c, temp)).json()["password_change_required"] is True


async def test_new_user_with_temporary_password_and_last_admin_rule(
    ctx: tuple[httpx.AsyncClient, httpx.AsyncClient, str],
) -> None:
    c, admin, _ = ctx
    me = (await login(admin, email="admin@a.com")).json()["id"]
    r = await admin.post("/users", json={"email": " New@A.com ", "role": "viewer", "name": "Yeni"})
    u = r.json()
    assert r.status_code == 201 and u["email"] == "new@a.com" and u["password_change_required"]
    assert (await login(c, u["temporary_password"], "new@a.com")).json()["password_change_required"] is True
    r = await admin.post("/users", json={"email": "own@a.com", "password": NEW})
    assert r.json()["temporary_password"] is None and not r.json()["password_change_required"]
    listed = {x["email"]: x for x in (await admin.get("/users")).json()}
    assert listed["new@a.com"]["password_change_required"] and "temporary_password" not in listed["new@a.com"]
    assert (await admin.put(f"/users/{u['id']}/active", json={"active": False})).json()["active"] is False
    assert (await admin.put(f"/users/{me}/role", json={"role": "viewer"})).status_code == 409
    assert (await admin.put(f"/users/{me}/active", json={"active": False})).status_code == 409
