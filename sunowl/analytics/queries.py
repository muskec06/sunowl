"""Rollup queries shared by the API, reports and gates."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.analytics.performance import BASELINE_DAYS, MIN_DAYS, THRESHOLD, DevicePerf, baselines, chronic
from sunowl.db.schema import DeviceRow, EnergyDailyRow, SiteRow

PerfRow = tuple[str, str, date, float, float]


async def perf_rows(s: AsyncSession, org_id: str, start: date, end: date, site_id: int | None = None) -> list[PerfRow]:
    """(site, device, day, perf_yield, perf_ref) for local days start..end (inclusive)."""
    q = (
        select(SiteRow.code, DeviceRow.name, EnergyDailyRow.day, EnergyDailyRow.perf_yield, EnergyDailyRow.perf_ref)
        .join(SiteRow, SiteRow.id == EnergyDailyRow.site_id)
        .join(DeviceRow, DeviceRow.id == EnergyDailyRow.device_id)
        .where(EnergyDailyRow.org_id == org_id, EnergyDailyRow.day >= start, EnergyDailyRow.day <= end)
    )
    if site_id is not None:
        q = q.where(EnergyDailyRow.site_id == site_id)
    return [(c, n, d, float(y), float(r)) for c, n, d, y, r in (await s.execute(q)).all()]


async def chronic_db(
    s: AsyncSession,
    org_id: str,
    start: date,
    end: date,
    site_id: int | None = None,
    threshold: float = THRESHOLD,
    min_days: int = MIN_DAYS,
) -> list[DevicePerf]:
    """Chronic list for the window, each device relative to its baseline over the ``BASELINE_DAYS`` before."""
    base = baselines(
        await perf_rows(s, org_id, start - timedelta(days=BASELINE_DAYS), start - timedelta(days=1), site_id)
    )
    rows = await perf_rows(s, org_id, start, end, site_id)
    return chronic(rows, threshold, min(min_days, (end - start).days + 1), baseline=base)
