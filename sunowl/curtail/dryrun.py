"""Dry run (Faz 6/05): what a plan would cost, without sending anything.

Expected production comes from a per-site profile in W per kW of nominal power for each local 15-minute
slot of the day (median of the 7 days before, from measurements). For every planned limit:
    curtailed energy = max(0, expected - nominal x pct) x 15 min
    value            = curtailed MWh x PTF of that hour
A positive value is revenue given up; a negative one (PTF < 0) is a cost avoided. Not financial advice.
"""

from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.core.models import Fleet
from sunowl.curtail.schedule import SLOT, DeviceKey, Segment
from sunowl.db.schema import DeviceRow, GatewayRow, MeasurementRow, SiteRow

Profile = Mapping[str, Mapping[time, float]]  # site code -> local slot start -> W per kW nominal
PROFILE_DAYS = 7


@dataclass
class SiteImpact:
    site: str
    curtailed_wh: float = 0.0
    lost_try: float = 0.0  # PTF > 0: revenue given up
    avoided_try: float = 0.0  # PTF < 0: cost avoided (positive number)
    unpriced_wh: float = 0.0  # curtailed in hours without a price
    limited_slots: int = 0

    @property
    def net_try(self) -> float:
        return self.lost_try - self.avoided_try


@dataclass
class DryRun:
    start: datetime
    end: datetime
    sites: dict[str, SiteImpact] = field(default_factory=lambda: {})
    hourly_wh: dict[datetime, float] = field(default_factory=lambda: {})  # fleet curtailed energy per hour
    no_profile: list[str] = field(default_factory=lambda: [])  # sites without measurements to estimate from

    @property
    def total(self) -> SiteImpact:
        t = SiteImpact("*")
        for s in self.sites.values():
            t.curtailed_wh += s.curtailed_wh
            t.lost_try += s.lost_try
            t.avoided_try += s.avoided_try
            t.unpriced_wh += s.unpriced_wh
            t.limited_slots += s.limited_slots
        return t


def evaluate(
    fleet: Fleet,
    plan: Mapping[DeviceKey, Sequence[Segment]],
    profile: Profile,
    prices: Mapping[datetime, float],
    start: datetime,
    end: datetime,
) -> DryRun:
    """Pure: plan segments x expected profile x hourly prices."""
    out = DryRun(start, end)
    nominal = {
        (s.code, d.name): d.nominal_kw
        for s in fleet.sites
        for g in s.gateways
        for d in g.devices
        if d.enabled and d.kind == "inverter"
    }
    tzs = {s.code: ZoneInfo(s.tz) for s in fleet.sites}
    for s in fleet.sites:
        out.sites[s.code] = SiteImpact(s.code)
        if not profile.get(s.code):
            out.no_profile.append(s.code)
    for (site, dev), segs in plan.items():
        kw = nominal.get((site, dev))
        prof = profile.get(site)
        if kw is None or not prof:
            continue
        imp = out.sites[site]
        for seg in segs:
            t = max(seg.start, start)
            while t < min(seg.end, end):
                local = t.astimezone(tzs[site]).time()
                expected_w = prof.get(local, 0.0) * kw
                cut_w = max(0.0, expected_w - kw * 1000 * seg.pct / 100)
                if cut_w > 0:
                    wh = cut_w * SLOT.total_seconds() / 3600
                    imp.curtailed_wh += wh
                    imp.limited_slots += 1
                    hour = t.replace(minute=0, second=0, microsecond=0)
                    out.hourly_wh[hour] = out.hourly_wh.get(hour, 0.0) + wh
                    price = prices.get(hour)
                    if price is None:
                        imp.unpriced_wh += wh
                    elif price >= 0:
                        imp.lost_try += wh / 1e6 * price
                    else:
                        imp.avoided_try += wh / 1e6 * -price
                t += SLOT
    return out


def median_profile(
    samples: Sequence[tuple[str, datetime, float]], tzs: Mapping[str, ZoneInfo]
) -> dict[str, dict[time, float]]:
    """(site, 15-min bucket start UTC, W/kW) samples -> median per site and local slot of day."""
    acc: dict[str, dict[time, list[float]]] = {}
    for site, ts, v in samples:
        if site not in tzs:
            continue  # site not in the fleet being evaluated
        acc.setdefault(site, {}).setdefault(ts.astimezone(tzs[site]).time(), []).append(v)
    return {s: {k: statistics.median(v) for k, v in slots.items()} for s, slots in acc.items()}


async def measured_profile(s: AsyncSession, org_id: str, fleet: Fleet, day: date) -> dict[str, dict[time, float]]:
    """Median W/kW per local slot over the ``PROFILE_DAYS`` days before ``day`` (local midnight, first site tz)."""
    tz = ZoneInfo(fleet.sites[0].tz) if fleet.sites else UTC
    end = datetime.combine(day, time(0), tz).astimezone(UTC)
    start = end - timedelta(days=PROFILE_DAYS)
    b = func.date_bin(
        text("INTERVAL '900 seconds'"), MeasurementRow.ts, text("TIMESTAMPTZ '2000-01-01 00:00:00+00'")
    ).label("b")
    q = (
        select(SiteRow.code, b, func.avg(MeasurementRow.ac_power_w / DeviceRow.nominal_kw))
        .join(DeviceRow, DeviceRow.id == MeasurementRow.device_id)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .join(SiteRow, SiteRow.id == GatewayRow.site_id)
        .where(
            MeasurementRow.org_id == org_id,
            MeasurementRow.ts >= start,
            MeasurementRow.ts < end,
            MeasurementRow.ac_power_w.is_not(None),
            DeviceRow.kind == "inverter",
        )
        .group_by(SiteRow.code, text("b"))
    )
    rows = [(str(c), ts, float(v)) for c, ts, v in (await s.execute(q)).all() if v is not None]
    return median_profile(rows, {x.code: ZoneInfo(x.tz) for x in fleet.sites})
