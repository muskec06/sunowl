"""Analytics from the daily rollup (Faz 7): energy, curtailment loss and hours, availability, peer performance."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.analytics.performance import MIN_DAYS, THRESHOLD, chronic
from sunowl.api.auth import CurrentUser, current_user
from sunowl.api.deps import get_session
from sunowl.db.schema import DeviceRow, EnergyDailyRow, SiteRow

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

    def add(self, r: EnergyDailyRow) -> None:
        self.energy += r.energy_wh
        self.loss += r.curtail_loss_wh
        self.curtailed += r.curtailed_slots
        self.production += r.production_slots
        self.available += r.available_slots

    def out(self, period: str, site: str, device: str | None = None) -> EnergyOut:
        return EnergyOut(
            period=period,
            site=site,
            device=device,
            energy_kwh=round(self.energy / 1000, 3),
            curtail_loss_kwh=round(self.loss / 1000, 3),
            curtailed_h=self.curtailed * SLOT_H,
            availability_pct=round(100 * self.available / self.production, 2) if self.production else None,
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
    for r, site, dev in (await session.execute(q)).all():
        period = r.day.isoformat() if group == "day" else r.day.strftime("%Y-%m") if group == "month" else "*"
        key = (period, site, dev if site_id is not None else None)
        accs.setdefault(key, _Acc()).add(r)
        total.add(r)
    rows = [a.out(*k) for k, a in sorted(accs.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2] or ""))]
    return EnergyReport(start=start, end=end, group=group, rows=rows, total=total.out("*", "*"))


class PerfDay(BaseModel):
    day: date
    index: float


class PerfOut(BaseModel):
    site: str
    device: str
    index: float | None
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
    q = (
        select(SiteRow.code, DeviceRow.name, EnergyDailyRow.day, EnergyDailyRow.perf_yield, EnergyDailyRow.perf_ref)
        .join(SiteRow, SiteRow.id == EnergyDailyRow.site_id)
        .join(DeviceRow, DeviceRow.id == EnergyDailyRow.device_id)
        .where(EnergyDailyRow.org_id == user.org_id, EnergyDailyRow.day >= start, EnergyDailyRow.day <= end)
    )
    if site_id is not None:
        q = q.where(EnergyDailyRow.site_id == site_id)
    rows = [(s, d, day, y, r) for s, d, day, y, r in (await session.execute(q)).all()]
    perf = chronic(rows, threshold, min(MIN_DAYS, days))
    return PerfReport(
        start=start,
        end=end,
        threshold=threshold,
        devices=[
            PerfOut(
                site=p.site,
                device=p.device,
                index=None if p.index is None else round(p.index, 4),
                days=len(p.daily),
                days_below=p.days_below,
                flagged=p.flagged,
                daily=[PerfDay(day=d, index=round(i, 4)) for d, i in p.daily],
            )
            for p in perf
            if p.flagged or not flagged_only
        ],
    )
