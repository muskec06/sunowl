"""EPİAŞ Transparency Platform (Şeffaflık 2.0) day-ahead price client (Faz 6/01b, D-088).

Flow (electricity-service technical doc, section 2 and 5.128):
1. ``POST {cas}/cas/v1/tickets`` form ``username``/``password`` -> ``201`` with ``TGT-...`` in the body.
   A TGT lives 2 hours and serves every endpoint; we renew it after ``tgt_ttl`` or on a 401.
2. ``POST {api}/electricity-service/v1/markets/dam/data/mcp`` with header ``TGT`` and JSON
   ``{"startDate": "YYYY-MM-DDT00:00:00+03:00", "endDate": ...}`` -> ``{"items": [{"date", "hour", "price",
   "priceEur", "priceUsd"}], ...}``; ``price`` is TRY/MWh, ``date`` the local hour start with offset.

Credentials come only from the environment / .env (``SUNOWL_EPIAS_USERNAME``, ``SUNOWL_EPIAS_PASSWORD``); they are
never logged or put into exception messages.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, cast

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from sunowl.prices.provider import MARKET_TZ, HourPrice, PriceUnavailable, day_hours

log = logging.getLogger(__name__)

PROD_CAS = "https://giris.epias.com.tr"
TEST_CAS = "https://giris-prp.epias.com.tr"
PROD_API = "https://seffaflik.epias.com.tr"
MCP_PATH = "/electricity-service/v1/markets/dam/data/mcp"
TICKETS_PATH = "/cas/v1/tickets"  # no trailing slash: CAS answers 400/404 otherwise
NOT_PUBLISHED = "(BUS)SEF1124"  # 400 for a day whose prices are not out yet (day-ahead results ~14:00 local)


class EpiasSecrets(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SUNOWL_EPIAS_", env_file=".env", extra="ignore")

    username: str | None = None
    password: SecretStr | None = None
    cas_url: str = PROD_CAS
    api_url: str = PROD_API

    @property
    def configured(self) -> bool:
        return bool(self.username and self.password and self.password.get_secret_value())


def error_codes(r: httpx.Response) -> list[str]:
    """``errors[].errorCode`` of a service error. Only the codes: the body also echoes the account's user name."""
    try:
        body: object = r.json()
    except ValueError:
        return []
    errors = cast(dict[str, object], body).get("errors") if isinstance(body, dict) else None
    if not isinstance(errors, list):
        return []
    out: list[str] = []
    for e in cast(list[object], errors):
        if isinstance(e, dict):
            code = cast(dict[str, object], e).get("errorCode")
            if isinstance(code, str):
                out.append(code[:40])
    return out


class EpiasAuthError(PriceUnavailable):
    """Wrong username/password: retrying will not help until the operator fixes .env."""


def local_midnight(day: date) -> str:
    """``2026-12-04T00:00:00+03:00`` - the format the service documents for startDate/endDate."""
    return datetime.combine(day, time(0), MARKET_TZ).isoformat()


def parse_mcp(body: Any, day: date) -> list[HourPrice]:
    """Response -> hourly prices for ``day`` (UTC hour starts), validated against the local calendar."""
    items: object = cast(dict[str, object], body).get("items") if isinstance(body, dict) else None
    if not isinstance(items, list) or not items:
        raise PriceUnavailable(f"{day}: EPİAŞ yanıtında fiyat yok (henüz yayımlanmamış olabilir)")
    want = set(day_hours(day))
    out: dict[datetime, float] = {}
    for raw in cast(list[object], items):
        if not isinstance(raw, dict):
            raise PriceUnavailable(f"{day}: beklenmeyen yanıt biçimi")
        it = cast(dict[str, object], raw)
        try:
            ts = datetime.fromisoformat(str(it["date"]))
            price = float(cast(float, it["price"]))
        except (KeyError, TypeError, ValueError):
            raise PriceUnavailable(f"{day}: beklenmeyen yanıt biçimi") from None
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=MARKET_TZ)
        ts = ts.astimezone(UTC)
        if ts not in want:
            continue  # outside the day (range semantics) - ignore rather than store a wrong hour
        out[ts] = price
    if len(out) != len(want):
        raise PriceUnavailable(f"{day}: {len(out)}/{len(want)} saat")
    return [HourPrice(ts, out[ts]) for ts in sorted(out)]


