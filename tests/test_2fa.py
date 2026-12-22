"""Two-factor authentication: TOTP algorithm, enrolment, two-step login, backup codes, lockout, org requirement."""

import asyncio
import base64
import time
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import httpx
import pytest
from fastapi.testclient import TestClient

from sunowl.api import totp
from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import plain_dsn

PW = "correct-horse-1"
RFC_SECRET = base64.b32encode(b"12345678901234567890").decode()


def test_totp_rfc6238_vectors_and_window() -> None:
    for t, code in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (2000000000, "279037")):
        assert totp.code_at(RFC_SECRET, totp.step_of(t)) == code
    now = 1111111109.0
    s = totp.step_of(now)
    assert totp.verify(RFC_SECRET, "081804", now=now) == s
    assert totp.verify(RFC_SECRET, "081 804", now=now + 30) == s  # previous step still accepted, spaces ignored
    assert totp.verify(RFC_SECRET, "081804", now=now + 90) is None  # too old
    assert totp.verify(RFC_SECRET, "081804", last_step=s, now=now) is None  # replay
    assert totp.verify(RFC_SECRET, "08180", now=now) is None and totp.verify(RFC_SECRET, "abcdef", now=now) is None
    sec = totp.new_secret()
    assert len(sec) == 32 and totp.verify(sec, totp.code_at(sec, totp.step_of(time.time()))) is not None
    uri = totp.otpauth_uri(sec, "a@b.io")
    assert uri.startswith("otpauth://totp/SunOwl%3Aa%40b.io?") and f"secret={sec}" in uri and "issuer=SunOwl" in uri
    codes = totp.new_backup_codes()
    assert len(set(codes)) == 10 and all(len(c) == 11 and c[5] == "-" for c in codes)
    hashes = [totp.hash_backup(c) for c in codes]
    rest = totp.use_backup(hashes, codes[3].upper().replace("-", " "))
    assert rest is not None and len(rest) == 9 and totp.use_backup(rest, codes[3]) is None


def now_code(secret: str, offset: int = 0) -> str:
    return totp.code_at(secret, totp.step_of(time.time()) + offset)


async def _sql(url: str, q: str, *args: Any) -> Any:
    conn = await asyncpg.connect(plain_dsn(url))
    try:
        return await conn.fetchval(q, *args)
    finally:
        await conn.close()


async def forget_step(url: str, email: str) -> None:
    """Let the same 30 s step be used again (tests log in several times within one step)."""
    await _sql(url, "UPDATE users SET totp_last_step = NULL WHERE email = $1", email)


async def _seed(url: str) -> None:
    await asyncio.to_thread(upgrade, url)
    eng = make_engine(url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))
        await add_user(s, email="admin@demo.io", password=PW, org_id="demo")
        await add_user(s, email="op@demo.io", password=PW, org_id="demo", role="operator")
        await add_user(s, email="viewer@demo.io", password=PW, org_id="demo", role="viewer")
    await eng.dispose()


@pytest.fixture
async def client(db_url: str) -> AsyncIterator[tuple[httpx.AsyncClient, str]]:
    await _seed(db_url)
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        yield c, db_url


def err(r: httpx.Response) -> str:
    return str(r.json()["error"]["message"])


async def enroll(c: httpx.AsyncClient, url: str, email: str) -> tuple[str, list[str]]:
    c.cookies.clear()
    assert (await c.post("/auth/login", json={"email": email, "password": PW})).status_code == 200
    r = await c.post("/auth/2fa/setup")
    assert r.status_code == 200
    secret = r.json()["secret"]
    assert (
        await c.post("/auth/2fa/enable", json={"code": "000000" if now_code(secret) != "000000" else "111111"})
    ).status_code == 403
    r = await c.post("/auth/2fa/enable", json={"code": now_code(secret)})
    assert r.status_code == 200, r.text
    await forget_step(url, email)
    return secret, r.json()["backup_codes"]


