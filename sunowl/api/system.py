"""Operations view (D-084): Prometheus ``/metrics`` (platform-wide, bearer token) and ``/system/health`` (org admin).

Request metrics are kept in-process per route template (bounded label set). Everything else is read from the
database at scrape time: process heartbeats, gateway health, device status, command queue, notification outbox and
the backup service's last result, so one scrape of the API covers all processes.
"""

from __future__ import annotations

import hmac
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import func, literal_column, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl import __version__
from sunowl.api.auth import CurrentUser, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.db.heartbeat import STALE_INTERVALS
from sunowl.db.schema import (
    CommandRow,
    DeviceRow,
    DeviceStatusRow,
    GatewayHealthRow,
    GatewayRow,
    NotificationRow,
    ServiceHeartbeatRow,
    SiteRow,
)

router = APIRouter(tags=["system"])
admin_only = require_role(Role.ADMIN)
BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
STATUS = func.coalesce(DeviceStatusRow.status, literal_column("'unknown'"))
OPEN_COMMANDS = ("requested", "approved", "queued", "sent")


class RequestMetrics:
    """Counters and a latency histogram per (method, route template, status class)."""

    def __init__(self) -> None:
        self.count: Counter[tuple[str, str, str]] = Counter()
        self.sum: defaultdict[tuple[str, str], float] = defaultdict(float)
        self.hist: Counter[tuple[str, str, float]] = Counter()
        self.started = time.time()

    def observe(self, method: str, route: str, status: int, seconds: float) -> None:
        self.count[(method, route, f"{status // 100}xx")] += 1
        self.sum[(method, route)] += seconds
        for b in BUCKETS:
            if seconds <= b:
                self.hist[(method, route, b)] += 1
        self.hist[(method, route, float("inf"))] += 1


def _esc(v: object) -> str:
    return str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


class Exposition:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def metric(self, name: str, kind: str, help_: str, samples: list[tuple[dict[str, object], float]]) -> None:
        self.lines += [f"# HELP {name} {help_}", f"# TYPE {name} {kind}"]
        for labels, value in samples:
            lab = ",".join(f'{k}="{_esc(v)}"' for k, v in labels.items())
            self.lines.append(f"{name}{{{lab}}} {value:g}" if lab else f"{name} {value:g}")

    def text(self) -> str:
        return "\n".join(self.lines) + "\n"


def _age(now: datetime, t: datetime | None) -> float:
    return (now - t).total_seconds() if t else float("nan")


