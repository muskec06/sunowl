"""Daily rollup: energy, curtailment loss and availability per device and local day -> ``energy_daily``.

Idempotent: a day is recomputed from measurements and curtailment intervals and upserted. ``sunowl rollup
--watch`` refreshes today and yesterday periodically; reports read the rollup, not the raw measurements.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Iterable
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sunowl.alarms.engine import Change
from sunowl.alarms.maintenance import windows
from sunowl.alarms.store import AlarmStore
from sunowl.analytics.energy import SLOT, DeviceInfo, Interval, counter_energy, site_day_stats
from sunowl.analytics.reactive import changes_for, month_reactive
from sunowl.analytics.site import site_day, store_site_day
from sunowl.curtail.dryrun import measured_profile
from sunowl.curtail.fleet_db import fleet_from_db
from sunowl.db.schema import CurtailIntervalRow, DeviceRow, EnergyDailyRow, GatewayRow, MeasurementRow, SiteRow

log = logging.getLogger(__name__)
MARGIN = timedelta(hours=6)  # counter samples around the day (night: no production, a clean baseline)


async def rollup_day(s: AsyncSession, org_id: str, day: date, now: datetime | None = None) -> int:
    """Recompute ``day`` (each site's local day) for every enabled device of the org; returns rows written."""
    now = now or datetime.now(UTC)
    fleet = await fleet_from_db(s, org_id)
    profiles = await measured_profile(s, org_id, fleet, day)
    sites = list(await s.scalars(select(SiteRow).where(SiteRow.org_id == org_id, SiteRow.active.is_(True))))
    n = 0
    for site in sites:
        tz = ZoneInfo(site.tz)
        a = datetime.combine(day, time(0), tz).astimezone(UTC)
        b = datetime.combine(day + timedelta(days=1), time(0), tz).astimezone(UTC)
        dev_rows = (
            await s.execute(
                select(DeviceRow.id, DeviceRow.nominal_kw, DeviceRow.gateway_id)
                .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
                .where(GatewayRow.site_id == site.id, DeviceRow.enabled.is_(True), DeviceRow.kind == "inverter")
                .order_by(DeviceRow.id)
            )
        ).all()
        devs = [DeviceInfo(i, kw * 1000) for i, kw, _ in dev_rows]
        maint: dict[int, list[tuple[datetime, datetime]]] = {}
        for w in await windows(s, org_id, a, b, maintenance_only=True):
            if w.site_id != site.id:
                continue
            for i, _, gw_id in dev_rows:
                if w.covers(site.id, gw_id, i, None):
                    maint.setdefault(i, []).append((w.start, w.end))
        if not devs:
            await store_site_day(s, org_id, site, day, await site_day(s, site, day, 0.0), now)
            continue
        ids = [d.id for d in devs]
        counter: dict[int, list[tuple[datetime, float]]] = {i: [] for i in ids}
        for dev, ts, v in (
            await s.execute(
                select(MeasurementRow.device_id, MeasurementRow.ts, MeasurementRow.energy_total_wh).where(
                    MeasurementRow.device_id.in_(ids),
                    MeasurementRow.ts >= a - MARGIN,
                    MeasurementRow.ts < b + MARGIN,
                    MeasurementRow.energy_total_wh.is_not(None),
                )
            )
        ).all():
            if v is not None:
                counter[dev].append((ts, float(v)))
        slot = func.date_bin(
            text("INTERVAL '900 seconds'"), MeasurementRow.ts, text("TIMESTAMPTZ '2000-01-01 00:00:00+00'")
        ).label("slot")
        power: dict[int, dict[datetime, float]] = {i: {} for i in ids}
        for dev, ts, v in (
            await s.execute(
                select(MeasurementRow.device_id, slot, func.avg(MeasurementRow.ac_power_w))
                .where(
                    MeasurementRow.device_id.in_(ids),
                    MeasurementRow.ts >= a - MARGIN,
                    MeasurementRow.ts < b + MARGIN,
                    MeasurementRow.ac_power_w.is_not(None),
                )
                .group_by(MeasurementRow.device_id, text("slot"))
            )
        ).all():
            power[dev][ts] = float(v)
        intervals: dict[int, list[Interval]] = {}
        for r in await s.scalars(
            select(CurtailIntervalRow).where(
                CurtailIntervalRow.device_id.in_(ids),
                CurtailIntervalRow.start < b,
                or_(CurtailIntervalRow.end.is_(None), CurtailIntervalRow.end > a),
            )
        ):
            intervals.setdefault(r.device_id, []).append(Interval(r.start, r.end, r.pct))
        stats = site_day_stats(devs, power, intervals, profiles.get(site.code, {}), day, tz, maint)
        inverter_wh = 0.0
        for d in devs:
            mid = {t + SLOT / 2: p for t, p in power[d.id].items()}
            ce = counter_energy(counter[d.id], sorted(mid.items()), d.nominal_w, tz)
            st = stats[d.id]
            values = {
                "org_id": org_id,
                "site_id": site.id,
                "energy_wh": ce.by_day.get(day, 0.0),
                "curtail_loss_wh": st.curtail_loss_wh,
                "curtailed_slots": st.curtailed_slots,
                "production_slots": st.production_slots,
                "available_slots": st.available_slots,
                "planned_out_slots": st.planned_out_slots,
                "counter_breaks": ce.breaks,
                "perf_yield": st.perf_yield,
                "perf_ref": st.perf_ref,
                "computed_at": now,
            }
            stmt = insert(EnergyDailyRow).values(device_id=d.id, day=day, **values)
            await s.execute(stmt.on_conflict_do_update(index_elements=["device_id", "day"], set_=values))
            inverter_wh += float(values["energy_wh"])  # type: ignore[arg-type]
            n += 1
        await store_site_day(s, org_id, site, day, await site_day(s, site, day, inverter_wh), now)
    return n


async def reactive_alarms(s: AsyncSession, org_id: str, now: datetime) -> int:
    """Month-to-date reactive ratios per site -> open/clear the penalty alarms (ek/04a1). Returns alarms opened."""
    store = AlarmStore(org_id)
    changes: list[Change] = []
    for site in await s.scalars(select(SiteRow).where(SiteRow.org_id == org_id, SiteRow.active.is_(True))):
        m = await month_reactive(s, site, now.astimezone(ZoneInfo(site.tz)).date())
        changes += changes_for(site.code, m, now)
    return (await store.apply(s, changes))["opened"] if changes else 0


def days_to_refresh(now: datetime, tzs: Iterable[str]) -> list[date]:
    """Today and yesterday in every site time zone."""
    days = {now.astimezone(ZoneInfo(tz)).date() - timedelta(days=k) for tz in tzs for k in (0, 1)}
    return sorted(days)


class Rollup:
    def __init__(
        self,
        org_id: str,
        sessions: async_sessionmaker[AsyncSession],
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.org_id = org_id
        self.sessions = sessions
        self.now = now

    async def tick(self) -> int:
        async with self.sessions() as s:
            tzs = list(await s.scalars(select(SiteRow.tz).where(SiteRow.org_id == self.org_id).distinct()))
        n = 0
        for d in days_to_refresh(self.now(), tzs or ["Europe/Istanbul"]):
            async with self.sessions() as s, s.begin():
                n += await rollup_day(s, self.org_id, d, self.now())
        async with self.sessions() as s, s.begin():
            await reactive_alarms(s, self.org_id, self.now())
        return n

    async def run(self, stop: asyncio.Event, period_s: float = 900) -> None:
        while not stop.is_set():
            try:
                log.info("rollup: %d rows", await self.tick())
            except Exception:
                log.exception("rollup")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), period_s)
