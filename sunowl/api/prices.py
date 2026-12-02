"""Hourly market prices: list (any user) and manual entry (admin, audited) as a fallback (D-013)."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user, require_role
from sunowl.api.deps import get_session
from sunowl.api.licensing import writable
from sunowl.api.security import Role
from sunowl.db.audit import audit
from sunowl.prices.provider import MARKET_TZ, HourPrice, day_hours
from sunowl.prices.store import MANUAL, load_prices, upsert_prices

router = APIRouter(tags=["prices"])
admin_only = require_role(Role.ADMIN)
MAX_RANGE = timedelta(days=62)


class PriceOut(BaseModel):
    ts: datetime
    price: float
    source: str


class ManualPrices(BaseModel):
    day: date  # local (Europe/Istanbul) market day
    prices: list[float] = Field(min_length=23, max_length=25)  # TRY/MWh per local hour


@router.get("/prices", response_model=list[PriceOut])
async def list_prices(
    start: datetime | None = None,
    end: datetime | None = None,
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> list[PriceOut]:
    """Default: today and tomorrow (local)."""
    if start is None:
        start = datetime.combine(datetime.now(MARKET_TZ).date(), time(0), MARKET_TZ)
    end = end or start + timedelta(days=2)
    if start.tzinfo is None or end.tzinfo is None:
        raise HTTPException(422, "zaman dilimi gerekli (ör. 2026-06-21T00:00:00+03:00)")
    if not timedelta(0) < end - start <= MAX_RANGE:
        raise HTTPException(422, "aralık en fazla 62 gün")
    rows = await load_prices(session, user.org_id, start.astimezone(UTC), end.astimezone(UTC))
    return [PriceOut(ts=r.ts, price=r.price, source=r.source) for r in rows]


@router.put("/prices/manual", response_model=list[PriceOut], dependencies=[Depends(writable)])
async def manual_prices(
    body: ManualPrices, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> list[PriceOut]:
    hours = day_hours(body.day)
    if len(body.prices) != len(hours):
        raise HTTPException(422, f"{body.day} için {len(hours)} saatlik fiyat gerekli")
    now = datetime.now(UTC)
    await upsert_prices(
        session, user.org_id, [HourPrice(t, p) for t, p in zip(hours, body.prices, strict=True)], MANUAL, now
    )
    audit(session, user.org_id, user.email, "prices.manual", f"PTF:{body.day.isoformat()}", prices=body.prices)
    await session.commit()
    rows = await load_prices(session, user.org_id, hours[0], hours[-1] + timedelta(hours=1))
    return [PriceOut(ts=r.ts, price=r.price, source=r.source) for r in rows]