def _parse_ts(v: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


async def render_metrics(session: AsyncSession, rm: RequestMetrics) -> str:
    now = datetime.now(UTC)
    x = Exposition()
    x.metric("sunowl_build_info", "gauge", "Version of the API process.", [({"version": __version__}, 1)])
    x.metric(
        "sunowl_api_uptime_seconds", "gauge", "Seconds since the API process started.", [({}, time.time() - rm.started)]
    )
    x.metric(
        "sunowl_http_requests_total",
        "counter",
        "HTTP requests by route template and status class.",
        [({"method": m, "route": r, "status": s}, float(n)) for (m, r, s), n in sorted(rm.count.items())],
    )
    hist: list[tuple[dict[str, object], float]] = [
        ({"method": m, "route": r, "le": "+Inf" if b == float("inf") else b}, float(n))
        for (m, r, b), n in sorted(rm.hist.items())
    ]
    x.metric("sunowl_http_request_duration_seconds_bucket", "counter", "Request latency histogram buckets.", hist)
    x.metric(
        "sunowl_http_request_duration_seconds_sum",
        "counter",
        "Total request time.",
        [({"method": m, "route": r}, v) for (m, r), v in sorted(rm.sum.items())],
    )

    beats = list(await session.scalars(select(ServiceHeartbeatRow).order_by(ServiceHeartbeatRow.service)))
    x.metric(
        "sunowl_service_up",
        "gauge",
        "1 if the process heartbeat is fresh (< 3 intervals).",
        [
            (
                {"service": b.service, "instance": b.instance},
                1.0 if _age(now, b.last_seen) < STALE_INTERVALS * b.interval_s else 0.0,
            )
            for b in beats
        ],
    )
    x.metric(
        "sunowl_service_heartbeat_age_seconds",
        "gauge",
        "Seconds since the last heartbeat.",
        [({"service": b.service, "instance": b.instance}, _age(now, b.last_seen)) for b in beats],
    )

    gws = (
        await session.execute(
            select(GatewayRow.org_id, GatewayRow.code, GatewayHealthRow)
            .join(GatewayHealthRow, GatewayHealthRow.gateway_id == GatewayRow.id)
            .where(GatewayRow.active)
            .order_by(GatewayRow.org_id, GatewayRow.code)
        )
    ).all()
    x.metric(
        "sunowl_gateway_connected",
        "gauge",
        "Gateway TCP connection state.",
        [({"org": o, "gateway": c}, 1.0 if h.connected else 0.0) for o, c, h in gws],
    )
    x.metric(
        "sunowl_gateway_p95_ms",
        "gauge",
        "p95 Modbus request latency.",
        [({"org": o, "gateway": c}, h.p95_ms) for o, c, h in gws if h.p95_ms is not None],
    )
    x.metric(
        "sunowl_gateway_error_rate",
        "gauge",
        "Share of failed requests in the last window.",
        [({"org": o, "gateway": c}, h.error_rate) for o, c, h in gws],
    )
    x.metric(
        "sunowl_gateway_last_ok_age_seconds",
        "gauge",
        "Seconds since the gateway last answered.",
        [({"org": o, "gateway": c}, _age(now, h.last_ok_at)) for o, c, h in gws],
    )

    dev = (
        await session.execute(
            select(DeviceRow.org_id, STATUS, func.count())
            .outerjoin(DeviceStatusRow, DeviceStatusRow.device_id == DeviceRow.id)
            .where(DeviceRow.enabled)
            .group_by(DeviceRow.org_id, STATUS)
        )
    ).all()
    x.metric(
        "sunowl_devices",
        "gauge",
        "Enabled devices by communication status.",
        [({"org": o, "status": st}, float(n)) for o, st, n in sorted(dev)],
    )
    cmds = (
        await session.execute(
            select(CommandRow.org_id, CommandRow.status, func.count())
            .where(CommandRow.status.in_(OPEN_COMMANDS))
            .group_by(CommandRow.org_id, CommandRow.status)
        )
    ).all()
    x.metric(
        "sunowl_commands_open",
        "gauge",
        "Commands not yet finished, by status.",
        [({"org": o, "status": st}, float(n)) for o, st, n in sorted(cmds)],
    )
    pending = await session.scalar(
        select(func.count()).select_from(NotificationRow).where(NotificationRow.sent_at.is_(None))
    )
    x.metric(
        "sunowl_notifications_pending", "gauge", "Notification outbox rows not sent yet.", [({}, float(pending or 0))]
    )

    b = next((b for b in beats if b.service == "backup"), None)
    last = _parse_ts(((b.info or {}).get("last") or {}).get("created_at")) if b else None
    verify = (b.info or {}).get("verify") if b else None
    x.metric("sunowl_backup_age_seconds", "gauge", "Seconds since the newest backup.", [({}, _age(now, last))])
    x.metric(
        "sunowl_backup_verify_ok",
        "gauge",
        "1 if the last restore check passed.",
        [({}, 1.0 if isinstance(verify, dict) and verify.get("ok") else 0.0)],
    )
    size = await session.scalar(text("SELECT pg_database_size(current_database())"))
    x.metric("sunowl_db_size_bytes", "gauge", "Database size.", [({}, float(size or 0))])
    return x.text()


@router.get("/metrics", include_in_schema=False)
async def metrics(request: Request, session: AsyncSession = Depends(get_session)) -> Response:
    """Prometheus text format. Disabled (404) unless SUNOWL_METRICS_TOKEN is set; then a Bearer token is required."""
    token: str = request.app.state.settings.metrics_token
    if not token:
        raise HTTPException(404, "bulunamadı")
    given = request.headers.get("authorization", "")
    if not hmac.compare_digest(given.encode(), f"Bearer {token}".encode()):
        raise HTTPException(401, "metrik anahtarı gerekli")
    body = await render_metrics(session, request.app.state.request_metrics)
    return Response(body, media_type="text/plain; version=0.0.4; charset=utf-8")


class ServiceOut(BaseModel):
    service: str
    instance: str
    version: str
    started_at: datetime
    last_seen: datetime
    up: bool
    info: dict[str, Any]


class GatewayOut(BaseModel):
    site: str
    gateway: str
    connected: bool | None
    p95_ms: float | None
    error_rate: float | None
    last_ok_at: datetime | None
    online: int
    offline: int


class BackupOut(BaseModel):
    last_at: datetime | None
    file: str | None
    bytes: int | None
    verify_ok: bool | None
    problems: list[str]
    count: int


class HealthOut(BaseModel):
    now: datetime
    version: str
    db_bytes: int
    services: list[ServiceOut]
    gateways: list[GatewayOut]
    backup: BackupOut | None
    devices: dict[str, int]


@router.get("/system/health")
async def system_health(
    user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> HealthOut:
    """Processes (platform ones and this org's), this org's gateways and devices, the last backup."""
    now = datetime.now(UTC)
    beats = list(
        await session.scalars(
            select(ServiceHeartbeatRow)
            .where((ServiceHeartbeatRow.org_id.is_(None)) | (ServiceHeartbeatRow.org_id == user.org_id))
            .order_by(ServiceHeartbeatRow.service, ServiceHeartbeatRow.instance)
        )
    )
    services = [
        ServiceOut(
            service=b.service,
            instance=b.instance,
            version=b.version,
            started_at=b.started_at,
            last_seen=b.last_seen,
            up=_age(now, b.last_seen) < STALE_INTERVALS * b.interval_s,
            info={} if b.service == "backup" else (b.info or {}),
        )
        for b in beats
    ]
    rows = (
        await session.execute(
            select(SiteRow.code, GatewayRow.code, GatewayHealthRow)
            .join(GatewayRow, GatewayRow.site_id == SiteRow.id)
            .outerjoin(GatewayHealthRow, GatewayHealthRow.gateway_id == GatewayRow.id)
            .where(SiteRow.org_id == user.org_id, GatewayRow.active, SiteRow.active)
            .order_by(SiteRow.code, GatewayRow.code)
        )
    ).all()
    gateways = [
        GatewayOut(
            site=s,
            gateway=g,
            connected=h.connected if h else None,
            p95_ms=h.p95_ms if h else None,
            error_rate=h.error_rate if h else None,
            last_ok_at=h.last_ok_at if h else None,
            online=h.devices_online if h else 0,
            offline=h.devices_offline if h else 0,
        )
        for s, g, h in rows
    ]
    dev = (
        await session.execute(
            select(STATUS, func.count())
            .select_from(DeviceRow)
            .outerjoin(DeviceStatusRow, DeviceStatusRow.device_id == DeviceRow.id)
            .where(DeviceRow.org_id == user.org_id, DeviceRow.enabled)
            .group_by(STATUS)
        )
    ).all()
    backup = None
    b = next((b for b in beats if b.service == "backup"), None)
    if b is not None:
        info = b.info or {}
        last = info.get("last") or {}
        verify = info.get("verify") or {}
        backup = BackupOut(
            last_at=_parse_ts(last.get("created_at")),
            file=last.get("file"),
            bytes=last.get("bytes"),
            verify_ok=verify.get("ok") if verify else None,
            problems=list(verify.get("problems") or []),
            count=int(info.get("count") or 0),
        )
    size = await session.scalar(text("SELECT pg_database_size(current_database())"))
    return HealthOut(
        now=now,
        version=__version__,
        db_bytes=int(size or 0),
        services=services,
        gateways=gateways,
        backup=backup,
        devices={st: int(n) for st, n in dev},
    )
