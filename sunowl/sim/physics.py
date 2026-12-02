"""Simple, deterministic PV physics: sun position, clear-sky irradiance, clouds, temperatures.

Everything is a pure function of (time, seed) so results do not depend on how often
the simulator is polled. Only energy counters are integrated (in ``device.py``).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from datetime import UTC, datetime

from sunowl.core import sun


@dataclass(frozen=True)
class Location:
    lat: float = 38.4  # Aegean Turkey
    lon: float = 27.1


def solar_elevation_deg(t: datetime, loc: Location) -> float:
    return sun.solar_elevation_deg(t, loc.lat, loc.lon)


def clear_sky_ghi(elevation_deg: float) -> float:
    """Haurwitz clear-sky GHI (W/m2)."""
    if elevation_deg <= 0:
        return 0.0
    cz = math.sin(math.radians(elevation_deg))
    return 1098.0 * cz * math.exp(-0.059 / cz)


class CloudModel:
    """Deterministic cloud attenuation in [1-depth, 1] from seeded sinusoids (periods 2-40 min)."""

    def __init__(self, seed: int, depth: float = 0.6, cloudiness: float = 0.3) -> None:
        rng = random.Random(seed)
        self.depth = depth
        self.cloudiness = cloudiness
        self.waves = [(rng.uniform(120, 2400), rng.uniform(0, 2 * math.pi), rng.uniform(0.5, 1.0)) for _ in range(6)]

    def factor(self, t: datetime) -> float:
        x = t.timestamp()
        s = sum(a * math.sin(2 * math.pi * x / p + ph) for p, ph, a in self.waves) / len(self.waves)
        # s roughly in [-0.75, 0.75]; cover when above threshold
        cover = max(0.0, min(1.0, (s - (0.5 - self.cloudiness)) * 2.5))
        return 1.0 - self.depth * cover


def ambient_temp_c(t: datetime, loc: Location) -> float:
    n = t.timetuple().tm_yday
    seasonal = 17 + 10 * math.sin(2 * math.pi * (n - 110) / 365)
    local_h = (t.astimezone(UTC).hour + t.minute / 60 + loc.lon / 15) % 24
    daily = 6 * math.sin(2 * math.pi * (local_h - 9) / 24)
    return seasonal + daily


def poa_irradiance(t: datetime, loc: Location, clouds: CloudModel) -> float:
    """Plane-of-array irradiance approximation (W/m2)."""
    return clear_sky_ghi(solar_elevation_deg(t, loc)) * 1.1 * clouds.factor(t)
