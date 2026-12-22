"""Analytics from the daily rollup (Faz 7): energy, curtailment loss and hours, availability, peer performance."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.analytics.performance import THRESHOLD
from sunowl.analytics.queries import chronic_db
from sunowl.analytics.site import PeriodPR
from sunowl.api.auth import CurrentUser, current_user
from sunowl.api.deps import get_session
from sunowl.db.schema import DeviceRow, EnergyDailyRow, SiteDailyRow, SiteRow

router = APIRouter(tags=["analytics"])
MAX_DAYS = 366
SLOT_H = 0.25


class EnergyOut(BaseModel):
    period: str  # YYYY-MM-DD or YYYY-MM; "*" for the total
    site: str  # "*" = fleet
    device: str | None = None
    energy_kwh: float
    curtail_loss_kwh: float
    curtailed_h: float
    availability_pct: float | None
    pr: float | None = None  # site rows and the total only (needs an irradiance sensor)
    pr_days: int = 0  # site-days behind ``pr``


class EnergyReport(BaseModel):
    start: date
    end: date
    group: str
    rows: list[EnergyOut]
    total: EnergyOut


@dataclass
class _Acc:
    energy: float = 0.0
    loss: float = 0.0
    curtailed: int = 0
    production: int = 0
    available: int = 0
    planned_out: int = 0  # maintenance (ek/03): not counted against availability
    pr: PeriodPR = field(default_factory=PeriodPR)

    def add(self, r: EnergyDailyRow) -> None:
        self.energy += r.energy_wh
        self.loss += r.curtail_loss_wh
        self.curtailed += r.curtailed_slots
        self.production += r.production_slots
        self.available += r.available_slots
        self.planned_out += r.planned_out_slots

    def out(self, period: str, site: str, device: str | None = None) -> EnergyOut:
        return EnergyOut(
            period=period,
            site=site,
            device=device,
            energy_kwh=round(self.energy / 1000, 3),
            curtail_loss_kwh=round(self.loss / 1000, 3),
            curtailed_h=self.curtailed * SLOT_H,
            availability_pct=round(100 * self.available / base, 2)
            if (base := self.production - self.planned_out) > 0
            else None,
            pr=None if (pr := self.pr.value) is None else round(pr, 4),
            pr_days=self.pr.days,
        )


@router.get("/analytics/energy", response_model=EnergyReport)
async def energy(
    start: date,
    end: date,
    group: Literal["day", "month", "total"] = "day",
    site_id: int | None = None,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> EnergyReport:
    """Per site (or per device with ``site_id``) and period; ``end`` inclusive. Read from the daily rollup."""
    if not timedelta(0) <= end - start < timedelta(days=MAX_DAYS):
        raise HTTPException(422, f"aralık 1–{MAX_DAYS} gün olmalı")
    q = (
        select(EnergyDailyRow, SiteRow.code, DeviceRow.name)
        .join(SiteRow, SiteRow.id == EnergyDailyRow.site_id)
        .join(DeviceRow, DeviceRow.id == EnergyDailyRow.device_id)
        .where(EnergyDailyRow.org_id == user.org_id, EnergyDailyRow.day >= start, EnergyDailyRow.day <= end)
    )
    if site_id is not None:
        q = q.where(EnergyDailyRow.site_id == site_id)
    accs: dict[tuple[str, str, str | None], _Acc] = {}
    total = _Acc()

    def period_of(day: date) -> str:
        return day.isoformat() if group == "day" else day.strftime("%Y-%m") if group == "month" else "*"

    for r, site, dev in (await session.execute(q)).all():
        key = (period_of(r.day), site, dev if site_id is not None else None)
        accs.setdefault(key, _Acc()).add(r)
        total.add(r)
    sq = (
        select(SiteDailyRow, SiteRow)
        .join(SiteRow, SiteRow.id == SiteDailyRow.site_id)
        .where(SiteDailyRow.org_id == user.org_id, SiteDailyRow.day >= start, SiteDailyRow.day <= end)
    )
    if site_id is not None:
        sq = sq.where(SiteDailyRow.site_id == site_id)
    for d, s in (await session.execute(sq)).all():
        total.pr.add(d, s)
        if (acc := accs.get((period_of(d.day), s.code, None))) is not None:  # PR belongs to the site, not a device
            acc.pr.add(d, s)
    rows = [a.out(*k) for k, a in sorted(accs.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or ""))]
    return EnergyReport(start=start, end=end, group=group, rows=rows, total=total.out("*", "*"))


class PerfDay(BaseModel):
    day: date
    index: float


class PerfOut(BaseModel):
    site: str
    device: str
    index: float | None  # relative to the device's own baseline when it has one
    baseline: float | None
    days: int
    days_below: int
    flagged: bool
    daily: list[PerfDay]


class PerfReport(BaseModel):
    start: date
    end: date
    threshold: float
    devices: list[PerfOut]


@router.get("/analytics/performance", response_model=PerfReport)
async def performance(
    end: date,
    days: int = 7,
    threshold: float = THRESHOLD,
    site_id: int | None = None,
    flagged_only: bool = False,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> PerfReport:
    """Peer performance index per device over ``days`` ending ``end`` (inclusive), lowest first."""
    if not 1 <= days <= 92 or not 0.5 <= threshold <= 1.0:
        raise HTTPException(422, "gün 1–92, eşik 0,5–1,0 olmalı")
    start = end - timedelta(days=days - 1)
    perf = await chronic_db(session, user.org_id, start, end, site_id, threshold)
    return PerfReport(
        start=start,
        end=end,
        threshold=threshold,
        devices=[
            PerfOut(
                site=p.site,
                device=p.device,
                index=None if p.index is None else round(p.index, 4),
                baseline=None if p.baseline is None else round(p.baseline, 4),
                days=len(p.daily),
                days_below=p.days_below,
                flagged=p.flagged,
                daily=[PerfDay(day=d, index=round(i, 4)) for d, i in p.daily],
            )
            for p in perf
            if p.flagged or not flagged_only
        ],
    )


class SiteDayOut(BaseModel):
    site: str
    day: date
    inverter_kwh: float
    export_kwh: float | None
    import_kwh: float | None
    loss_pct: float | None  # inverter -> meter (cabling, transformer)
    irradiation_kwh_m2: float | None
    pr: float | None


@router.get("/analytics/sites", response_model=list[SiteDayOut])
async def site_days(
    start: date,
    end: date,
    site_id: int | None = None,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[SiteDayOut]:
    """Daily site totals: inverter sum, grid meter export/import, POA irradiation, PR (``end`` inclusive)."""
    if not timedelta(0) <= end - start < timedelta(days=MAX_DAYS):
        raise HTTPException(422, f"aralık 1–{MAX_DAYS} gün olmalı")
    q = (
        select(SiteDailyRow, SiteRow.code)
        .join(SiteRow, SiteRow.id == SiteDailyRow.site_id)
        .where(SiteDailyRow.org_id == user.org_id, SiteDailyRow.day >= start, SiteDailyRow.day <= end)
    )
    if site_id is not None:
        q = q.where(SiteDailyRow.site_id == site_id)

    def kwh(v: float | None) -> float | None:
        return None if v is None else round(v / 1000, 3)

    return [
        SiteDayOut(
            site=code,
            day=r.day,
            inverter_kwh=round(r.inverter_wh / 1000, 3),
            export_kwh=kwh(r.export_wh),
            import_kwh=kwh(r.import_wh),
            loss_pct=(
                round(100 * (1 - r.export_wh / r.inverter_wh), 2)
                if r.export_wh is not None and r.inverter_wh > 0
                else None
            ),
            irradiation_kwh_m2=kwh(r.irradiation_wh_m2),
            pr=None if r.pr is None else round(r.pr, 4),
        )
        for r, code in (await session.execute(q.order_by(SiteRow.code, SiteDailyRow.day))).all()
    ]
