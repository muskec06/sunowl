"""SQLAlchemy 2 table definitions. Every row carries org_id (multi-tenant, D-011)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

TS = DateTime(timezone=True)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


class OrgRow(Base):
    __tablename__ = "orgs"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    settings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")  # e.g. control policy
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")  # suspended: no login/API
    max_sites: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = unlimited
    max_devices: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_users: Mapped[int | None] = mapped_column(Integer, nullable=True)
    require_2fa: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")  # operator/admin


class SiteRow(Base):
    __tablename__ = "sites"
    __table_args__ = (UniqueConstraint("org_id", "code"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("orgs.id"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    name: Mapped[str] = mapped_column(Text)
    tz: Mapped[str] = mapped_column(String(64), default="Europe/Istanbul")
    installed_kw: Mapped[float] = mapped_column(Float)
    dc_kwp: Mapped[float | None] = mapped_column(Float, nullable=True)
    curtail_mode: Mapped[str] = mapped_column(String(16), default="dynamic")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    auto_curtail: Mapped[bool] = mapped_column(Boolean, default=False)  # scheduler may write (Faz 6, admin)
    reactive_ind_limit_pct: Mapped[float] = mapped_column(Float, default=20, server_default="20")  # D-092
    reactive_cap_limit_pct: Mapped[float] = mapped_column(Float, default=15, server_default="15")


class GatewayRow(Base):
    __tablename__ = "gateways"
    __table_args__ = (UniqueConstraint("org_id", "code"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("orgs.id"), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(32))
    host: Mapped[str] = mapped_column(Text)
    port: Mapped[int] = mapped_column(Integer, default=502)
    protocol: Mapped[str] = mapped_column(String(16), default="tcp")
    timeout_s: Mapped[float] = mapped_column(Float, default=1.0)
    inter_request_delay_ms: Mapped[int] = mapped_column(Integer, default=20)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    writes: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())  # write lock (D-090)


class DeviceRow(Base):
    __tablename__ = "devices"
    __table_args__ = (UniqueConstraint("gateway_id", "slave_id"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("orgs.id"), index=True)
    gateway_id: Mapped[int] = mapped_column(ForeignKey("gateways.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    slave_id: Mapped[int] = mapped_column(SmallInteger)
    profile: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(
        String(16), default="inverter", server_default="inverter"
    )  # inverter|meter|weather
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    presets: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    nominal_kw: Mapped[float] = mapped_column(Float)


class UserRow(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("orgs.id"), index=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(Text, default="")
    role: Mapped[str] = mapped_column(String(16), default="viewer")  # viewer|operator|admin
    password_hash: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    totp_secret: Mapped[str | None] = mapped_column(Text, nullable=True)  # set at setup, used once enabled
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    totp_last_step: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # replay guard
    totp_backup: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list, server_default="{}")  # sha256
    mfa_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    mfa_locked_until: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    session_epoch: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # +1 ends all sessions
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class RevokedSessionRow(Base):
    """Signed-out sessions; kept until every token of the session has expired (D-102)."""

    __tablename__ = "revoked_sessions"
    sid: Mapped[str] = mapped_column(String(32), primary_key=True)
    expires_at: Mapped[datetime] = mapped_column(TS)


# Wide measurement table: frequently used normalized points as columns, the rest in `extra`.
MEASUREMENT_COLUMNS: tuple[str, ...] = (
    "ac_power_w",
    "ac_voltage_v",
    "ac_current_a",
    "frequency_hz",
    "cos_phi",
    "dc1_power_w",
    "dc1_voltage_v",
    "dc1_current_a",
    "dc2_power_w",
    "dc2_voltage_v",
    "dc2_current_a",
    "energy_day_wh",
    "energy_total_wh",
    "temp_inverter_c",
    "temp_booster_c",
    "iso_resistance_mohm",
)
MEASUREMENT_INT_COLUMNS: tuple[str, ...] = ("state", "inverter_state", "alarm")


class MeasurementRow(Base):
    __tablename__ = "measurements"
    ts: Mapped[datetime] = mapped_column(TS, primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32))
    ac_power_w: Mapped[float | None] = mapped_column(Float)
    ac_voltage_v: Mapped[float | None] = mapped_column(Float)
    ac_current_a: Mapped[float | None] = mapped_column(Float)
    frequency_hz: Mapped[float | None] = mapped_column(Float)
    cos_phi: Mapped[float | None] = mapped_column(Float)
    dc1_power_w: Mapped[float | None] = mapped_column(Float)
    dc1_voltage_v: Mapped[float | None] = mapped_column(Float)
    dc1_current_a: Mapped[float | None] = mapped_column(Float)
    dc2_power_w: Mapped[float | None] = mapped_column(Float)
    dc2_voltage_v: Mapped[float | None] = mapped_column(Float)
    dc2_current_a: Mapped[float | None] = mapped_column(Float)
    energy_day_wh: Mapped[float | None] = mapped_column(Float)
    energy_total_wh: Mapped[float | None] = mapped_column(Float)
    temp_inverter_c: Mapped[float | None] = mapped_column(Float)
    temp_booster_c: Mapped[float | None] = mapped_column(Float)
    iso_resistance_mohm: Mapped[float | None] = mapped_column(Float)
    state: Mapped[int | None] = mapped_column(Integer)
    inverter_state: Mapped[int | None] = mapped_column(Integer)
    alarm: Mapped[int | None] = mapped_column(Integer)
    extra: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


Index("ix_measurements_org_ts", MeasurementRow.org_id, MeasurementRow.ts.desc())


class DeviceStatusRow(Base):
    __tablename__ = "device_status"
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(16), default="unknown")  # online|offline|unknown
    last_seen: Mapped[datetime | None] = mapped_column(TS)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    last_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    static_info: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class GatewayHealthRow(Base):
    """Latest communication health per gateway (overwritten by the collector)."""

    __tablename__ = "gateway_health"
    gateway_id: Mapped[int] = mapped_column(ForeignKey("gateways.id", ondelete="CASCADE"), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    ts: Mapped[datetime] = mapped_column(TS)
    connected: Mapped[bool] = mapped_column(Boolean)
    p50_ms: Mapped[float | None] = mapped_column(Float)
    p95_ms: Mapped[float | None] = mapped_column(Float)
    error_rate: Mapped[float] = mapped_column(Float, default=0.0)
    fast_round_s: Mapped[float | None] = mapped_column(Float)
    last_ok_at: Mapped[datetime | None] = mapped_column(TS)
    devices_online: Mapped[int] = mapped_column(Integer, default=0)
    devices_offline: Mapped[int] = mapped_column(Integer, default=0)
    devices_unknown: Mapped[int] = mapped_column(Integer, default=0)
    requests: Mapped[int] = mapped_column(BigInteger, default=0)


class EventRow(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32))
    ts: Mapped[datetime] = mapped_column(TS)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))  # alarm|comm|command|system
    severity: Mapped[str] = mapped_column(String(16), default="info")  # info|warning|critical
    code: Mapped[str | None] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    cleared_at: Mapped[datetime | None] = mapped_column(TS)
    ack_at: Mapped[datetime | None] = mapped_column(TS)
    ack_by: Mapped[str | None] = mapped_column(String(254))


Index("ix_events_org_ts", EventRow.org_id, EventRow.ts.desc())


class NotificationRow(Base):
    """Notification outbox (Faz 5/03): written with the alarm change, sent by ``sunowl notify``.

    ``change``: open | reopen | clear | summary. ``key`` makes the daily summary idempotent across restarts.
    ``result`` holds the per-rule outcome ("sent", "skipped:<why>", "error:<msg>").
    """

    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32))
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    change: Mapped[str] = mapped_column(String(16))
    ts: Mapped[datetime] = mapped_column(TS)
    key: Mapped[str | None] = mapped_column(String(64), unique=True)
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


Index(
    "ix_notifications_pending",
    NotificationRow.org_id,
    NotificationRow.id,
    postgresql_where=NotificationRow.sent_at.is_(None),
)


class PriceRow(Base):
    """Hourly market price (Faz 6/01), per org (every record carries org_id). ``ts`` = start of the hour, UTC.

    ``source``: epias | manual | sim. Fetched prices never overwrite a manual entry (D-059).
    """

    __tablename__ = "prices"
    org_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    market: Mapped[str] = mapped_column(String(16), primary_key=True)  # "PTF"
    ts: Mapped[datetime] = mapped_column(TS, primary_key=True)
    price: Mapped[float] = mapped_column(Float)  # TRY/MWh
    source: Mapped[str] = mapped_column(String(16))
    fetched_at: Mapped[datetime] = mapped_column(TS)


class CurtailRuleRow(Base):
    """Automatic curtailment rule (Faz 6/03b): ``kind`` schedule | price, ``spec`` = ScheduleRule / PriceRule JSON."""

    __tablename__ = "curtail_rules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(16))
    name: Mapped[str] = mapped_column(String(64))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    spec: Mapped[dict[str, Any]] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(TS)
    updated_by: Mapped[str] = mapped_column(String(254))


class CommandRow(Base):
    """Every write goes through here (D-012). State machine: sunowl/control/commands.py; transitions -> audit_log."""

    __tablename__ = "commands"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    requested_by: Mapped[str] = mapped_column(String(254))
    site_id: Mapped[int | None] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))  # single-device target
    cmd_type: Mapped[str] = mapped_column(String(32))
    target: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict
    )  # {"devices": [...]} | {"site_id"} | {"site_id", "tag"}
    mode: Mapped[str | None] = mapped_column(String(16))  # dynamic | permanent (set_power)
    params: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(16), default="requested", index=True)
    approval_required: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by: Mapped[str | None] = mapped_column(String(254))
    approved_at: Mapped[datetime | None] = mapped_column(TS)
    expires_at: Mapped[datetime | None] = mapped_column(TS)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class CurtailmentRow(Base):
    """Active power limit per device (Faz 4/03): dynamic rows are kept alive, permanent rows are watched."""

    __tablename__ = "active_curtailments"
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    command_id: Mapped[int | None] = mapped_column(ForeignKey("commands.id", ondelete="SET NULL"))
    mode: Mapped[str] = mapped_column(String(16))  # dynamic | permanent
    pct: Mapped[float] = mapped_column(Float)
    set_at: Mapped[datetime] = mapped_column(TS)
    refreshed_at: Mapped[datetime] = mapped_column(TS)
    until: Mapped[datetime | None] = mapped_column(TS)  # planned end (permanent: 'forgotten' warning after it)
    failures: Mapped[int] = mapped_column(Integer, default=0)  # consecutive keepalive failures
    last_error: Mapped[str | None] = mapped_column(Text)
    warned_at: Mapped[datetime | None] = mapped_column(TS)


class CurtailIntervalRow(Base):
    """History of active power limits per device (Faz 7/01): opened when a limit is recorded, closed on reset,
    a different limit or lease lapse. Source for curtailment hours and estimated loss."""

    __tablename__ = "curtail_intervals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32))
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    command_id: Mapped[int | None] = mapped_column(ForeignKey("commands.id", ondelete="SET NULL"))
    pct: Mapped[float] = mapped_column(Float)
    start: Mapped[datetime] = mapped_column(TS)
    end: Mapped[datetime | None] = mapped_column(TS)


Index("ix_curtail_intervals_org_start", CurtailIntervalRow.org_id, CurtailIntervalRow.start)
Index("ix_curtail_intervals_device_open", CurtailIntervalRow.device_id, CurtailIntervalRow.end)


class EnergyDailyRow(Base):
    """Daily rollup per device and local day (Faz 7/01, D-066). Recomputed idempotently by ``sunowl rollup``."""

    __tablename__ = "energy_daily"
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    energy_wh: Mapped[float] = mapped_column(Float)
    curtail_loss_wh: Mapped[float] = mapped_column(Float)
    curtailed_slots: Mapped[int] = mapped_column(Integer)  # 15-min slots with a limit below 100 %
    production_slots: Mapped[int] = mapped_column(Integer)
    available_slots: Mapped[int] = mapped_column(Integer)
    planned_out_slots: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # down in maintenance
    counter_breaks: Mapped[int] = mapped_column(Integer, default=0)
    perf_yield: Mapped[float] = mapped_column(Float, default=0.0)  # Wh/kW in comparable slots (Faz 7/02)
    perf_ref: Mapped[float] = mapped_column(Float, default=0.0)  # peer median Wh/kW, same slots
    computed_at: Mapped[datetime] = mapped_column(TS)


class SiteDailyRow(Base):
    """Daily site totals (Faz 8/05b, D-078): inverter sum, grid meter export/import, POA irradiation, PR."""

    __tablename__ = "site_daily"
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    inverter_wh: Mapped[float] = mapped_column(Float)
    export_wh: Mapped[float | None] = mapped_column(Float, nullable=True)
    import_wh: Mapped[float | None] = mapped_column(Float, nullable=True)
    # reactive energy drawn while not exporting (ek/04a1, D-092): inductive / capacitive, varh; None = no meter Q
    reactive_ind_varh: Mapped[float | None] = mapped_column(Float, nullable=True)
    reactive_cap_varh: Mapped[float | None] = mapped_column(Float, nullable=True)
    irradiation_wh_m2: Mapped[float | None] = mapped_column(Float, nullable=True)
    pr: Mapped[float | None] = mapped_column(Float, nullable=True)
    computed_at: Mapped[datetime] = mapped_column(TS)


class ReportDeliveryRow(Base):
    """Report e-mail outbox (Faz 7/04b): one row per site, period and mailing list; ``key`` makes queueing
    idempotent, ``sent_at`` / ``attempts`` / ``next_try`` drive retries."""

    __tablename__ = "report_deliveries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32))
    key: Mapped[str] = mapped_column(String(200), unique=True)  # kind|period|site|recipients hash
    kind: Mapped[str] = mapped_column(String(16))  # daily | monthly
    site_code: Mapped[str] = mapped_column(String(32))
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    recipients: Mapped[list[str]] = mapped_column(ARRAY(Text))
    formats: Mapped[list[str]] = mapped_column(ARRAY(Text))
    lang: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(TS)
    next_try: Mapped[datetime] = mapped_column(TS)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    sent_at: Mapped[datetime | None] = mapped_column(TS)
    failed: Mapped[bool] = mapped_column(Boolean, default=False)
    last_error: Mapped[str | None] = mapped_column(Text)


class ServiceHeartbeatRow(Base):
    """Liveness of long-running processes (collector, schedule, rollup, notify, reports, backup, api), D-084."""

    __tablename__ = "service_heartbeats"
    service: Mapped[str] = mapped_column(String(32), primary_key=True)
    instance: Mapped[str] = mapped_column(String(128), primary_key=True)  # host:pid
    org_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    version: Mapped[str] = mapped_column(String(32))
    started_at: Mapped[datetime] = mapped_column(TS)
    last_seen: Mapped[datetime] = mapped_column(TS)
    interval_s: Mapped[float] = mapped_column(Float)
    info: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


class LicenseRow(Base):
    """The installation's signed licence and grace-period state (one row, id 1), D-085. Platform-level: no org."""

    __tablename__ = "license"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    installed_at: Mapped[datetime | None] = mapped_column(TS, nullable=True)
    installed_by: Mapped[str | None] = mapped_column(String(254), nullable=True)
    first_seen: Mapped[datetime] = mapped_column(TS)
    over_since: Mapped[datetime | None] = mapped_column(TS, nullable=True)


