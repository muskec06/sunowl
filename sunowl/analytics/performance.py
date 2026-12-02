"""Chronic underperformance from the daily peer comparison (Faz 7/02).

Per device and day the rollup stores the device's yield (Wh/kW) and the peer-median yield over the same
comparable slots. Over a window the performance index is the ratio of the sums; a device is flagged when the
index is below the threshold and it was below on most of the days with data (one bad day is not chronic).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

THRESHOLD = 0.95
MIN_DAYS = 3
MIN_SHARE = 0.6  # share of days below the threshold


@dataclass
class DevicePerf:
    site: str
    device: str
    yield_wh_kw: float = 0.0
    ref_wh_kw: float = 0.0
    daily: list[tuple[date, float]] = field(default_factory=list[tuple[date, float]])
    days_below: int = 0
    flagged: bool = False

    @property
    def index(self) -> float | None:
        return self.yield_wh_kw / self.ref_wh_kw if self.ref_wh_kw else None


def chronic(
    rows: Iterable[tuple[str, str, date, float, float]],
    threshold: float = THRESHOLD,
    min_days: int = MIN_DAYS,
    min_share: float = MIN_SHARE,
) -> list[DevicePerf]:
    """(site, device, day, perf_yield, perf_ref) -> every device with data, lowest index first."""
    acc: dict[tuple[str, str], DevicePerf] = {}
    for site, device, day, y, ref in rows:
        if ref <= 0:
            continue
        dp = acc.setdefault((site, device), DevicePerf(site, device))
        dp.yield_wh_kw += y
        dp.ref_wh_kw += ref
        dp.daily.append((day, y / ref))
        dp.days_below += y / ref < threshold
    out = list(acc.values())
    for dp in out:
        dp.daily.sort()
        idx = dp.index
        n = len(dp.daily)
        dp.flagged = idx is not None and idx < threshold and n >= min_days and dp.days_below >= min_share * n
    out.sort(key=lambda d: (d.index if d.index is not None else 9.0, d.site, d.device))
    return out
