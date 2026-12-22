"""FastAPI application factory."""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl import __version__
from sunowl.api import errors
from sunowl.api.deps import get_session
from sunowl.api.settings import Settings, effective_secret, get_settings
from sunowl.db.engine import make_engine, session_factory

log = logging.getLogger("sunowl.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    settings = settings.model_copy(update={"jwt_secret": effective_secret(settings)})

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_url)
        app.state.engine = engine
        app.state.sessions = session_factory(engine)
        app.state.settings = settings
        from sunowl.api.live import LiveHub

        app.state.live = LiveHub(settings.database_url)
        hb = None
        if settings.heartbeat:
            from sunowl.db.heartbeat import Heartbeat

            hb = Heartbeat(settings.database_url, "api").start()
        try:
            yield
        finally:
            if hb is not None:
                hb.stop()
            await app.state.live.stop()
            await engine.dispose()

    app = FastAPI(title="SunOwl API", version=__version__, lifespan=lifespan)
    from sunowl.api.system import RequestMetrics

    app.state.request_metrics = RequestMetrics()
    from sunowl.api.throttle import Throttle

    app.state.throttle = Throttle()
    errors.install(app)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @app.middleware("http")
    async def request_id(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:  # pyright: ignore[reportUnusedFunction]
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        request.state.request_id = rid
        t0 = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        app.state.request_metrics.observe(
            request.method, getattr(route, "path", "(unmatched)"), response.status_code, time.perf_counter() - t0
        )
        response.headers["x-request-id"] = rid
        log.info(
            "%s %s %s %.1fms rid=%s",
            request.method,
            request.url.path,
            response.status_code,
            (time.perf_counter() - t0) * 1000,
            rid,
        )
        return response

    from sunowl.api import (
        alarms,
        analytics,
        audit,
        auth,
        commands,
        curtail,
        fleet,
        holidays,
        licensing,
        live,
        maintenance,
        mfa,
        notify,
        org,
        prices,
        reports,
        system,
        users,
    )

    app.include_router(auth.router)
    app.include_router(mfa.router)
    app.include_router(users.router)
    app.include_router(org.router)
    app.include_router(notify.router)
    app.include_router(fleet.router)
    app.include_router(commands.router)
    app.include_router(audit.router)
    app.include_router(alarms.router)
    app.include_router(maintenance.router)
    app.include_router(prices.router)
    app.include_router(curtail.router)
    app.include_router(holidays.router)
    app.include_router(live.router)
    app.include_router(analytics.router)
    app.include_router(reports.router)
    app.include_router(system.router)
    app.include_router(licensing.router)

    @app.get("/version", tags=["system"])
    async def version() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"version": __version__}

    @app.get("/health", tags=["system"])
    async def health(session: AsyncSession = Depends(get_session)) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        await session.execute(text("SELECT 1"))
        return {"status": "ok", "db": "ok"}

    return app
