"""Command model: types, targets, the status state machine and approval rules (pure, no I/O).

requested -> approved -> queued -> sent -> verified | partial | failed
any non-final state before 'sent' can also end as expired / cancelled; 'requested' can be rejected.
Every transition is recorded in audit_log by sunowl.control.service.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sunowl.core.models import ControlPolicy, CurtailMode


class CommandType(StrEnum):
    SET_POWER = "set_power"
    RESET_POWER = "reset_power"
    REMOTE_ON = "remote_on"
    REMOTE_OFF = "remote_off"
    RESET_ALARMS = "reset_alarms"
    # Reactive (ek/04b, D-095): permanent mode only; sign as the inverter documents it:
    # negative = over-excited (capacitive injection), positive = under-excited (inductive).
    SET_REACTIVE = "set_reactive"
    SET_POWER_FACTOR = "set_power_factor"
    RESET_REACTIVE = "reset_reactive"


class Status(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    QUEUED = "queued"
    SENT = "sent"
    VERIFIED = "verified"
    PARTIAL = "partial"
    FAILED = "failed"
    EXPIRED = "expired"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


FINAL: frozenset[Status] = frozenset(
    {Status.VERIFIED, Status.PARTIAL, Status.FAILED, Status.EXPIRED, Status.REJECTED, Status.CANCELLED}
)

TRANSITIONS: dict[Status, frozenset[Status]] = {
    Status.REQUESTED: frozenset({Status.APPROVED, Status.REJECTED, Status.CANCELLED, Status.EXPIRED}),
    Status.APPROVED: frozenset({Status.QUEUED, Status.CANCELLED, Status.EXPIRED}),
    Status.QUEUED: frozenset({Status.SENT, Status.FAILED, Status.CANCELLED, Status.EXPIRED}),
    # once frames are on the wire there is no cancel: the result must be verified by read-back
    Status.SENT: frozenset({Status.VERIFIED, Status.PARTIAL, Status.FAILED}),
}


class TransitionError(ValueError):
    pass


class PermissionDenied(PermissionError):
    pass


def check_transition(current: Status, new: Status) -> None:
    if new not in TRANSITIONS.get(current, frozenset()):
        raise TransitionError(f"geçersiz durum geçişi: {current} → {new}")


class Target(BaseModel):
    """Explicit device ids, a whole site, or the devices of one site that carry a tag (D-101)."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    devices: tuple[int, ...] | None = None
    site_id: int | None = None
    tag: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def _one(self) -> Target:
        if (self.devices is None) == (self.site_id is None and self.tag is None):
            raise ValueError("hedef: ya devices ya da site_id (isteğe bağlı tag ile) verilmeli")
        if self.tag is not None and self.site_id is None:
            raise ValueError("hedef: tag yalnız site_id ile verilir (etiket tek sahayla sınırlıdır)")
        if self.devices is not None and (not self.devices or len(set(self.devices)) != len(self.devices)):
            raise ValueError("hedef: cihaz listesi boş ya da tekrarlı olamaz")
        return self

    @property
    def site_wide(self) -> bool:
        return self.devices is None


class CommandRequest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    cmd_type: CommandType
    target: Target
    pct: float | None = Field(default=None, ge=0, le=100)  # set_power only
    mode: CurtailMode | None = None  # set_power only; default from site config (D-007)
    until: datetime | None = None  # set_power only: planned end (permanent limits are flagged after it)
    q_pct: float | None = Field(default=None, ge=-80, le=80)  # set_reactive: Q as % of nominal
    pf: float | None = Field(default=None, ge=-1, le=1)  # set_power_factor: -1..-0.8 or 0.8..1
    reason: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def _params(self) -> CommandRequest:
        if self.cmd_type is CommandType.SET_POWER:
            if self.pct is None:
                raise ValueError("set_power için pct (0–100) gerekli")
        elif self.pct is not None or self.mode is not None or self.until is not None:
            raise ValueError(f"{self.cmd_type} pct/mode/until almaz")
        if (self.cmd_type is CommandType.SET_REACTIVE) != (self.q_pct is not None):
            raise ValueError("q_pct (−80…80) yalnız ve mutlaka set_reactive ile")
        if (self.cmd_type is CommandType.SET_POWER_FACTOR) != (self.pf is not None):
            raise ValueError("pf yalnız ve mutlaka set_power_factor ile")
        if self.pf is not None and abs(self.pf) < 0.8:
            raise ValueError("pf −1…−0,8 veya 0,8…1 olmalı")
        if self.until is not None and self.until.tzinfo is None:
            raise ValueError("until saat dilimi içermeli")
        return self

    def params(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        if self.pct is not None:
            out["pct"] = self.pct
        if self.q_pct is not None:
            out["q_pct"] = self.q_pct
        if self.pf is not None:
            out["pf"] = self.pf
        if self.until is not None:
            out["until"] = self.until.astimezone(UTC).isoformat()
        if self.reason:
            out["reason"] = self.reason
        return out


Role = Literal["viewer", "operator", "admin"]
_RANK: dict[str, int] = {"viewer": 1, "operator": 2, "admin": 3}


def needs_approval(req: CommandRequest, policy: ControlPolicy) -> bool:
    return (policy.site_wide_needs_approval and req.target.site_wide) or req.cmd_type.value in policy.approval_types


def can_request(role: str) -> bool:
    return _RANK.get(role, 0) >= _RANK["operator"]


def check_approver(role: str, approver: str, requester: str, policy: ControlPolicy) -> None:
    """Second-person rule: approver must have the policy role and differ from the requester."""
    if _RANK.get(role, 0) < _RANK[policy.approver_role]:
        raise PermissionDenied(f"onay için {policy.approver_role} rolü gerekli")
    if approver.strip().lower() == requester.strip().lower():
        raise PermissionDenied("komutu isteyen kişi onaylayamaz (ikinci kişi kuralı)")


def deadline(status: Status, since: datetime, policy: ControlPolicy) -> datetime | None:
    """When a command in `status` (entered at `since`) expires; None for states that cannot expire."""
    if status in (Status.REQUESTED, Status.APPROVED):
        return since + timedelta(minutes=policy.approval_ttl_min)
    if status is Status.QUEUED:
        return since + timedelta(minutes=policy.execute_ttl_min)
    return None
