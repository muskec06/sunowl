"""Price providers: one local day -> hourly prices (UTC hour starts). EPİAŞ comes in Faz 6/01b (D-013)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

MARKET_TZ = ZoneInfo("Europe/Istanbul")


@dataclass(frozen=True)
class HourPrice:
    ts: datetime  # start of the hour, UTC, aware
    price: float  # TRY/MWh


class PriceUnavailable(Exception):
    """Not published yet or the source failed; the fetch job retries."""


class PriceProvider(Protocol):
    name: str

    async def fetch_day(self, day: date) -> list[HourPrice]: ...


def day_hours(day: date, tz: ZoneInfo = MARKET_TZ) -> list[datetime]:
    """UTC starts of every local hour of ``day`` (23/24/25 hours on DST days)."""
    start = datetime.combine(day, time(0), tz).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(0), tz).astimezone(UTC)
    n = int((end - start).total_seconds() // 3600)
    return [start + timedelta(hours=i) for i in range(n)]


class SimPriceProvider:
    """Synthetic but plausible day-ahead curve for the simulator: evening peak, midday solar dip
    (zero or negative on some spring days). Deterministic per day and seed. Never real market data."""

    name = "sim"

    def __init__(self, seed: int = 0, cap: float = 3400.0) -> None:
        self.seed, self.cap = seed, cap

    async def fetch_day(self, day: date) -> list[HourPrice]:
        rng = random.Random(f"{self.seed}:{day.isoformat()}")
        dip = rng.choice([0.35, 0.55, 0.8, 1.0, 1.05])  # midday depth; 1.0+ => zero/negative prices
        out: list[HourPrice] = []
        for ts in day_hours(day):
            h = ts.astimezone(MARKET_TZ).hour
            base = 2200 + 900 * math.exp(-(((h - 20) / 2.5) ** 2)) - 400 * math.exp(-(((h - 4) / 3) ** 2))
            solar = dip * 2400 * math.exp(-(((h - 12.5) / 2.6) ** 2))
            p = base - solar + rng.uniform(-120, 120)
            out.append(HourPrice(ts, round(max(-100.0, min(self.cap, p)), 2)))
        return out


class StaticProvider:
    """Fixed prices by day (tests); missing day -> PriceUnavailable."""

    name = "static"

    def __init__(self, days: dict[date, list[float]], fail: int = 0) -> None:
        self.days, self.fail, self.calls = days, fail, 0

    async def fetch_day(self, day: date) -> list[HourPrice]:
        self.calls += 1
        if self.fail > 0:
            self.fail -= 1
            raise PriceUnavailable("simulated failure")
        if day not in self.days:
            raise PriceUnavailable(f"{day} not published")
        return [HourPrice(ts, p) for ts, p in zip(day_hours(day), self.days[day], strict=True)]
