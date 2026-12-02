"""Price (PTF) based curtailment rules (Faz 6/03a). Pure: hourly prices in, plan windows out.

A rule has tiers "price <= max_price -> preset/%"; the lowest matching tier applies (e.g. <= 0 -> 0 %,
<= 500 -> low, <= 1000 -> med). Tightening is immediate; relaxing needs the price to clear the current
tier by ``hysteresis`` (TRY/MWh) and the tier to have held ``min_hold_h`` hours, so setpoints do not flap.
An hour without a price means no limit from price rules (fail-safe: produce).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sunowl.core.models import Device
from sunowl.curtail.schedule import PresetName, Window

HOUR = timedelta(hours=1)


class Tier(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    max_price: float  # TRY/MWh, inclusive
    preset: PresetName | None = None
    pct: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def _one(self) -> Tier:
        if (self.preset is None) == (self.pct is None):
            raise ValueError("kademe: preset veya pct'den tam olarak biri verilmeli")
        return self

    def setpoint(self, device: Device) -> float:
        return self.pct if self.pct is not None else float(getattr(device.presets, str(self.preset)))


class PriceRule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    enabled: bool = True
    sites: tuple[str, ...] = ()
    tags: tuple[str, ...] = ()
    tiers: tuple[Tier, ...] = Field(min_length=1)
    hysteresis: float = Field(default=0, ge=0)  # TRY/MWh
    min_hold_h: int = Field(default=1, ge=1, le=24)
    priority: int = 0

    @model_validator(mode="after")
    def _sorted(self) -> PriceRule:
        caps = [t.max_price for t in self.tiers]
        if len(set(caps)) != len(caps):
            raise ValueError("kademe eşikleri tekrarlı olamaz")
        object.__setattr__(self, "tiers", tuple(sorted(self.tiers, key=lambda t: t.max_price)))
        return self

    def matches(self, site: str, device: Device) -> bool:
        if self.sites and site not in self.sites:
            return False
        return not self.tags or any(t in device.tags for t in self.tags)


@dataclass(frozen=True)
class TierLevel:
    """One tier of a price rule as a plan window owner (satisfies schedule.Leveled)."""

    rule: PriceRule
    tier: Tier

    @property
    def name(self) -> str:
        return f"{self.rule.name} ≤{self.tier.max_price:g}"

    @property
    def priority(self) -> int:
        return self.rule.priority

    def matches(self, site: str, device: Device) -> bool:
        return self.rule.matches(site, device)

    def setpoint(self, device: Device) -> float:
        return self.tier.setpoint(device)


def tier_series(rule: PriceRule, prices: Sequence[tuple[datetime, float]]) -> list[tuple[datetime, int | None]]:
    """Tier index per priced hour after hysteresis and minimum hold (None = no limit)."""
    tiers = rule.tiers
    out: list[tuple[datetime, int | None]] = []
    cur: int | None = None
    held = 0
    prev_ts: datetime | None = None
    for ts, price in sorted(prices):
        if prev_ts is not None and ts - prev_ts != HOUR:
            cur, held = None, 0  # gap in prices: start over
        prev_ts = ts
        raw = next((i for i, t in enumerate(tiers) if price <= t.max_price), None)
        if cur is None or (raw is not None and raw <= cur):
            new = raw
        elif held < rule.min_hold_h:
            new = cur
        else:
            new = next((i for i in range(cur, len(tiers)) if price <= tiers[i].max_price + rule.hysteresis), None)
        held = held + 1 if new == cur and new is not None else (1 if new is not None else 0)
        cur = new
        out.append((ts, cur))
    return out


def price_windows(rules: Sequence[PriceRule], prices: Sequence[tuple[datetime, float]]) -> list[Window]:
    """Plan windows (hourly, merged) for ``schedule.build_plan(extra=...)``."""
    out: list[Window] = []
    for r in rules:
        if not r.enabled:
            continue
        run: tuple[int, datetime, datetime] | None = None
        for ts, i in tier_series(r, prices):
            if run is not None and (i != run[0] or ts != run[2]):
                out.append((TierLevel(r, r.tiers[run[0]]), run[1], run[2]))
                run = None
            if i is not None:
                run = (i, run[1] if run else ts, ts + HOUR)
        if run is not None:
            out.append((TierLevel(r, r.tiers[run[0]]), run[1], run[2]))
    return out
