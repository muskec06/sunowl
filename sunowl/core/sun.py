"""Sun position (NOAA-style approximation, ~0.5 degree): enough to tell day from night."""

from __future__ import annotations

import math
from datetime import UTC, datetime


def solar_elevation_deg(t: datetime, lat: float, lon: float) -> float:
    t = t.astimezone(UTC)
    n = t.timetuple().tm_yday
    decl = math.radians(23.44) * math.sin(2 * math.pi * (284 + n) / 365)
    b = 2 * math.pi * (n - 81) / 364
    eot_min = 9.87 * math.sin(2 * b) - 7.53 * math.cos(b) - 1.5 * math.sin(b)
    solar_min = t.hour * 60 + t.minute + t.second / 60 + lon * 4 + eot_min
    hour_angle = math.radians(solar_min / 4 - 180)
    la = math.radians(lat)
    s = math.sin(la) * math.sin(decl) + math.cos(la) * math.cos(decl) * math.cos(hour_angle)
    return math.degrees(math.asin(max(-1.0, min(1.0, s))))
