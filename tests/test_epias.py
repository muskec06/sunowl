"""EPİAŞ PTF client (D-088): CAS TGT, ticket reuse/renewal, request format, parsing - no network (MockTransport)."""

import json
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from pydantic import SecretStr
from typer.testing import CliRunner

from sunowl.cli import app as cli
from sunowl.prices.epias import MCP_PATH, EpiasAuthError, EpiasProvider, EpiasSecrets, local_midnight, parse_mcp
from sunowl.prices.provider import PriceUnavailable, day_hours

D = date(2026, 6, 21)
SAMPLE = json.loads((Path(__file__).parent / "fixtures" / "epias_mcp_2026-06-21.json").read_text())
PW = "s3cret-pw"


def secrets() -> EpiasSecrets:
    return EpiasSecrets(username="ops@example.com", password=SecretStr(PW))


class Fake:
    """Minimal CAS + Transparency service. ``mcp`` decides each MCP answer from (request, tgt)."""

    def __init__(self, mcp: Callable[[httpx.Request], httpx.Response] | None = None, cas_status: int = 201) -> None:
        self.calls: list[httpx.Request] = []
        self.issued = 0
        self.valid: set[str] = set()
        self.cas_status = cas_status
        self.mcp = mcp or (lambda r: httpx.Response(200, json=SAMPLE))

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.calls.append(r)
        if r.url.path == "/cas/v1/tickets":
            if self.cas_status != 201:
                return httpx.Response(self.cas_status, text="Unauthorized")
            self.issued += 1
            tgt = f"TGT-{self.issued}-abc"
            self.valid.add(tgt)
            return httpx.Response(
                201, text=tgt, headers={"Location": f"https://giris.epias.com.tr/cas/v1/tickets/{tgt}"}
            )
        if r.url.path == MCP_PATH:
            if r.headers.get("TGT") not in self.valid:
                return httpx.Response(401, json={"errors": [{"errorCode": "AUTH002"}]})
            return self.mcp(r)
        return httpx.Response(404)


def provider(fake: Fake, now: Callable[[], datetime] = lambda: datetime(2026, 6, 21, 10, tzinfo=UTC)) -> EpiasProvider:
    return EpiasProvider(secrets(), client=httpx.AsyncClient(transport=httpx.MockTransport(fake)), now=now)


def test_parse_and_format() -> None:
    assert local_midnight(D) == "2026-06-21T00:00:00+03:00"
    prices = parse_mcp(SAMPLE, D)
    assert [p.ts for p in prices] == day_hours(D)
    assert prices[0].ts == datetime(2026, 6, 20, 21, tzinfo=UTC) and prices[0].price == 2650.0
    assert prices[11].price == 0.0  # zero / negative hours survive (curtailment rules key on them)
    for bad in ({"items": []}, {}, [], {"items": [{"date": "x", "price": 1}]}, {"items": SAMPLE["items"][:23]}):
        with pytest.raises(PriceUnavailable):
            parse_mcp(bad, D)
    extra = {"items": [{"date": "2026-06-22T00:00:00+03:00", "price": 9}, *SAMPLE["items"]]}
    assert len(parse_mcp(extra, D)) == 24  # neighbour-day rows are ignored, not stored as wrong hours


async def test_login_request_and_ticket_reuse() -> None:
    fake = Fake()
    p = provider(fake)
    prices = await p.fetch_day(D)
    assert len(prices) == 24 and p.logins == 1
    login, mcp = fake.calls
    assert str(login.url) == "https://giris.epias.com.tr/cas/v1/tickets"  # no trailing slash
    assert login.headers["content-type"] == "application/x-www-form-urlencoded"
    assert login.content == b"username=ops%40example.com&password=s3cret-pw"
    assert str(mcp.url) == "https://seffaflik.epias.com.tr/electricity-service/v1/markets/dam/data/mcp"
    assert mcp.headers["TGT"] == "TGT-1-abc"
    assert json.loads(mcp.content) == {"startDate": "2026-06-21T00:00:00+03:00", "endDate": "2026-06-21T00:00:00+03:00"}
    await p.fetch_day(D)
    assert p.logins == 1 and len(fake.calls) == 3  # same TGT for the next call
    await p.aclose()


