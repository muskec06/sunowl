"""Price table access and the day-ahead fetch job."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sunowl.db.schema import PriceRow
from sunowl.prices.provider import MARKET_TZ, HourPrice, PriceProvider, PriceUnavailable, day_hours

log = logging.getLogger(__name__)
MARKET = "PTF"
MANUAL = "manual"


async def upsert_prices(
    s: AsyncSession, org_id: str, prices: Sequence[HourPrice], source: str, now: datetime, market: str = MARKET
) -> int:
    """Insert or update; an automatic source never overwrites a manual entry. Returns rows written."""
    if not prices:
        return 0
    stmt = insert(PriceRow).values(
        [
            {"org_id": org_id, "market": market, "ts": p.ts, "price": p.price, "source": source, "fetched_at": now}
            for p in prices
        ]
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=["org_id", "market", "ts"],
        set_={"price": stmt.excluded.price, "source": stmt.excluded.source, "fetched_at": stmt.excluded.fetched_at},
        where=None if source == MANUAL else PriceRow.source != MANUAL,
    )
    res = await s.execute(stmt)
    return int(getattr(res, "rowcount", 0) or 0)


async def load_prices(
    s: AsyncSession, org_id: str, start: datetime, end: datetime, market: str = MARKET
) -> list[PriceRow]:
    q = (
        select(PriceRow)
        .where(PriceRow.org_id == org_id, PriceRow.market == market, PriceRow.ts >= start, PriceRow.ts < end)
        .order_by(PriceRow.ts)
    )
    return list(await s.scalars(q))


async def hours_present(s: AsyncSession, org_id: str, day: date, market: str = MARKET) -> int:
    hours = day_hours(day)
    q = select(func.count()).where(
        PriceRow.org_id == org_id,
        PriceRow.market == market,
        PriceRow.ts >= hours[0],
        PriceRow.ts <= hours[-1],
    )
    return int(await s.scalar(q) or 0)


class PriceFetcher:
    """Keeps today and (after the publish time) tomorrow complete with one successful fetch per day (D-089).

    EPİAŞ publishes the next day's PTF around 14:00-14:05 local, so nothing is requested for tomorrow before
    ``publish_at``; a day already complete is never fetched again (manual entries count as complete).
    Failures (not published yet, source down) back off 5, 10, 20, 30 min and keep trying at 30 min."""

    def __init__(
        self,
        org_id: str,
        provider: PriceProvider,
        sessions: async_sessionmaker[AsyncSession],
        publish_at: time = time(14, 5),  # local; EPİAŞ day-ahead results are out at ~14:05
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.org_id, self.provider, self.sessions, self.publish_at, self.now = (
            org_id,
            provider,
            sessions,
            publish_at,
            now,
        )
        self.failures: dict[date, int] = {}
        self.next_try: dict[date, datetime] = {}
        self.done: set[date] = set()  # complete days: no DB check, no request

    def wanted(self, now: datetime) -> list[date]:
        local = now.astimezone(MARKET_TZ)
        days = [local.date()]
        if local.time() >= self.publish_at:
            days.append(local.date() + timedelta(days=1))
        return days

    async def tick(self) -> dict[str, int]:
        now = self.now()
        n = {"fetched": 0, "failed": 0}
        wanted = self.wanted(now)
        self.done &= set(wanted)
        for day in wanted:
            if day in self.done or now < self.next_try.get(day, now):
                continue
            async with self.sessions() as s:
                if await hours_present(s, self.org_id, day) >= len(day_hours(day)):
                    self.done.add(day)
                    continue
            try:
                prices = await self.provider.fetch_day(day)
                if len(prices) != len(day_hours(day)):
                    raise PriceUnavailable(f"{day}: {len(prices)} hours")
            except PriceUnavailable as e:
                k = self.failures[day] = self.failures.get(day, 0) + 1
                self.next_try[day] = now + timedelta(minutes=min(30, 5 * 2 ** (k - 1)))
                log.warning("price fetch %s via %s failed (%d): %s", day, self.provider.name, k, e)
                n["failed"] += 1
                continue
            async with self.sessions() as s, s.begin():
                await upsert_prices(s, self.org_id, prices, self.provider.name, now)
            self.failures.pop(day, None)
            self.next_try.pop(day, None)
            self.done.add(day)
            n["fetched"] += 1
        return n
