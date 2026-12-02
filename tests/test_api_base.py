import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest
from fastapi import FastAPI

from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.db.migrate import upgrade


@pytest.fixture
async def client(db_url: str) -> AsyncIterator[httpx.AsyncClient]:
    await asyncio.to_thread(upgrade, db_url)
    app = create_app(Settings(database_url=db_url))

    @app.get("/boom")
    async def boom() -> None:  # pyright: ignore[reportUnusedFunction]
        raise RuntimeError("x")

    @app.get("/needs-int")
    async def needs_int(n: int) -> dict[str, int]:  # pyright: ignore[reportUnusedFunction]
        return {"n": n}

    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            yield c


async def test_health_version_openapi(client: httpx.AsyncClient) -> None:
    r = await client.get("/health")
    assert r.status_code == 200 and r.json() == {"status": "ok", "db": "ok"}
    assert len(r.headers["x-request-id"]) == 16
    r = await client.get("/version", headers={"x-request-id": "abc"})
    assert r.json()["version"] and r.headers["x-request-id"] == "abc"
    assert (await client.get("/openapi.json")).json()["info"]["title"] == "SunOwl API"


async def test_uniform_errors(client: httpx.AsyncClient) -> None:
    r = await client.get("/nope", headers={"x-request-id": "rid1"})
    assert r.status_code == 404
    assert r.json()["error"] == {"code": "not_found", "message": "Not Found", "request_id": "rid1"}
    r = await client.get("/needs-int?n=x")
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid" and r.json()["error"]["details"]
    r = await client.get("/boom")
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal"
    assert r.json()["error"]["request_id"]


def test_app_factory_type() -> None:
    assert isinstance(create_app(Settings()), FastAPI)
