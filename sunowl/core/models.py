"""Domain model: org -> site -> gateway -> device (fleet configuration)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Code = Annotated[str, Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")]
Percent = Annotated[float, Field(ge=0, le=100)]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CurtailMode(StrEnum):
    DYNAMIC = "dynamic"  # keepalive; inverter falls back to 100% on timeout (D-007)
    PERMANENT = "permanent"


class GatewayProtocol(StrEnum):
    TCP = "tcp"  # Modbus TCP (MBAP) to a TCP->RTU gateway
    RTU_OVER_TCP = "rtu_over_tcp"  # raw RTU frames over a TCP socket


class Presets(_Model):
    """Quick curtailment presets as % of nominal power."""

    high: Percent = 100
    med: Percent = 60
    low: Percent = 30


class Device(_Model):
    name: str = Field(min_length=1, max_length=64)
    slave_id: int = Field(ge=1, le=247)
    profile: str = Field(min_length=1)
    tags: tuple[str, ...] = ()
    presets: Presets = Presets()
    enabled: bool = True
    kind: Literal["inverter", "meter", "weather"] = "inverter"  # must match the profile's meta.kind
    nominal_kw: float = Field(default=0, ge=0, description="inverter AC rating; meter: export limit (optional)")

    @model_validator(mode="after")
    def _check_kind(self) -> Device:
        if self.kind == "inverter" and self.nominal_kw <= 0:
            raise ValueError(f"{self.name}: inverter için nominal_kw > 0 olmalı")
        return self


class Polling(_Model):
    """Read periods per block group (seconds). ``optional_s`` None = optional blocks not polled."""

    fast_s: float = Field(default=10, gt=0)
    slow_s: float = Field(default=60, gt=0)
    static_s: float = Field(default=3600, gt=0)
    optional_s: float | None = Field(default=None, gt=0)


class Gateway(_Model):
    code: Code
    host: str = Field(min_length=1)
    port: int = Field(default=502, ge=1, le=65535)
    protocol: GatewayProtocol = GatewayProtocol.TCP
    timeout_s: float = Field(default=1.0, gt=0, le=30)
    inter_request_delay_ms: int = Field(default=20, ge=0, le=5000)
    polling: Polling | None = None  # overrides Fleet.polling
    # write lock (D-090): None = inherit the site's value; False = the driver refuses every write to this line
    writes: bool | None = None
    devices: tuple[Device, ...] = ()

    @model_validator(mode="after")
    def _unique_slaves(self) -> Gateway:
        seen: dict[int, str] = {}
        for d in self.devices:
            if d.slave_id in seen:
                raise ValueError(
                    f"gateway {self.code}: slave_id {d.slave_id} tekrar ediyor ({seen[d.slave_id]}, {d.name})"
                )
            seen[d.slave_id] = d.name
        return self


class Site(_Model):
    code: Code
    name: str = Field(min_length=1)
    tz: str = "Europe/Istanbul"
    installed_kw: float = Field(gt=0)
    dc_kwp: float | None = Field(default=None, gt=0, description="PV peak power at STC (PR); default installed_kw")
    curtail_mode: CurtailMode = CurtailMode.DYNAMIC
    writes: bool = False  # write lock default (D-090): a real site is read-only until enabled explicitly
    # reactive penalty limits (ek/04a1, D-092): reactive / imported active energy per billing month, percent
    reactive_ind_limit_pct: float = Field(default=20, gt=0, le=100)
    reactive_cap_limit_pct: float = Field(default=15, gt=0, le=100)
    lat: float | None = Field(default=None, ge=-90, le=90)  # for sun position (night suppression)
    lon: float | None = Field(default=None, ge=-180, le=180)
    gateways: tuple[Gateway, ...] = ()

    @field_validator("tz")
    @classmethod
    def _valid_tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise ValueError(f"bilinmeyen saat dilimi: {v}") from e
        return v

    @model_validator(mode="after")
    def _unique_gateways(self) -> Site:
        codes = [g.code for g in self.gateways]
        dup = {c for c in codes if codes.count(c) > 1}
        if dup:
            raise ValueError(f"site {self.code}: tekrar eden gateway kodu {sorted(dup)}")
        if any(g.writes is None for g in self.gateways):  # resolve inheritance once: gateway.writes is always a bool
            gws = tuple(
                g if g.writes is not None else g.model_copy(update={"writes": self.writes}) for g in self.gateways
            )
            object.__setattr__(self, "gateways", gws)  # frozen model, still inside validation
        return self

    def devices(self) -> list[tuple[Gateway, Device]]:
        return [(g, d) for g in self.gateways for d in g.devices]


class Org(_Model):
    id: Code
    name: str = Field(min_length=1)


class ControlPolicy(_Model):
    """Approval rules for control commands (Faz 4). Site-wide and remote_off need a second person by default."""

    approval_types: tuple[str, ...] = ("remote_off", "set_reactive", "set_power_factor")  # D-095
    site_wide_needs_approval: bool = True  # target = whole site or a tag
    approver_role: Literal["operator", "admin"] = "admin"
    approval_ttl_min: int = Field(default=30, ge=1, le=24 * 60)  # requested/approved commands expire after this
    execute_ttl_min: int = Field(default=10, ge=1, le=24 * 60)  # queued/sent commands must finish within this
    # dynamic limits: inverter falls back to 100% after this (ABB reg 504, default 2 min); refreshed at half of it
    dynamic_timeout_s: int = Field(default=120, ge=20, le=24 * 3600)
    permanent_reminder_h: int = Field(default=24, ge=1, le=24 * 365)  # permanent limit without 'until' -> warning


class AlarmPolicy(_Model):
    """Alarm rules (Faz 5), times in seconds.

    A condition must hold ``*_for_s`` to open and be gone ``clear_s`` to close.
    """

    underperf_pct: float = Field(default=85, gt=0, lt=100)  # device below this % of the site peer median
    underperf_min_median_pct: float = Field(default=10, ge=0, le=100)  # of nominal; below = dawn/cloud, no check
    underperf_for_s: float = Field(default=900, ge=0)
    iso_min_mohm: float = Field(default=1.0, ge=0)
    iso_for_s: float = Field(default=60, ge=0)
    temp_max_c: float = Field(default=75, gt=0)
    temp_for_s: float = Field(default=300, ge=0)
    code_for_s: float = Field(default=0, ge=0)  # device alarm codes and fault states
    comm_for_s: float = Field(default=0, ge=0)  # the collector already waits 3 failures (D-033)
    clear_s: float = Field(default=120, ge=0)
    merge_s: float = Field(default=600, ge=0)  # reopen instead of a new alarm when it returns within this
    string_min_a: float = Field(default=1.0, ge=0)  # MPPT string median below this: no string check (low sun)
    string_low_pct: float = Field(default=75, gt=0, lt=100)  # string below this % of its MPPT median
    string_open_pct: float = Field(default=10, ge=0, lt=100)  # below this: open string / blown fuse
    string_for_s: float = Field(default=900, ge=0)  # passing clouds and partial shade settle within this
    night_elevation_deg: float = Field(default=3, ge=-18, le=30)  # sun below this: only gateway alarms


HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
Window = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$")]


class NotifyRule(_Model):
    """Who gets which alarm messages (Faz 5/03). Secrets (bot token, SMTP password) live in .env, not here."""

    name: str = Field(min_length=1)
    channel: Literal["telegram", "email", "fake"]
    to: tuple[str, ...] = Field(min_length=1)  # Telegram chat ids or e-mail addresses
    min_severity: Literal["info", "warning", "critical"] = "warning"
    sites: tuple[str, ...] = ()  # site codes; empty = all
    hours: Window | None = None  # local "HH:MM-HH:MM" (may wrap midnight); None = all day
    on_clear: bool = True
    summary: bool = True  # gets the daily summary
    # Escalation rule (ek/05, D-096): only alarms still open and unacknowledged this many minutes after opening;
    # such a rule gets nothing else (no open/clear/summary). Quiet hours do not apply; ``hours`` does.
    escalate_after_min: int | None = Field(default=None, ge=1, le=7 * 24 * 60)


class NotifyPolicy(_Model):
    rules: tuple[NotifyRule, ...] = ()
    quiet_hours: Window | None = "22:00-07:00"  # local; only quiet_min_severity and above go out
    quiet_min_severity: Literal["info", "warning", "critical"] = "critical"
    summary_at: Annotated[str, Field(pattern=HHMM)] | None = "08:00"  # local daily summary; None = off
    tz: str = "Europe/Istanbul"
    max_attempts: int = Field(default=5, ge=1)


class ReportRecipients(_Model):
    """One mailing list for site reports (Faz 7/04b)."""

    to: tuple[str, ...] = Field(min_length=1)
    sites: tuple[str, ...] = ()  # site codes; empty = all active sites
    daily: bool = True
    monthly: bool = True
    formats: tuple[Literal["pdf", "xlsx"], ...] = ("pdf", "xlsx")
    lang: Literal["tr", "en"] = "tr"


class ReportPolicy(_Model):
    recipients: tuple[ReportRecipients, ...] = ()
    send_at: Annotated[str, Field(pattern=HHMM)] = "07:00"  # local; daily = yesterday, on the 1st = last month
    tz: str = "Europe/Istanbul"
    max_attempts: int = Field(default=5, ge=1)


class Fleet(_Model):
    org: Org
    polling: Polling = Polling()
    control: ControlPolicy = ControlPolicy()
    alarms: AlarmPolicy = AlarmPolicy()
    notify: NotifyPolicy = NotifyPolicy()
    reports: ReportPolicy = ReportPolicy()
    sites: tuple[Site, ...] = ()

    @model_validator(mode="after")
    def _unique_sites(self) -> Fleet:
        codes = [s.code for s in self.sites]
        dup = {c for c in codes if codes.count(c) > 1}
        if dup:
            raise ValueError(f"tekrar eden saha kodu {sorted(dup)}")
        return self

    def device_count(self) -> int:
        return sum(len(g.devices) for s in self.sites for g in s.gateways)

    def profiles_used(self) -> set[str]:
        return {d.profile for s in self.sites for g in s.gateways for d in g.devices}
