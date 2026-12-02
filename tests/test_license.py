"""Installation licence (D-085): Ed25519 signature, grace -> read-only policy and where it is enforced."""

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import update
from typer.testing import CliRunner

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.cli import app as cli
from sunowl.control.commands import CommandRequest, CommandType, Target
from sunowl.control.service import PermissionDenied, create_command
from sunowl.core import license as lic
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.license import install_license, is_release, license_status
from sunowl.db.migrate import upgrade
from sunowl.db.orgs import OrgLimitError
from sunowl.db.schema import LicenseRow
from sunowl.db.sync import sync_fleet

PW = "correct-horse-1"
NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
KEY = Ed25519PrivateKey.generate()


def data(max_mwp: float = 10, expires: date = date(2027, 12, 31)) -> lic.LicenseData:
    return lic.LicenseData(
        id="L-1", licensee="Demo Enerji", max_mwp=max_mwp, issued_at=date(2026, 12, 1), expires_at=expires
    )


def test_sign_parse_and_tamper() -> None:
    pub = KEY.public_key()
    text = lic.sign(data(), KEY)
    assert text.startswith("SUNOWL1.") and lic.parse(text, [pub]) == data()
    other = Ed25519PrivateKey.generate().public_key()
    assert lic.parse(text, [other, pub]) == data()  # any trusted key
    with pytest.raises(lic.LicenseError, match="imza"):
        lic.parse(text, [other])
    forged = lic.sign(data(max_mwp=1000), Ed25519PrivateKey.generate())  # customer-made key
    with pytest.raises(lic.LicenseError, match="imza"):
        lic.parse(forged, [pub])
    p, body, sig = text.split(".")
    tampered = ".".join((p, lic._b64(lic._unb64(body).replace(b'"max_mwp":10', b'"max_mwp":99')), sig))
    with pytest.raises(lic.LicenseError, match="imza"):
        lic.parse(tampered, [pub])
    for junk in ("", "abc", "SUNOWL2.a.b", "SUNOWL1.!!.??"):
        with pytest.raises(lic.LicenseError):
            lic.parse(junk, [pub])
    pem, line = lic.keygen()
    assert lic.public_line(lic.load_private(pem).public_key()) == line


def test_evaluate_policy() -> None:
    ev = lic.evaluate
    fs = NOW - timedelta(days=1)
    assert ev(None, usage_mwp=1, now=NOW, first_seen=fs, over_since=None, enforced=False).state is lic.State.UNENFORCED
    st = ev(None, usage_mwp=1, now=NOW, first_seen=fs, over_since=None)
    assert st.state is lic.State.GRACE and st.problems == ["missing"] and st.grace_until == fs + lic.GRACE
    st = ev(None, usage_mwp=1, now=NOW, first_seen=NOW - timedelta(days=15), over_since=None, error="x")
    assert st.state is lic.State.READONLY and st.problems == ["invalid"] and not st.writes_allowed
    assert ev(data(), usage_mwp=5, now=NOW, first_seen=fs, over_since=None).state is lic.State.VALID
    st = ev(data(expires=date(2026, 12, 20)), usage_mwp=5, now=NOW, first_seen=fs, over_since=None)
    assert st.state is lic.State.VALID and st.warnings == ["expiring"]
    exp = data(expires=date(2026, 11, 25))  # valid through 25th; grace until 26th + 14 d = Dec 10
    st = ev(exp, usage_mwp=5, now=NOW, first_seen=fs, over_since=None)
    assert st.state is lic.State.GRACE and st.problems == ["expired"]
    assert st.grace_until == datetime(2026, 12, 10, tzinfo=UTC)
    assert ev(exp, usage_mwp=5, now=datetime(2026, 12, 10, tzinfo=UTC), first_seen=fs, over_since=None).state is (
        lic.State.READONLY
    )
    st = ev(data(max_mwp=4), usage_mwp=5, now=NOW, first_seen=fs, over_since=NOW - timedelta(days=3))
    assert st.state is lic.State.GRACE and st.problems == ["over_capacity"]
    st = ev(data(max_mwp=4), usage_mwp=5, now=NOW, first_seen=fs, over_since=NOW - timedelta(days=20))
    assert st.state is lic.State.READONLY
    assert is_release("reset_power", None) and is_release("set_power", {"pct": 100})
    assert not is_release("set_power", {"pct": 99.5}) and not is_release("remote_off", None)


@pytest.fixture
def keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lic, "trusted_keys", lambda: [KEY.public_key()])


async def _seed(url: str) -> None:
    await asyncio.to_thread(upgrade, url)
    eng = make_engine(url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(1, 2))  # 55.2 kW
        await add_user(s, email="admin@demo.io", password=PW, org_id="demo")
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
    await eng.dispose()


async def _set(url: str, **values: object) -> None:
    eng = make_engine(url)
    async with session_factory(eng)() as s, s.begin():
        await s.execute(update(LicenseRow).where(LicenseRow.id == 1).values(**values))
    await eng.dispose()