class MaintenanceRow(Base):
    """Maintenance window or alarm mute (ek/03, D-091).

    Scope: site, optionally narrowed to a gateway or one device. ``code`` NULL = maintenance window (all alarms in
    scope are recorded but not notified; planned outage in availability); ``code`` set = mute of that alarm code only.
    Effective end = ``ended_at`` (ended early) or ``ends_at``. ``summary_done``: the end-of-window summary was queued.
    """

    __tablename__ = "maintenance"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    site_id: Mapped[int] = mapped_column(ForeignKey("sites.id", ondelete="CASCADE"))
    gateway_id: Mapped[int | None] = mapped_column(ForeignKey("gateways.id", ondelete="CASCADE"))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    code: Mapped[str | None] = mapped_column(String(64))
    starts_at: Mapped[datetime] = mapped_column(TS)
    ends_at: Mapped[datetime] = mapped_column(TS)
    ended_at: Mapped[datetime | None] = mapped_column(TS)
    reason: Mapped[str] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(254))
    created_at: Mapped[datetime] = mapped_column(TS)
    summary_done: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


Index("ix_maintenance_org_ends", MaintenanceRow.org_id, MaintenanceRow.ends_at)


class AuditRow(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    org_id: Mapped[str] = mapped_column(String(32), index=True)
    ts: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    actor: Mapped[str] = mapped_column(String(254))
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str | None] = mapped_column(Text)
    data: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
