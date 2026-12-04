"""Energy, curtailment loss and availability from measurements (pure functions, SI units).

Energy comes from the inverter's lifetime counter (``energy_total_wh``): consecutive differences are summed.
A difference that is negative (counter reset, replaced inverter) or larger than the inverter could have
produced (glitch) is not trusted: a lone outlier is skipped; a jump confirmed by the next sample becomes the
new baseline and the energy across the break is taken from the power integral instead (D-066).

Curtailment loss and availability are evaluated per 15-minute slot against a reference yield (W per kW
nominal): the median of the site's devices that are neither curtailed nor down in that slot, or, when no such
peer exists (whole site curtailed or offline), the site's typical profile for that time of day.
Performance (no irradiance sensor, so no PR): device yield / peer-median yield over comparable slots.
"""

from __future__ import annotations

import itertools
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

SLOT = timedelta(minutes=15)
CAP_MARGIN = 1.3  # a counter step may exceed nominal power x time by this factor (DC oversizing, clock skew)
CAP_SLACK_WH = 50.0  # counter resolution / rounding
POWER_GAP = timedelta(minutes=20)  # power samples further apart than this are not interpolated
DAY_HOURS = (6, 20)  # local hours used to share a multi-day counter gap between days
PRODUCING_W_PER_KW = 20.0  # reference yield above this = production slot (2 % of nominal)
DOWN_FRACTION = 0.01  # device below 1 % of nominal in a production slot (not curtailed) = unavailable
PERF_MIN_W_PER_KW = 200.0  # peer comparison only in slots with real sun (dawn/dusk ratios are noise)
PERF_MIN_PEERS = 3

Point = tuple[datetime, float]


# ---- energy from the counter ------------------------------------------------------------------------
def power_energy(power: Sequence[Point], a: datetime, b: datetime) -> float:
    """Trapezoid integral (Wh) of power samples over [a, b]; stretches without samples count as 0."""
    pts = sorted(power)
    total = 0.0
    for (t0, p0), (t1, p1) in itertools.pairwise(pts):
        if t1 <= a or t0 >= b or t1 - t0 > POWER_GAP:
            continue
        lo, hi = max(t0, a), min(t1, b)
        span = (t1 - t0).total_seconds()

        def at(t: datetime, t0: datetime = t0, p0: float = p0, p1: float = p1, span: float = span) -> float:
            return p0 + (p1 - p0) * (t - t0).total_seconds() / span

        total += (at(lo) + at(hi)) / 2 * (hi - lo).total_seconds() / 3600
    return total


def _split(e: float, a: datetime, b: datetime, tz: ZoneInfo) -> dict[date, float]:
    """Share energy of interval (a, b] between local days by overlap with daytime hours."""
    la, lb = a.astimezone(tz), b.astimezone(tz)
    if la.date() == lb.date() or e == 0:
        return {lb.date(): e}
    weights: dict[date, float] = {}
    d = la.date()
    while d <= lb.date():
        s = max(la, datetime.combine(d, time(DAY_HOURS[0]), tz))
        f = min(lb, datetime.combine(d, time(DAY_HOURS[1]), tz))
        if f > s:
            weights[d] = (f - s).total_seconds()
        d += timedelta(days=1)
    w = sum(weights.values())
    if not w:
        return {lb.date(): e}
    return {k: e * v / w for k, v in weights.items()}


@dataclass
class CounterResult:
    by_day: dict[date, float] = field(default_factory=dict[date, float])
    breaks: int = 0  # resets / jumps bridged with the power integral
    skipped: int = 0  # lone outliers ignored

    def add(self, e: float, a: datetime, b: datetime, tz: ZoneInfo) -> None:
        for d, v in _split(e, a, b, tz).items():
            self.by_day[d] = self.by_day.get(d, 0.0) + v


def counter_energy(counter: Sequence[Point], power: Sequence[Point], nominal_w: float, tz: ZoneInfo) -> CounterResult:
    """Energy per local day from lifetime counter samples (Wh), robust to resets and glitches."""

    def plausible(d: float, a: datetime, b: datetime) -> bool:
        return 0 <= d <= nominal_w * CAP_MARGIN * (b - a).total_seconds() / 3600 + CAP_SLACK_WH

    out = CounterResult()
    pts = sorted(counter)
    if not pts:
        return out
    base = pts[0]
    pending: Point | None = None
    for t, v in pts[1:]:
        if plausible(v - base[1], base[0], t):
            if pending is not None:
                out.skipped += 1
                pending = None
            out.add(v - base[1], base[0], t, tz)
            base = (t, v)
        elif pending is not None and plausible(v - pending[1], pending[0], t):
            out.breaks += 1
            out.add(power_energy(power, base[0], pending[0]), base[0], pending[0], tz)
            out.add(v - pending[1], pending[0], t, tz)
            base, pending = (t, v), None
        else:
            if pending is not None:
                out.skipped += 1
            pending = (t, v)
    if pending is not None:  # unconfirmed last sample: trust power instead
        out.skipped += 1
        out.add(power_energy(power, base[0], pending[0]), base[0], pending[0], tz)
    return out


