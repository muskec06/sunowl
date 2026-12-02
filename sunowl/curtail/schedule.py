"""Calendar based curtailment rules and the plan generator (Faz 6/02). Pure: no I/O, no clock.

A rule says "on these weekdays, between these local times, limit these devices (site or tag) to a preset
or a %". The generator turns the rules into a 15-minute setpoint timeline per device; consecutive slots
with the same setpoint are merged into segments. No rule = no limit (100 %).

Conflicts: higher ``priority`` wins; on a tie the lower setpoint wins (stricter is the safe side of a grid
or contract limit).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from typing import Annotated, Literal, Protocol
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sunowl.core.models import Device, Fleet

SLOT = timedelta(minutes=15)
HHMM = Annotated[str, Field(pattern=r"^(([01]\d|2[0-3]):(00|15|30|45)|24:00)$")]
PresetName = Literal["high", "med", "low"]
HolidayMode = Literal["any", "skip", "only"]


def _hm(s: str) -> time:
    return time(0) if s == "24:00" else time(int(s[:2]), int(s[3:]))


class ScheduleRule(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1, max_length=64)
    enabled: bool = True
    days: tuple[int, ...] = (0, 1, 2, 3, 4, 5, 6)  # ISO weekday - 1: 0 = Monday
    start: HHMM = "00:00"  # local, 15-minute grid
    end: HHMM = "24:00"  # exclusive; end <= start wraps past midnight (belongs to the start day)
    sites: tuple[str, ...] = ()  # site codes; with tags empty and sites empty = whole fleet
    tags: tuple[str, ...] = ()  # device tags (any match)
    preset: PresetName | None = None
    pct: float | None = Field(default=None, ge=0, le=100)
    valid_from: date | None = None
    valid_to: date | None = None  # inclusive
    holidays: HolidayMode = "any"  # skip: not on holidays; only: only on holidays
    except_dates: tuple[date, ...] = ()
    priority: int = 0

    @model_validator(mode="after")
    def _check(self) -> ScheduleRule:
        if (self.preset is None) == (self.pct is None):
            raise ValueError("kural: preset veya pct'den tam olarak biri verilmeli")
        if not self.days or any(d not in range(7) for d in self.days):
            raise ValueError("kural: günler 0 (Pazartesi) .. 6 (Pazar)")
        if self.start == "24:00":
            raise ValueError("kural: başlangıç 24:00 olamaz")
        if self.valid_from and self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("kural: valid_to valid_from'dan önce")
        return self

    def active_day(self, day: date, holidays: frozenset[date]) -> bool:
        if not self.enabled or day.weekday() not in self.days or day in self.except_dates:
            return False
        if (self.valid_from and day < self.valid_from) or (self.valid_to and day > self.valid_to):
            return False
        is_holiday = day in holidays
        return not (self.holidays == "skip" and is_holiday) and not (self.holidays == "only" and not is_holiday)

    def window(self, day: date, tz: ZoneInfo) -> tuple[datetime, datetime]:
        """UTC [start, end) of this rule on local ``day``."""
        a = datetime.combine(day, _hm(self.start), tz)
        end_day = day + timedelta(days=1) if self.end == "24:00" or _hm(self.end) <= _hm(self.start) else day
        b = datetime.combine(end_day, _hm(self.end), tz)
        return a.astimezone(UTC), b.astimezone(UTC)

    def matches(self, site: str, device: Device) -> bool:
        if self.sites and site not in self.sites:
            return False
        return not self.tags or any(t in device.tags for t in self.tags)

    def setpoint(self, device: Device) -> float:
        if self.pct is not None:
            return self.pct
        assert self.preset is not None
        return float(getattr(device.presets, self.preset))


class Leveled(Protocol):
    """Anything that limits matching devices over a window: a schedule rule or a price rule tier."""

    @property
    def name(self) -> str: ...
    @property
    def priority(self) -> int: ...
    def matches(self, site: str, device: Device) -> bool: ...
    def setpoint(self, device: Device) -> float: ...


Window = tuple[Leveled, datetime, datetime]  # UTC [start, end)


@dataclass(frozen=True)
class Segment:
    start: datetime  # UTC, inclusive
    end: datetime  # UTC, exclusive
    pct: float
    rule: str


DeviceKey = tuple[str, str]  # (site code, device name)


def _better(a: tuple[int, float, str] | None, b: tuple[int, float, str]) -> bool:
    """b beats a: higher priority, then lower setpoint, then rule name (deterministic)."""
    if a is None:
        return True
    ka, kb = (a[0], -a[1]), (b[0], -b[1])
    return kb > ka if kb != ka else b[2] < a[2]


def build_plan(
    fleet: Fleet,
    rules: Sequence[ScheduleRule],
    start: datetime,
    end: datetime,
    holidays: Iterable[date] = (),
    extra: Sequence[Window] = (),
) -> dict[DeviceKey, list[Segment]]:
    """Setpoint segments per enabled device within [start, end) (UTC, aligned down/up to 15 min).

    ``extra``: windows from other rule kinds (price rules, Faz 6/03), resolved together with the
    schedule rules. Devices without any active rule are absent (no limit)."""
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start/end must be timezone-aware")
    t0 = _floor(start.astimezone(UTC))
    t1 = _ceil(end.astimezone(UTC))
    hol = frozenset(holidays)
    out: dict[DeviceKey, list[Segment]] = {}
    n = int((t1 - t0) / SLOT)
    for site in fleet.sites:
        tz = ZoneInfo(site.tz)
        # rule windows overlapping [t0, t1) for this site, in UTC; a window can start the previous day
        first = t0.astimezone(tz).date() - timedelta(days=1)
        last = t1.astimezone(tz).date()
        windows: list[Window] = [(w, max(a, t0), min(b, t1)) for w, a, b in extra if a < t1 and b > t0]
        for r in rules:
            d = first
            while d <= last:
                if r.active_day(d, hol):
                    a, b = r.window(d, tz)
                    if a < t1 and b > t0:
                        windows.append((r, max(a, t0), min(b, t1)))
                d += timedelta(days=1)
        if not windows:
            continue
        for gw in site.gateways:
            for dev in gw.devices:
                if not dev.enabled or dev.kind != "inverter":
                    continue
                slots: list[tuple[int, float, str] | None] = [None] * n
                for r, a, b in windows:
                    if not r.matches(site.code, dev):
                        continue
                    cand = (r.priority, r.setpoint(dev), r.name)
                    for i in range(int((a - t0) / SLOT), int((b - t0) / SLOT)):
                        if _better(slots[i], cand):
                            slots[i] = cand
                segs = _merge(slots, t0)
                if segs:
                    out[(site.code, dev.name)] = segs
    return out


def _merge(slots: Sequence[tuple[int, float, str] | None], t0: datetime) -> list[Segment]:
    segs: list[Segment] = []
    for i, s in enumerate(slots):
        if s is None:
            continue
        ts = t0 + i * SLOT
        prev = segs[-1] if segs else None
        if prev is not None and prev.end == ts and prev.pct == s[1] and prev.rule == s[2]:
            segs[-1] = Segment(prev.start, ts + SLOT, prev.pct, prev.rule)
        else:
            segs.append(Segment(ts, ts + SLOT, s[1], s[2]))
    return segs


@dataclass(frozen=True)
class Band:
    """Site view of a plan: between ``start`` and ``end`` ``devices`` inverters are limited to min..max %."""

    start: datetime
    end: datetime
    min_pct: float
    max_pct: float
    devices: int
    rules: tuple[str, ...]


def site_bands(plan: dict[DeviceKey, list[Segment]], site: str) -> list[Band]:
    segs = [s for (code, _), v in plan.items() if code == site for s in v]
    cuts = sorted({s.start for s in segs} | {s.end for s in segs})
    out: list[Band] = []
    for a, b in pairwise(cuts):
        live = [s for s in segs if s.start <= a and s.end >= b]
        if not live:
            continue
        band = Band(
            a, b, min(s.pct for s in live), max(s.pct for s in live), len(live), tuple(sorted({s.rule for s in live}))
        )
        prev = out[-1] if out else None
        if (
            prev
            and prev.end == a
            and (prev.min_pct, prev.max_pct, prev.devices, prev.rules)
            == (
                band.min_pct,
                band.max_pct,
                band.devices,
                band.rules,
            )
        ):
            out[-1] = Band(prev.start, b, band.min_pct, band.max_pct, band.devices, band.rules)
        else:
            out.append(band)
    return out


def setpoint_at(segments: Sequence[Segment], t: datetime) -> float | None:
    """Planned % at ``t`` (None = no limit)."""
    for s in segments:
        if s.start <= t < s.end:
            return s.pct
    return None


def _floor(t: datetime) -> datetime:
    return t - timedelta(minutes=t.minute % 15, seconds=t.second, microseconds=t.microsecond)


def _ceil(t: datetime) -> datetime:
    f = _floor(t)
    return f if f == t else f + SLOT