async def test_enrol_and_two_step_login(client: tuple[httpx.AsyncClient, str]) -> None:
    c, url = client
    secret, backup = await enroll(c, url, "op@demo.io")
    assert len(backup) == 10
    assert (await c.get("/auth/me")).json()["totp_enabled"] is True
    assert (await c.post("/auth/2fa/setup")).status_code == 409
    c.cookies.clear()
    r = await c.post("/auth/login", json={"email": "op@demo.io", "password": PW})
    assert r.status_code == 202 and r.json()["mfa_required"] is True and "sunowl_access" not in r.cookies
    tok = r.json()["mfa_token"]
    assert (await c.get("/sites")).status_code == 401  # no session yet
    assert (await c.get("/sites", headers={"authorization": f"Bearer {tok}"})).status_code == 401  # mfa token != access
    assert (await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": "12345x"})).status_code == 401
    r = await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": now_code(secret)})
    assert r.status_code == 200 and r.json()["email"] == "op@demo.io"
    assert (await c.get("/sites")).status_code == 200
    r = await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": now_code(secret)})
    assert r.status_code == 401  # replay of the same step
    # backup code: once
    r = await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": backup[0]})
    assert r.status_code == 200
    assert (await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": backup[0]})).status_code == 401
    assert (await c.post("/auth/login/2fa", json={"mfa_token": "x", "code": backup[1]})).status_code == 401
    # regenerate backup codes (needs a current code), old ones stop working
    await forget_step(url, "op@demo.io")
    r = await c.post("/auth/2fa/backup-codes", json={"code": now_code(secret)})
    assert r.status_code == 200 and set(r.json()["backup_codes"]).isdisjoint(backup)
    assert (await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": backup[1]})).status_code == 401
    # disable: password + code
    await forget_step(url, "op@demo.io")
    r = await c.post("/auth/2fa/disable", json={"password": "wrong-password", "code": now_code(secret)})
    assert r.status_code == 403
    assert (await c.post("/auth/2fa/disable", json={"password": PW, "code": now_code(secret)})).status_code == 204
    c.cookies.clear()
    assert (await c.post("/auth/login", json={"email": "op@demo.io", "password": PW})).status_code == 200
    audit = await _sql(url, "SELECT string_agg(action, ',' ORDER BY id) FROM audit_log WHERE target LIKE 'user:%'")
    assert "auth.2fa_enabled" in audit and "auth.2fa_failed" in audit and "auth.2fa_disabled" in audit


async def test_lockout_after_failures(client: tuple[httpx.AsyncClient, str]) -> None:
    c, url = client
    secret, _ = await enroll(c, url, "op@demo.io")
    c.cookies.clear()
    tok = (await c.post("/auth/login", json={"email": "op@demo.io", "password": PW})).json()["mfa_token"]
    wrong = "000000" if now_code(secret) not in ("000000",) else "999999"
    for _ in range(5):
        assert (await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": wrong})).status_code == 401
    r = await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": now_code(secret)})
    assert r.status_code == 401 and "15 dakika" in err(r)  # locked even with the right code
    await _sql(url, "UPDATE users SET mfa_locked_until = now() - interval '1 second' WHERE email = 'op@demo.io'")
    assert (await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": now_code(secret)})).status_code == 200


async def test_org_requirement_and_admin_reset(client: tuple[httpx.AsyncClient, str]) -> None:
    c, url = client
    assert (await c.post("/auth/login", json={"email": "admin@demo.io", "password": PW})).status_code == 200
    r = await c.put("/org/security", json={"require_2fa": True})
    assert r.status_code == 409 and "kendi hesabınızda" in err(r)
    secret, _ = await enroll(c, url, "admin@demo.io")
    r = await c.put("/org/security", json={"require_2fa": True})
    assert r.status_code == 200 and r.json()["require_2fa"] is True
    # operator without 2FA: signed in, but only the setup flow works
    c.cookies.clear()
    r = await c.post("/auth/login", json={"email": "op@demo.io", "password": PW})
    assert r.status_code == 200 and r.json()["mfa_setup_required"] is True
    assert (await c.get("/auth/me")).json()["mfa_setup_required"] is True
    r = await c.get("/sites")
    assert r.status_code == 403 and "kurulumu gerekli" in err(r)
    s2 = (await c.post("/auth/2fa/setup")).json()["secret"]
    assert (await c.post("/auth/2fa/enable", json={"code": now_code(s2)})).status_code == 200
    assert (await c.get("/sites")).status_code == 200
    assert (await c.get("/auth/me")).json()["mfa_setup_required"] is False
    r = await c.post("/auth/2fa/disable", json={"password": PW, "code": now_code(s2, 1)})
    assert r.status_code == 409  # required by the org
    # viewers are not affected
    c.cookies.clear()
    r = await c.post("/auth/login", json={"email": "viewer@demo.io", "password": PW})
    assert r.status_code == 200 and r.json()["mfa_setup_required"] is False
    assert (await c.get("/sites")).status_code == 200
    # admin resets the operator's 2FA (lost phone) -> setup required again
    c.cookies.clear()
    tok = (await c.post("/auth/login", json={"email": "admin@demo.io", "password": PW})).json()["mfa_token"]
    assert (await c.post("/auth/login/2fa", json={"mfa_token": tok, "code": now_code(secret)})).status_code == 200
    users = {u["email"]: u for u in (await c.get("/users")).json()}
    assert users["op@demo.io"]["totp_enabled"] is True
    assert (await c.post(f"/users/{users['admin@demo.io']['id']}/2fa/reset")).status_code == 409  # not yourself
    r = await c.post(f"/users/{users['op@demo.io']['id']}/2fa/reset")
    assert r.status_code == 200 and r.json()["totp_enabled"] is False
    c.cookies.clear()
    r = await c.post("/auth/login", json={"email": "op@demo.io", "password": PW})
    assert r.status_code == 200 and r.json()["mfa_setup_required"] is True


def test_live_stream_needs_2fa_setup(db_url: str) -> None:
    asyncio.run(_seed(db_url))
    asyncio.run(_sql(db_url, "UPDATE orgs SET require_2fa = true WHERE id = 'demo'"))
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    with TestClient(app) as tc:
        assert tc.post("/auth/login", json={"email": "op@demo.io", "password": PW}).status_code == 200
        try:
            with tc.websocket_connect("/ws") as ws:
                ws.receive_json()
            raise AssertionError("expected close")
        except Exception as e:  # WebSocketDisconnect
            assert getattr(e, "code", None) == 4401
        tc.cookies.clear()
        assert tc.post("/auth/login", json={"email": "viewer@demo.io", "password": PW}).status_code == 200
        with tc.websocket_connect("/ws") as ws:
            ws.send_json({"subscribe": [1]})
            assert ws.receive_json()["type"] == "snapshot"
