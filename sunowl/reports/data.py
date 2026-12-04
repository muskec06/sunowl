"""Site report data (Faz 7/04a): one site, a range of local days, from the daily rollup and the alarm events."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.analytics.queries import chronic_db
from sunowl.db.schema import DeviceRow, EnergyDailyRow, EventRow, SiteDailyRow, SiteRow

SLOT_H = 0.25
MAX_ALARMS = 200  # listed in the report (counts cover all)


@dataclass
class Totals:
    energy_wh: float = 0.0
    loss_wh: float = 0.0
    curtailed_slots: int = 0
    production_slots: int = 0
    available_slots: int = 0

    def add(self, r: EnergyDailyRow) -> None:
        self.energy_wh += r.energy_wh
        self.loss_wh += r.curtail_loss_wh
        self.curtailed_slots += r.curtailed_slots
        self.production_slots += r.production_slots
        self.available_slots += r.available_slots

    @property
    def energy_kwh(self) -> float:
        return self.energy_wh / 1000

    @property
    def loss_kwh(self) -> float:
        return self.loss_wh / 1000

    @property
    def curtailed_h(self) -> float:
        return self.curtailed_slots * SLOT_H

    @property
    def availability_pct(self) -> float | None:
        return 100 * self.available_slots / self.production_slots if self.production_slots else None


@dataclass
class DeviceLine:
    name: str
    totals: Totals = field(default_factory=Totals)
    perf_index: float | None = None
    weak: bool = False


@dataclass
class AlarmLine:
    ts: datetime  # local
    device: str
    severity: str
    code: str
    message: str
    cleared: datetime | None  # local

    @property
    def duration_min(self) -> float | None:
        return None if self.cleared is None else (self.cleared - self.ts).total_seconds() / 60


@dataclass
class SiteReport:
    site_code: str
    site_name: str
    tz: str
    start: date
    end: date  # inclusive
    generated_at: datetime
    installed_kw: float
    total: Totals = field(default_factory=Totals)
    days: dict[date, Totals] = field(default_factory=dict[date, Totals])
    devices: list[DeviceLine] = field(default_factory=list[DeviceLine])
    alarms: list[AlarmLine] = field(default_factory=list[AlarmLine])
    alarm_counts: Counter[str] = field(default_factory=Counter[str])
    missing_days: list[date] = field(default_factory=list[date])
    export_wh: float | None = None  # grid meter (Faz 8/05b)
    irradiation_wh_m2: float | None = None
    pr: float | None = None
    import_wh: float | None = None  # grid meter, days with reactive data only (ek/04a2)
    reactive_ind_varh: float | None = None
    reactive_cap_varh: float | None = None
    reactive_limits: tuple[float, float] = (20.0, 15.0)  # inductive, capacitive %

    def reactive_pct(self) -> tuple[float, float] | None:
        """(inductive %, capacitive %) of the energy drawn over the period; None without meter Q / import."""
        if self.reactive_ind_varh is None or self.reactive_cap_varh is None or not self.import_wh:
            return None
        return 100 * self.reactive_ind_varh / self.import_wh, 100 * self.reactive_cap_varh / self.import_wh

    @property
    def kind(self) -> str:
        return "daily" if self.start == self.end else "monthly" if self.start.day == 1 else "range"

    @property
    def period(self) -> str:
        if self.kind == "daily":
            return self.start.isoformat()
        if self.kind == "monthly" and (self.end + timedelta(days=1)).day == 1:
            return self.start.strftime("%Y-%m")
        return f"{self.start.isoformat()}_{self.end.isoformat()}"

    @property
    def specific_yield(self) -> float | None:
        """kWh per installed kWp-AC over the period."""
        return self.total.energy_kwh / self.installed_kw if self.installed_kw else None


async def build_site_report(
    s: AsyncSession, org_id: str, site_id: int, start: date, end: date, now: datetime | None = None
) -> SiteReport:
    site = await s.get(SiteRow, site_id)
    if site is None or site.org_id != org_id:
        raise LookupError(site_id)
    tz = ZoneInfo(site.tz)
    rep = SiteReport(site.code, site.name, site.tz, start, end, (now or datetime.now(UTC)).astimezone(tz),
                     site.installed_kw)  # fmt: skip
    devs: dict[str, DeviceLine] = {}
    q = (
        select(EnergyDailyRow, DeviceRow.name)
        .join(DeviceRow, DeviceRow.id == EnergyDailyRow.device_id)
        .where(EnergyDailyRow.site_id == site.id, EnergyDailyRow.day >= start, EnergyDailyRow.day <= end)
        .order_by(DeviceRow.name, EnergyDailyRow.day)
    )
    for r, name in (await s.execute(q)).all():
        rep.total.add(r)
        rep.days.setdefault(r.day, Totals()).add(r)
        devs.setdefault(name, DeviceLine(name)).totals.add(r)
    for p in await chronic_db(s, org_id, start, end, site.id):
        d = devs[p.device]
        d.perf_index, d.weak = p.index, p.flagged
    rep.devices = sorted(devs.values(), key=lambda d: d.name)
    sd = list(
        await s.scalars(
            select(SiteDailyRow).where(
                SiteDailyRow.site_id == site.id, SiteDailyRow.day >= start, SiteDailyRow.day <= end
            )
        )
    )
    if any(r.export_wh is not None for r in sd):
        rep.export_wh = sum(r.export_wh or 0.0 for r in sd)
    rq = [r for r in sd if r.reactive_ind_varh is not None]
    rep.reactive_limits = (site.reactive_ind_limit_pct, site.reactive_cap_limit_pct)
    if rq:
        rep.import_wh = sum(r.import_wh or 0.0 for r in rq)
        rep.reactive_ind_varh = sum(r.reactive_ind_varh or 0.0 for r in rq)
        rep.reactive_cap_varh = sum(r.reactive_cap_varh or 0.0 for r in rq)
    with_h = [r for r in sd if r.irradiation_wh_m2 is not None]
    if with_h:
        rep.irradiation_wh_m2 = sum(r.irradiation_wh_m2 or 0.0 for r in with_h)
        pr_days = [r for r in with_h if r.pr is not None]
        h = sum(r.irradiation_wh_m2 or 0.0 for r in pr_days)
        e = sum(r.export_wh if r.export_wh is not None else r.inverter_wh for r in pr_days)
        kwp = site.dc_kwp or site.installed_kw
        rep.pr = e / (kwp * h) if h > 0 and kwp > 0 else None
    d = start
    while d <= end:
        if d not in rep.days:
            rep.missing_days.append(d)
        d += timedelta(days=1)
    a = datetime.combine(start, time(0), tz).astimezone(UTC)
    b = datetime.combine(end + timedelta(days=1), time(0), tz).astimezone(UTC)
    ev = (
        select(EventRow, DeviceRow.name)
        .outerjoin(DeviceRow, DeviceRow.id == EventRow.device_id)
        .where(
            EventRow.org_id == org_id,
            EventRow.site_id == site.id,
            EventRow.kind == "alarm",
            EventRow.ts < b,
            or_(EventRow.ts >= a, EventRow.cleared_at.is_(None), EventRow.cleared_at >= a),
        )
        .order_by(EventRow.ts)
    )
    for e, name in (await s.execute(ev)).all():
        rep.alarm_counts[e.severity] += 1
        if len(rep.alarms) < MAX_ALARMS:
            rep.alarms.append(
                AlarmLine(
                    e.ts.astimezone(tz),
                    name or "",
                    e.severity,
                    e.code or "",
                    e.message,
                    e.cleared_at.astimezone(tz) if e.cleared_at else None,
                )
            )
    return rep
