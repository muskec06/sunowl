"""Read endpoints: sites, site summary, devices, time series, events. All scoped to the caller's org."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import Float, and_, cast, func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.analytics.reactive import month_reactive
from sunowl.api.auth import CurrentUser, current_user
from sunowl.api.deps import get_session
from sunowl.control.service import load_policy
from sunowl.db.schema import (
    MEASUREMENT_COLUMNS,
    MEASUREMENT_INT_COLUMNS,
    CommandRow,
    CurtailmentRow,
    DeviceRow,
    DeviceStatusRow,
    EventRow,
    GatewayHealthRow,
    GatewayRow,
    MeasurementRow,
    SiteRow,
)
from sunowl.drivers.points import expected_unit
from sunowl.drivers.profile import Profile, load_profiles

router = APIRouter(tags=["fleet"])

MAX_POINTS = 5000
BucketParam = Literal["auto", "raw", "5m", "1h", "1d"]
WIDTH = {"5m": timedelta(minutes=5), "1h": timedelta(hours=1), "1d": timedelta(days=1)}
CUMULATIVE = ("energy_",)  # counters: bucket value = max, not average


class SiteOut(BaseModel):
    id: int
    code: str
    name: str
    tz: str
    installed_kw: float
    curtail_mode: str
    locked_gateways: list[str] = []  # write-locked (D-090): no commands to these lines


class SiteSummary(BaseModel):
    site_id: int
    ts: datetime
    power_w: float
    energy_today_wh: float
    installed_kw: float
    devices: int
    online: int
    offline: int
    unknown: int
    active_alarms: int
    worst_alarm: str | None = None  # highest severity among the active alarms
    curtailed: int = 0  # inverters under an active power limit below 100 %
    curtail_min_pct: float | None = None
    curtail_max_pct: float | None = None
    gateways_up: int
    gateways_down: int
    export_w: float | None = None  # grid meter (positive = export), when the site has one online
    irradiance_w_m2: float | None = None  # irradiance sensor, when online
    reactive_var: float | None = None  # grid meter Q (export-positive: capacitive > 0), ek/04a2
    cos_phi: float | None = None  # grid meter power factor


class DeviceOut(BaseModel):
    id: int
    site_id: int
    gateway: str
    name: str
    slave_id: int
    profile: str
    tags: list[str]
    nominal_kw: float
    enabled: bool
    status: str
    last_seen: datetime | None
    last_values: dict[str, Any] | None = None
    static_info: dict[str, Any] | None = None


class GatewayHealthOut(BaseModel):
    gateway_id: int
    code: str
    connected: bool | None  # None: collector has not reported yet
    ts: datetime | None
    p50_ms: float | None
    p95_ms: float | None
    error_rate: float | None
    fast_round_s: float | None
    last_ok_at: datetime | None
    devices_online: int
    devices_offline: int
    devices_unknown: int


class SitePowerOut(BaseModel):
    site_id: int
    bucket: str
    unit: str
    points: list[tuple[datetime, float | None]]
    reactive: list[tuple[datetime, float | None]] = []  # grid meter Q (var), same buckets; empty without a meter


class SetpointOut(BaseModel):
    device_id: int
    target_pct: float | None  # last requested active power limit (command table)
    target_status: str | None
    target_at: datetime | None
    actual_pct: float | None  # read back from the device (normalized active_power_limit_pct)
    actual_at: datetime | None


class SeriesOut(BaseModel):
    device_id: int
    point: str
    unit: str | None
    bucket: str
    points: list[tuple[datetime, float | None]]


class EventOut(BaseModel):
    id: int
    ts: datetime
    site_id: int | None
    device_id: int | None
    kind: str
    severity: str
    code: str | None
    message: str
    cleared_at: datetime | None
    ack_at: datetime | None


class EventPage(BaseModel):
    items: list[EventOut]
    next_before_id: int | None


async def _site(session: AsyncSession, site_id: int, org_id: str) -> SiteRow:
    row = await session.get(SiteRow, site_id)
    if row is None or row.org_id != org_id:
        raise HTTPException(404, "saha bulunamadı")
    return row


async def _device(session: AsyncSession, device_id: int, org_id: str) -> tuple[DeviceRow, GatewayRow]:
    row = await session.get(DeviceRow, device_id)
    if row is None or row.org_id != org_id:
        raise HTTPException(404, "cihaz bulunamadı")
    gw = await session.get(GatewayRow, row.gateway_id)
    assert gw is not None
    return row, gw


@router.get("/sites")
async def list_sites(
    user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[SiteOut]:
    rows = list(
        await session.scalars(
            select(SiteRow).where(SiteRow.org_id == user.org_id, SiteRow.active).order_by(SiteRow.code)
        )
    )
    locked: dict[int, list[str]] = {}
    for site_id, code in await session.execute(
        select(GatewayRow.site_id, GatewayRow.code)
        .where(GatewayRow.org_id == user.org_id, GatewayRow.active, ~GatewayRow.writes)
        .order_by(GatewayRow.code)
    ):
        locked.setdefault(site_id, []).append(code)
    return [
        SiteOut.model_validate(r, from_attributes=True).model_copy(update={"locked_gateways": locked.get(r.id, [])})
        for r in rows
    ]


@router.get("/sites/{site_id}/summary")
async def site_summary(
    site_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> SiteSummary:
    site = await _site(session, site_id, user.org_id)
    lv = DeviceStatusRow.last_values
    q = (
        select(
            func.count(DeviceRow.id),
            func.count().filter(DeviceStatusRow.status == "online"),
            func.count().filter(DeviceStatusRow.status == "offline"),
            func.coalesce(
                func.sum(cast(lv["ac_power_w"].astext, Float)).filter(
                    DeviceStatusRow.status == "online", DeviceRow.kind == "inverter"
                ),
                0,
            ),
            func.coalesce(func.sum(cast(lv["energy_day_wh"].astext, Float)).filter(DeviceRow.kind == "inverter"), 0),
        )
        .select_from(DeviceRow)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .outerjoin(DeviceStatusRow, DeviceStatusRow.device_id == DeviceRow.id)
        .where(GatewayRow.site_id == site.id, DeviceRow.enabled, DeviceRow.org_id == user.org_id)
    )
    total, online, offline, power, energy = (await session.execute(q)).one()
    by_severity: dict[str, int] = {
        sev: n
        for sev, n in (
            await session.execute(
                select(EventRow.severity, func.count())
                .where(
                    EventRow.org_id == user.org_id,
                    EventRow.site_id == site.id,
                    EventRow.kind == "alarm",
                    EventRow.cleared_at.is_(None),
                )
                .group_by(EventRow.severity)
            )
        ).all()
    }
    # A dynamic limit that was not refreshed within the inverter timeout has already lapsed on the device (D-007).
    timeout = timedelta(seconds=(await load_policy(session, user.org_id)).dynamic_timeout_s)
    limited, min_pct, max_pct = (
        await session.execute(
            select(func.count(), func.min(CurtailmentRow.pct), func.max(CurtailmentRow.pct))
            .join(DeviceRow, DeviceRow.id == CurtailmentRow.device_id)
            .where(
                CurtailmentRow.org_id == user.org_id,
                CurtailmentRow.site_id == site.id,
                CurtailmentRow.pct < 100,
                DeviceRow.enabled,
                or_(CurtailmentRow.mode == "permanent", CurtailmentRow.refreshed_at > datetime.now(UTC) - timeout),
            )
        )
    ).one()
    gw = (
        await session.execute(
            select(GatewayHealthRow.connected, func.count())
            .join(GatewayRow, GatewayRow.id == GatewayHealthRow.gateway_id)
            .where(GatewayRow.site_id == site.id, GatewayRow.active)
            .group_by(GatewayHealthRow.connected)
        )
    ).all()
    up = sum(n for c, n in gw if c)
    extra: dict[str, float] = {}
    for kind, vals in (
        await session.execute(
            select(DeviceRow.kind, DeviceStatusRow.last_values)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .join(DeviceStatusRow, DeviceStatusRow.device_id == DeviceRow.id)
            .where(
                GatewayRow.site_id == site.id,
                DeviceRow.enabled,
                DeviceRow.kind != "inverter",
                DeviceStatusRow.status == "online",
            )
            .order_by(DeviceRow.slave_id)
        )
    ).all():
        pairs = (
            (("export_w", "ac_power_w"), ("reactive_var", "ac_reactive_power_var"), ("cos_phi", "cos_phi"))
            if kind == "meter"
            else (("irradiance_w_m2", "irradiance_w_m2"),)
        )
        for key, point in pairs:
            v = (vals or {}).get(point)
            if isinstance(v, int | float) and key not in extra:
                extra[key] = float(v)
    return SiteSummary(
        site_id=site.id,
        ts=datetime.now(UTC),
        power_w=float(power),
        energy_today_wh=float(energy),
        installed_kw=site.installed_kw,
        devices=total,
        online=online,
        offline=offline,
        unknown=total - online - offline,
        active_alarms=sum(by_severity.values()),
        worst_alarm=next((sev for sev in ("critical", "warning", "info") if sev in by_severity), None),
        curtailed=limited,
        curtail_min_pct=min_pct,
        curtail_max_pct=max_pct,
        gateways_up=up,
        gateways_down=sum(n for c, n in gw if not c),
        **extra,
    )


@router.get("/sites/{site_id}/gateways")
async def site_gateways(
    site_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[GatewayHealthOut]:
    site = await _site(session, site_id, user.org_id)
    rows = await session.execute(
        select(GatewayRow, GatewayHealthRow)
        .outerjoin(GatewayHealthRow, GatewayHealthRow.gateway_id == GatewayRow.id)
        .where(GatewayRow.site_id == site.id, GatewayRow.org_id == user.org_id, GatewayRow.active)
        .order_by(GatewayRow.code)
    )
    out: list[GatewayHealthOut] = []
    for g, h in rows.all():
        out.append(
            GatewayHealthOut(
                gateway_id=g.id,
                code=g.code,
                connected=h.connected if h else None,
                ts=h.ts if h else None,
                p50_ms=h.p50_ms if h else None,
                p95_ms=h.p95_ms if h else None,
                error_rate=h.error_rate if h else None,
                fast_round_s=h.fast_round_s if h else None,
                last_ok_at=h.last_ok_at if h else None,
                devices_online=h.devices_online if h else 0,
                devices_offline=h.devices_offline if h else 0,
                devices_unknown=h.devices_unknown if h else 0,
            )
        )
    return out


@router.get("/sites/{site_id}/power")
async def site_power(
    site_id: int,
    start: datetime = Query(..., alias="from"),
    end: datetime = Query(..., alias="to"),
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> SitePowerOut:
    """Site AC power curve: per-device bucket average, summed over the site's devices."""
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(422, "from/to saat dilimi içermeli (ör. 2026-06-21T00:00:00Z)")
    if end <= start:
        raise HTTPException(422, "to, from'dan sonra olmalı")
    site = await _site(session, site_id, user.org_id)
    b = choose_bucket(start, end)
    b = "5m" if b == "raw" else b  # device timestamps differ; sum needs common buckets
    if (end - start) / WIDTH[b] > MAX_POINTS:
        raise HTTPException(422, f"aralık çok geniş: en fazla {MAX_POINTS} nokta")
    bts = func.date_bin(
        text(f"INTERVAL '{int(WIDTH[b].total_seconds())} seconds'"),
        MeasurementRow.ts,
        text("TIMESTAMPTZ '2000-01-01 00:00:00+00'"),
    ).label("b")
    per_device = (
        select(bts, MeasurementRow.device_id, func.avg(MeasurementRow.ac_power_w).label("p"))
        .join(DeviceRow, DeviceRow.id == MeasurementRow.device_id)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .where(
            GatewayRow.site_id == site.id,
            DeviceRow.kind == "inverter",
            MeasurementRow.org_id == user.org_id,
            MeasurementRow.ts >= start,
            MeasurementRow.ts < end,
        )
        .group_by(text("b"), MeasurementRow.device_id)
        .subquery()
    )
    q = select(per_device.c.b, func.sum(per_device.c.p)).group_by(per_device.c.b).order_by(per_device.c.b)
    rows = (await session.execute(q)).all()
    qv = cast(MeasurementRow.extra["ac_reactive_power_var"].astext, Float)
    meter_q = (
        select(bts, func.avg(qv))
        .join(DeviceRow, DeviceRow.id == MeasurementRow.device_id)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .where(
            GatewayRow.site_id == site.id,
            DeviceRow.kind == "meter",
            MeasurementRow.org_id == user.org_id,
            MeasurementRow.ts >= start,
            MeasurementRow.ts < end,
            MeasurementRow.extra.has_key("ac_reactive_power_var"),
        )
        .group_by(text("b"))
        .order_by(text("b"))
    )
    reactive = [(t, None if v is None else float(v)) for t, v in (await session.execute(meter_q)).all()]
    return SitePowerOut(
        site_id=site.id,
        bucket=b,
        unit="W",
        points=[(t, None if v is None else float(v)) for t, v in rows],
        reactive=reactive,
    )


