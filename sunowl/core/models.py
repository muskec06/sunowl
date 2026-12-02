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
    nominal_kw: float = Field(gt=0)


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
    curtail_mode: CurtailMode = CurtailMode.DYNAMIC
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
        return self

    def devices(self) -> list[tuple[Gateway, Device]]:
        return [(g, d) for g in self.gateways for d in g.devices]


class Org(_Model):
    id: Code
    name: str = Field(min_length=1)


class ControlPolicy(_Model):
    """Approval rules for control commands (Faz 4). Site-wide and remote_off need a second person by default."""

    approval_types: tuple[str, ...] = ("remote_off",)
    site_wide_needs_approval: bool = True  # target = whole site or a tag
    approver_role: Literal["operator", "admin"] = "admin"
    approval_ttl_min: int = Field(default=30, ge=1, le=24 * 60)  # requested/approved commands expire after this
    execute_ttl_min: int = Field(default=10, ge=1, le=24 * 60)  # queued/sent commands must finish within this
    # dynamic limits: inverter falls back to 100% after this (ABB reg 504, default 2 min); refreshed at half of it
    dynamic_timeout_s: int = Field(default=120, ge=20, le=24 * 3600)
    permanent_reminder_h: int = Field(default=24, ge=1, le=24 * 365)  # permanent limit without 'until' -> warning


class Fleet(_Model):
    org: Org
    polling: Polling = Polling()
    control: ControlPolicy = ControlPolicy()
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