class EpiasProvider:
    """PriceProvider for the day-ahead market clearing price (PTF)."""

    name = "epias"

    def __init__(
        self,
        secrets: EpiasSecrets,
        client: httpx.AsyncClient | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        tgt_ttl: timedelta = timedelta(minutes=110),  # documented TTL is 2 h; renew a little early
    ) -> None:
        if not secrets.configured:
            raise ValueError("EPİAŞ kullanıcı adı/şifresi tanımlı değil (SUNOWL_EPIAS_USERNAME/PASSWORD)")
        self.secrets, self.now, self.tgt_ttl = secrets, now, tgt_ttl
        self._client = client or httpx.AsyncClient(timeout=30)
        self._tgt: str | None = None
        self._tgt_at: datetime | None = None
        self.logins = 0

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _login(self) -> str:
        pw = self.secrets.password
        assert pw is not None and self.secrets.username
        url = self.secrets.cas_url.rstrip("/") + TICKETS_PATH
        try:
            r = await self._client.post(
                url,
                data={"username": self.secrets.username, "password": pw.get_secret_value()},
                headers={"Accept": "text/plain"},
            )
        except httpx.HTTPError as e:
            raise PriceUnavailable(f"EPİAŞ giriş: {type(e).__name__}") from None
        if r.status_code == 401:
            raise EpiasAuthError("EPİAŞ giriş reddedildi: kullanıcı adı/şifre (.env) kontrol edilmeli")
        tgt = r.text.strip()
        if r.status_code not in (200, 201) or not tgt.startswith("TGT-"):
            loc = r.headers.get("location", "")  # some CAS versions only put it in Location
            tgt = loc.rsplit("/", 1)[-1] if "/TGT-" in loc else ""
            if not tgt:
                raise PriceUnavailable(f"EPİAŞ giriş: HTTP {r.status_code}")
        self._tgt, self._tgt_at = tgt, self.now()
        self.logins += 1
        log.info("EPİAŞ TGT alındı")
        return tgt

    async def _ticket(self) -> str:
        if self._tgt and self._tgt_at and self.now() - self._tgt_at < self.tgt_ttl:
            return self._tgt
        return await self._login()

    async def _post_mcp(self, tgt: str, day: date) -> httpx.Response:
        url = self.secrets.api_url.rstrip("/") + MCP_PATH
        body = {"startDate": local_midnight(day), "endDate": local_midnight(day)}
        try:
            return await self._client.post(url, json=body, headers={"TGT": tgt, "Accept": "application/json"})
        except httpx.HTTPError as e:
            raise PriceUnavailable(f"EPİAŞ PTF: {type(e).__name__}") from None

    async def fetch_day(self, day: date) -> list[HourPrice]:
        r = await self._post_mcp(await self._ticket(), day)
        if r.status_code in (401, 403):  # TGT expired or revoked early: one fresh login
            self._tgt = None
            r = await self._post_mcp(await self._login(), day)
        if r.status_code != 200:
            codes = error_codes(r)
            if NOT_PUBLISHED in codes:
                raise PriceUnavailable(f"{day}: EPİAŞ PTF henüz yayımlanmamış (gün öncesi sonuçları ~14:00'te)")
            raise PriceUnavailable(f"EPİAŞ PTF {day}: HTTP {r.status_code}" + (f" {','.join(codes)}" if codes else ""))
        try:
            body = r.json()
        except ValueError:
            raise PriceUnavailable(f"EPİAŞ PTF {day}: JSON değil") from None
        return parse_mcp(body, day)