async def test_ticket_renewed_after_ttl_and_on_401() -> None:
    clock = [datetime(2026, 6, 21, 10, tzinfo=UTC)]
    fake = Fake()
    p = provider(fake, now=lambda: clock[0])
    await p.fetch_day(D)
    clock[0] += timedelta(minutes=111)
    await p.fetch_day(D)
    assert p.logins == 2
    fake.valid.clear()  # server dropped the ticket early
    await p.fetch_day(D)
    assert p.logins == 3 and fake.calls[-1].headers["TGT"] == "TGT-3-abc"


async def test_failures_are_price_unavailable_without_secrets() -> None:
    p = provider(Fake(cas_status=401))
    with pytest.raises(EpiasAuthError) as e:
        await p.fetch_day(D)
    assert PW not in str(e.value) and "ops@" not in str(e.value)

    p = provider(Fake(mcp=lambda r: httpx.Response(200, json={"items": [], "page": {}})))
    with pytest.raises(PriceUnavailable, match="yayımlanmamış"):
        await p.fetch_day(D)
    early = {"status": "400 BAD_REQUEST", "userName": "ops@example.com", "errors": [
        {"errorCode": "(BUS)SEF1124", "errorMessage": "tarihli veri saat 14 öncesinde mevcut değil!"}
    ]}  # fmt: skip
    p = provider(Fake(mcp=lambda r: httpx.Response(400, json=early)))  # tomorrow asked before ~14:00 (live, 2026-12)
    with pytest.raises(PriceUnavailable, match="henüz yayımlanmamış") as e3:
        await p.fetch_day(D)
    assert "ops@" not in str(e3.value)  # the error body echoes the account; never surface it
    p = provider(Fake(mcp=lambda r: httpx.Response(400, json={"errors": [{"errorCode": "(BUS)X1"}]})))
    with pytest.raises(PriceUnavailable, match=r"HTTP 400 \(BUS\)X1"):
        await p.fetch_day(D)
    p = provider(Fake(mcp=lambda r: httpx.Response(500)))
    with pytest.raises(PriceUnavailable, match="HTTP 500"):
        await p.fetch_day(D)

    def boom(r: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down", request=r)

    p = EpiasProvider(secrets(), client=httpx.AsyncClient(transport=httpx.MockTransport(boom)))
    with pytest.raises(PriceUnavailable, match="ConnectError") as e2:
        await p.fetch_day(D)
    assert PW not in str(e2.value)


def test_unconfigured(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # no .env here
    for k in ("SUNOWL_EPIAS_USERNAME", "SUNOWL_EPIAS_PASSWORD"):
        monkeypatch.delenv(k, raising=False)
    assert not EpiasSecrets().configured
    with pytest.raises(ValueError, match="SUNOWL_EPIAS"):
        EpiasProvider(EpiasSecrets())
    from sunowl.core.fleet import dump_fleet, sim_fleet

    cfg = tmp_path / "fleet.yaml"
    cfg.write_text(dump_fleet(sim_fleet(1, 1)))
    r = CliRunner().invoke(cli, ["prices", "fetch", "--provider", "epias", "--config", str(cfg)])
    assert r.exit_code == 2 and "SUNOWL_EPIAS_USERNAME" in r.output


async def test_fetch_job_stores_epias_prices(db_url: str) -> None:
    import asyncio

    from sunowl.db.engine import make_engine, session_factory
    from sunowl.db.migrate import upgrade
    from sunowl.prices.store import PriceFetcher, load_prices

    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    now = datetime(2026, 6, 21, 9, tzinfo=UTC)  # 12:00 local: before publish time, only today wanted
    try:
        f = PriceFetcher("demo", provider(Fake(), now=lambda: now), sf, now=lambda: now)
        assert await f.tick() == {"fetched": 1, "failed": 0}
        async with sf() as s:
            rows = await load_prices(s, "demo", day_hours(D)[0], day_hours(D)[-1] + timedelta(hours=1))
        assert len(rows) == 24 and {r.source for r in rows} == {"epias"} and float(rows[0].price) == 2650.0
    finally:
        await eng.dispose()
