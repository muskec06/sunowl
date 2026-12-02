"""Chronic underperformance from the daily peer comparison (Faz 7/02).

Per device and day the rollup stores the device's yield (Wh/kW) and the peer-median yield over the same
comparable slots. Over a window the performance index is the ratio of the sums; a device is flagged when the
index is below the threshold and it was below on most of the days with data (one bad day is not chronic).

Inverters of one site differ by design (DC/AC ratio, string count, orientation), so the index is taken relative
to the device's own baseline (its peer ratio over the days before the window, D-071) when one is available.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date

THRESHOLD = 0.95
MIN_DAYS = 3
MIN_SHARE = 0.6  # share of days below the threshold
BASELINE_DAYS = 30  # days before the window used as the device's own normal
BASELINE_MIN_DAYS = 7


@dataclass
class DevicePerf:
    site: str
    device: str
    yield_wh_kw: float = 0.0
    ref_wh_kw: float = 0.0
    daily: list[tuple[date, float]] = field(default_factory=list[tuple[date, float]])
    days_below: int = 0
    flagged: bool = False
    baseline: float | None = None  # the device's own normal peer ratio (None = absolute index)

    @property
    def raw_index(self) -> float | None:
        return self.yield_wh_kw / self.ref_wh_kw if self.ref_wh_kw else None

    @property
    def index(self) -> float | None:
        raw = self.raw_index
        return None if raw is None else raw / (self.baseline or 1.0)


def baselines(
    rows: Iterable[tuple[str, str, date, float, float]], min_days: int = BASELINE_MIN_DAYS
) -> dict[tuple[str, str], float]:
    """(site, device) -> ratio of sums over the given (earlier) days, when at least ``min_days`` have data."""
    acc: dict[tuple[str, str], list[float]] = {}
    for site, device, _, y, ref in rows:
        if ref > 0:
            a = acc.setdefault((site, device), [0.0, 0.0, 0.0])
            a[0] += y
            a[1] += ref
            a[2] += 1
    return {k: y / r for k, (y, r, n) in acc.items() if n >= min_days and y > 0}


def chronic(
    rows: Iterable[tuple[str, str, date, float, float]],
    threshold: float = THRESHOLD,
    min_days: int = MIN_DAYS,
    min_share: float = MIN_SHARE,
    baseline: Mapping[tuple[str, str], float] | None = None,
) -> list[DevicePerf]:
    """(site, device, day, perf_yield, perf_ref) -> every device with data, lowest index first.

    ``baseline``: per device normal ratio (see ``baselines``); daily and window indexes are divided by it.
    """
    acc: dict[tuple[str, str], DevicePerf] = {}
    for site, device, day, y, ref in rows:
        if ref <= 0:
            continue
        base = (baseline or {}).get((site, device))
        dp = acc.setdefault((site, device), DevicePerf(site, device, baseline=base))
        dp.yield_wh_kw += y
        dp.ref_wh_kw += ref
        ratio = y / ref / (base or 1.0)
        dp.daily.append((day, ratio))
        dp.days_below += ratio < threshold
    out = list(acc.values())
    for dp in out:
        dp.daily.sort()
        idx = dp.index
        n = len(dp.daily)
        dp.flagged = idx is not None and idx < threshold and n >= min_days and dp.days_below >= min_share * n
    out.sort(key=lambda d: (d.index if d.index is not None else 9.0, d.site, d.device))
    return out