@pytest.fixture
async def client(db_url: str, keys: None) -> AsyncIterator[httpx.AsyncClient]:
    await _seed(db_url)
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32, heartbeat=False))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c,
    ):
        yield c


async def test_api_readonly_and_release(client: httpx.AsyncClient, db_url: str) -> None:
    c = client
    await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})
    st = (await c.get("/license/status")).json()
    assert st["state"] == "grace" and st["problems"] == ["missing"] and st["writes_allowed"]
    assert st["license"] is None and st["usage_mwp"] is None  # details: admins only
    c.cookies.clear()
    await c.post("/auth/login", json={"email": "admin@demo.io", "password": PW})
    site = (await c.get("/sites")).json()[0]["id"]
    set50 = {"cmd_type": "set_power", "target": {"site_id": site}, "pct": 50}
    assert (await c.post("/commands", json=set50)).status_code == 201  # grace: still allowed

    await _set(db_url, first_seen=datetime.now(UTC) - timedelta(days=15))
    st = (await c.get("/license/status")).json()
    assert st["state"] == "readonly" and not st["writes_allowed"] and st["usage_mwp"] == pytest.approx(0.055, abs=1e-3)
    r = await c.post("/commands", json=set50)
    assert r.status_code == 403 and "lisans" in r.json()["error"]["message"]
    for body in (
        {"cmd_type": "reset_power", "target": {"site_id": site}},
        {"cmd_type": "set_power", "target": {"site_id": site}, "pct": 100},
    ):
        assert (await c.post("/commands", json=body)).status_code == 201  # lifting limits stays possible
    rule = {"kind": "price", "name": "neg", "spec": {"tiers": [{"max_price": 0, "pct": 0}], "hysteresis": 20}}
    assert (await c.post("/curtail/rules", json=rule)).status_code == 403
    assert (await c.put(f"/sites/{site}/auto-curtail", json={"enabled": True})).status_code == 403
    assert (await c.get("/sites")).status_code == 200 and (await c.get("/commands")).status_code == 200  # monitoring

    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await install_license(s, lic.sign(data(), KEY), actor="test")
    await eng.dispose()
    st = (await c.get("/license/status")).json()
    assert st["state"] == "valid" and st["license"]["licensee"] == "Demo Enerji" and st["days_left"] > 300
    assert (await c.post("/commands", json=set50)).status_code == 201
    assert (await c.post("/curtail/rules", json=rule)).status_code == 201


async def test_capacity_and_config_growth(db_url: str, keys: None) -> None:
    await _seed(db_url)
    eng = make_engine(db_url)
    sessions = session_factory(eng)
    try:
        async with sessions() as s, s.begin():
            with pytest.raises(lic.LicenseError, match="imza"):
                await install_license(s, lic.sign(data(), Ed25519PrivateKey.generate()))
            await install_license(s, lic.sign(data(max_mwp=0.05), KEY))
            st = await license_status(s)
            assert st.state is lic.State.GRACE and st.problems == ["over_capacity"]
        async with sessions() as s, s.begin():
            row = await s.get(LicenseRow, 1)
            assert row is not None and row.over_since is not None
            row.over_since -= timedelta(days=15)
        req = CommandRequest(cmd_type=CommandType.REMOTE_OFF, target=Target(devices=(1,)))
        async with sessions() as s, s.begin():
            assert (await license_status(s)).state is lic.State.READONLY
            with pytest.raises(PermissionDenied, match="lisans"):
                await create_command(s, org_id="demo", actor="a", role="admin", req=req)
        with pytest.raises(OrgLimitError, match="kurulu güç"):
            async with sessions() as s, s.begin():
                await sync_fleet(s, sim_fleet(1, 3))
        async with sessions() as s, s.begin():
            await sync_fleet(s, sim_fleet(1, 1))  # shrinking is always allowed
            st = await license_status(s)
            assert st.state is lic.State.VALID
            row = await s.get(LicenseRow, 1)
            assert row is not None and row.over_since is None
    finally:
        await eng.dispose()


def test_cli_keygen_issue(tmp_path: Path) -> None:
    r = CliRunner()
    key = tmp_path / "vendor.pem"
    out = r.invoke(cli, ["license", "keygen", "--out", str(key)])
    assert out.exit_code == 0 and key.stat().st_mode & 0o777 == 0o600
    pub_line = out.output.strip().splitlines()[-1].split(": ")[1]
    assert r.invoke(cli, ["license", "keygen", "--out", str(key)]).exit_code == 1  # never overwrite
    out = r.invoke(
        cli, ["license", "issue", "--key", str(key), "--licensee", "X", "--max-mwp", "12.5", "--expires", "2027-06-30"]
    )
    assert out.exit_code == 0
    pub = lic.load_private(key.read_bytes()).public_key()
    assert lic.public_line(pub) == pub_line
    d = lic.parse(out.output.strip(), [pub])
    assert d.licensee == "X" and d.max_mwp == 12.5 and d.expires_at == date(2027, 6, 30)


def test_packaged_keys_file_has_no_private_material() -> None:
    text = lic.KEYS_FILE.read_text()
    assert "PRIVATE" not in text
    lic.trusted_keys()  # parses