def _device_out(d: DeviceRow, gw: GatewayRow, st: DeviceStatusRow | None, detail: bool) -> DeviceOut:
    return DeviceOut(
        id=d.id,
        site_id=gw.site_id,
        gateway=gw.code,
        name=d.name,
        slave_id=d.slave_id,
        profile=d.profile,
        tags=list(d.tags),
        nominal_kw=d.nominal_kw,
        enabled=d.enabled,
        status=st.status if st else "unknown",
        last_seen=st.last_seen if st else None,
        last_values=(st.last_values if st else None) if detail else None,
        static_info=(st.static_info if st else None) if detail else None,
    )


@router.get("/sites/{site_id}/devices")
async def site_devices(
    site_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[DeviceOut]:
    site = await _site(session, site_id, user.org_id)
    rows = await session.execute(
        select(DeviceRow, GatewayRow, DeviceStatusRow)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .outerjoin(DeviceStatusRow, DeviceStatusRow.device_id == DeviceRow.id)
        .where(GatewayRow.site_id == site.id, DeviceRow.org_id == user.org_id)
        .order_by(GatewayRow.code, DeviceRow.slave_id)
    )
    return [_device_out(d, g, s, detail=False) for d, g, s in rows.all()]


@router.get("/devices/{device_id}")
async def get_device(
    device_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> DeviceOut:
    d, gw = await _device(session, device_id, user.org_id)
    return _device_out(d, gw, await session.get(DeviceStatusRow, d.id), detail=True)


@lru_cache(maxsize=1)
def _profiles() -> dict[str, Profile]:
    return load_profiles()


@router.get("/profiles/{name}/enums")
async def profile_enums(
    name: str, lang: Literal["tr", "en"] = "en", user: CurrentUser = Depends(current_user)
) -> dict[str, dict[int, str]]:
    """Code -> text tables per point (state, alarm, model …) so clients can label raw values."""
    del user  # authentication only; profiles are not org data
    prof = _profiles().get(name)
    if prof is None:
        raise HTTPException(404, "profil bulunamadı")
    return {p.name: prof.enum_table(p.enum, lang) for p in prof.points if p.enum is not None}


@router.get("/profiles/{name}/strings")
async def profile_strings(name: str, user: CurrentUser = Depends(current_user)) -> dict[str, str]:
    """String name ("1A") -> current point, for the string grid (empty when the profile has no string data)."""
    del user
    prof = _profiles().get(name)
    if prof is None:
        raise HTTPException(404, "profil bulunamadı")
    return dict(prof.strings.currents)


POWER_LIMIT = "set_power"  # command type for active power limiting (sunowl.control.commands)


@router.get("/devices/{device_id}/setpoint")
async def device_setpoint(
    device_id: int, user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> SetpointOut:
    d, gw = await _device(session, device_id, user.org_id)
    cmd = await session.scalar(
        select(CommandRow)
        .where(
            CommandRow.org_id == user.org_id,
            CommandRow.cmd_type == POWER_LIMIT,
            or_(
                CommandRow.device_id == d.id,
                CommandRow.target["devices"].contains([d.id]),
                and_(
                    or_(CommandRow.target.has_key("site_id"), CommandRow.target.has_key("tag")),
                    or_(~CommandRow.target.has_key("site_id"), CommandRow.target["site_id"].as_integer() == gw.site_id),
                    or_(
                        ~CommandRow.target.has_key("tag"),
                        CommandRow.target["tag"].as_string().in_(list(d.tags) or [""]),
                    ),
                ),
            ),
        )
        .order_by(CommandRow.created_at.desc(), CommandRow.id.desc())
        .limit(1)
    )
    st = await session.get(DeviceStatusRow, d.id)
    actual = (st.last_values or {}).get("active_power_limit_pct") if st else None
    target = cmd.params.get("pct") if cmd else None
    return SetpointOut(
        device_id=d.id,
        target_pct=float(target) if isinstance(target, int | float) else None,
        target_status=cmd.status if cmd else None,
        target_at=cmd.created_at if cmd else None,
        actual_pct=float(actual) if isinstance(actual, int | float) else None,
        actual_at=st.last_seen if st and actual is not None else None,
    )


def choose_bucket(start: datetime, end: datetime) -> str:
    span = end - start
    if span <= timedelta(hours=6):
        return "raw"
    if span <= timedelta(days=3):
        return "5m"
    if span <= timedelta(days=60):
        return "1h"
    return "1d"


@router.get("/devices/{device_id}/series")
async def device_series(
    device_id: int,
    point: str = Query(..., max_length=64, pattern=r"^[a-z0-9_]+$"),
    start: datetime = Query(..., alias="from"),
    end: datetime = Query(..., alias="to"),
    bucket: BucketParam = "auto",
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> SeriesOut:
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(422, "from/to saat dilimi içermeli (ör. 2026-06-21T00:00:00Z)")
    if end <= start:
        raise HTTPException(422, "to, from'dan sonra olmalı")
    d, _ = await _device(session, device_id, user.org_id)
    b = choose_bucket(start, end) if bucket == "auto" else bucket
    if b != "raw" and (end - start) / WIDTH[b] > MAX_POINTS:
        raise HTTPException(422, f"aralık çok geniş: en fazla {MAX_POINTS} nokta (daha büyük kova seçin)")
    if point in MEASUREMENT_COLUMNS or point in MEASUREMENT_INT_COLUMNS:
        col: Any = getattr(MeasurementRow, point)
    else:
        col = cast(MeasurementRow.extra[point].astext, Float)
    where = and_(
        MeasurementRow.device_id == d.id,
        MeasurementRow.org_id == user.org_id,
        MeasurementRow.ts >= start,
        MeasurementRow.ts < end,
    )
    if b == "raw":
        q = select(MeasurementRow.ts, col).where(where).order_by(MeasurementRow.ts).limit(MAX_POINTS + 1)
    else:
        bts = func.date_bin(
            text(f"INTERVAL '{int(WIDTH[b].total_seconds())} seconds'"),
            MeasurementRow.ts,
            text("TIMESTAMPTZ '2000-01-01 00:00:00+00'"),
        )
        agg = func.max(col) if point.startswith(CUMULATIVE) else func.avg(col)
        q = select(bts.label("b"), agg).where(where).group_by(text("b")).order_by(text("b"))
    rows = (await session.execute(q)).all()
    if len(rows) > MAX_POINTS:
        raise HTTPException(422, f"çok fazla nokta (>{MAX_POINTS}); daha kısa aralık veya kova seçin")
    return SeriesOut(
        device_id=d.id,
        point=point,
        unit=expected_unit(point),
        bucket=b,
        points=[(t, None if v is None else float(v)) for t, v in rows],
    )


@router.get("/events")
async def list_events(
    site_id: int | None = None,
    device_id: int | None = None,
    kind: str | None = Query(None, max_length=32),
    active: bool | None = None,
    limit: int = Query(50, ge=1, le=500),
    before_id: int | None = None,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> EventPage:
    q = select(EventRow).where(EventRow.org_id == user.org_id)
    if site_id is not None:
        q = q.where(EventRow.site_id == site_id)
    if device_id is not None:
        q = q.where(EventRow.device_id == device_id)
    if kind is not None:
        q = q.where(EventRow.kind == kind)
    if active is not None:
        q = q.where(EventRow.cleared_at.is_(None) if active else EventRow.cleared_at.is_not(None))
    if before_id is not None:
        q = q.where(EventRow.id < before_id)
    rows = list(await session.scalars(q.order_by(EventRow.id.desc()).limit(limit + 1)))
    items = [EventOut.model_validate(r, from_attributes=True) for r in rows[:limit]]
    return EventPage(items=items, next_before_id=items[-1].id if len(rows) > limit else None)


class ReactiveKindOut(BaseModel):
    varh: float
    pct: float | None
    limit_pct: float
    status: str


class ReactiveOut(BaseModel):
    site_id: int
    month: str  # YYYY-MM
    days: int
    import_wh: float
    ind: ReactiveKindOut
    cap: ReactiveKindOut


@router.get("/sites/{site_id}/reactive")
async def site_reactive(
    site_id: int,
    month: str | None = Query(default=None, pattern=r"^\d{4}-(0[1-9]|1[0-2])$"),
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> ReactiveOut:
    """Month-to-date reactive ratios against the site's penalty limits (ek/04a1, D-092)."""
    site = await _site(session, site_id, user.org_id)
    if month is None:
        d = datetime.now(UTC).astimezone(ZoneInfo(site.tz)).date()
    else:
        d = date(int(month[:4]), int(month[5:]), 1)
    m = await month_reactive(session, site, d)

    def kind(k: str) -> ReactiveKindOut:
        pct = m.pct(k)
        varh = m.ind_varh if k == "ind" else m.cap_varh
        return ReactiveKindOut(
            varh=varh, pct=None if pct is None else round(pct, 2), limit_pct=m.limit(k), status=m.status(k)
        )

    return ReactiveOut(
        site_id=site.id, month=f"{m.month:%Y-%m}", days=m.days, import_wh=m.import_wh, ind=kind("ind"), cap=kind("cap")
    )