# ---- curtailment loss and availability per slot -----------------------------------------------------
@dataclass(frozen=True)
class Interval:
    start: datetime
    end: datetime | None  # None = still active
    pct: float


@dataclass(frozen=True)
class DeviceInfo:
    id: int
    nominal_w: float


@dataclass
class DayStats:
    curtail_loss_wh: float = 0.0
    curtailed_slots: int = 0
    production_slots: int = 0
    available_slots: int = 0
    planned_out_slots: int = 0  # production slots down inside a maintenance window (planned outage, ek/03)
    perf_yield: float = 0.0  # Wh/kW of the device in comparable slots (running, not curtailed, enough sun)
    perf_ref: float = 0.0  # Wh/kW of the peer median in the same slots

    @property
    def perf_index(self) -> float | None:
        return self.perf_yield / self.perf_ref if self.perf_ref else None

    @property
    def availability(self) -> float | None:
        base = self.production_slots - self.planned_out_slots  # planned outages do not count against availability
        return self.available_slots / base if base > 0 else None


def limit_in(intervals: Iterable[Interval], a: datetime, b: datetime) -> float | None:
    """Lowest limit (%) active at any time in [a, b), None if none below 100 %."""
    pcts = [i.pct for i in intervals if i.pct < 100 and i.start < b and (i.end is None or i.end > a)]
    return min(pcts) if pcts else None


def slot_starts(day: date, tz: ZoneInfo) -> list[datetime]:
    t = datetime.combine(day, time(0), tz)
    end = datetime.combine(day + timedelta(days=1), time(0), tz)
    out: list[datetime] = []
    while t < end:
        out.append(t)
        t = (t.astimezone(ZoneInfo("UTC")) + SLOT).astimezone(tz)
    return out


def site_day_stats(
    devices: Sequence[DeviceInfo],
    power: Mapping[int, Mapping[datetime, float]],
    curtailed: Mapping[int, Sequence[Interval]],
    profile: Mapping[time, float],
    day: date,
    tz: ZoneInfo,
    maintenance: Mapping[int, Sequence[tuple[datetime, datetime]]] | None = None,
) -> dict[int, DayStats]:
    """Per device: curtailment loss (Wh), curtailed / production / available slot counts for one local day.

    ``maintenance``: device -> maintenance windows; a down production slot overlapping one is a planned outage.

    ``power``: device -> slot start -> mean AC power (W) in that slot (missing = no data).
    ``profile``: typical W/kW per local slot time, used when no peer gives a reference.
    """
    stats = {d.id: DayStats() for d in devices}
    hours = SLOT.total_seconds() / 3600
    for t in slot_starts(day, tz):
        b = t + SLOT
        limits = {d.id: limit_in(curtailed.get(d.id, ()), t, b) for d in devices}
        free: list[float] = []
        for d in devices:
            p = power.get(d.id, {}).get(t)
            if p is not None and limits[d.id] is None and p >= DOWN_FRACTION * d.nominal_w:
                free.append(p / d.nominal_w * 1000)
        if free:
            ref: float | None = statistics.median(free)
        else:
            ref = profile.get(t.astimezone(tz).time())
        producing = ref is not None and ref > PRODUCING_W_PER_KW
        comparable = len(free) >= PERF_MIN_PEERS and ref is not None and ref >= PERF_MIN_W_PER_KW
        for d in devices:
            st = stats[d.id]
            p = power.get(d.id, {}).get(t)
            lim = limits[d.id]
            if lim is not None:
                st.curtailed_slots += 1
            if not producing or ref is None:
                continue
            st.production_slots += 1
            down = p is None or (p < DOWN_FRACTION * d.nominal_w and (lim is None or lim >= 5))
            if not down:
                st.available_slots += 1
            elif maintenance and any(t < w_end and w_start < b for w_start, w_end in maintenance.get(d.id, ())):
                st.planned_out_slots += 1
            if comparable and lim is None and not down and p is not None:
                st.perf_yield += p / d.nominal_w * 1000 * hours
                st.perf_ref += ref * hours
            if lim is not None:
                expected = min(ref / 1000 * d.nominal_w, d.nominal_w)
                actual = p if p is not None else d.nominal_w * lim / 100
                st.curtail_loss_wh += max(0.0, expected - actual) * hours
    return stats
