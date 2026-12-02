"""Normalized point names (PROJECT §8) and their SI units.

UI and analytics only use these names. Vendor-specific extras must start with ``x_``.
"""

from __future__ import annotations

import re
from typing import Final

# name pattern -> SI unit ("" = dimensionless / code / text)
_NORMALIZED: Final[dict[str, str]] = {
    r"ac_power_w": "W",
    r"ac_voltage_v": "V",
    r"ac_current_a": "A",
    r"ac_reactive_power_var": "var",
    r"frequency_hz": "Hz",
    r"dc\d+_power_w": "W",
    r"dc\d+_voltage_v": "V",
    r"dc\d+_current_a": "A",
    r"dc\d+_state": "",
    r"dc_power_w": "W",
    r"string\d+_current_a": "A",
    r"string\d+_voltage_v": "V",
    r"energy_day_wh": "Wh",
    r"energy_total_wh": "Wh",
    r"energy_partial_wh": "Wh",
    r"energy_week_wh": "Wh",
    r"energy_month_wh": "Wh",
    r"energy_year_wh": "Wh",
    r"energy_export_wh": "Wh",  # meter: delivered to the grid
    r"energy_import_wh": "Wh",  # meter: taken from the grid
    r"irradiance_w_m2": "W/m²",  # plane-of-array irradiance
    r"temp_module_c": "°C",
    r"wind_speed_m_s": "m/s",
    r"temp_inverter_c": "°C",
    r"temp_booster_c": "°C",
    r"temp_ambient_c": "°C",
    r"iso_resistance_mohm": "MOhm",
    r"cos_phi": "",
    r"state": "",
    r"inverter_state": "",
    r"alarm": "",
    r"heartbeat": "",
    r"active_power_limit_pct": "%",
    r"serial_number": "",
    r"part_number": "",
    r"model_code": "",
    r"grid_standard": "",
    r"slave_address": "",
    r"map_start": "",
    r"map_size": "",
}

_COMPILED: Final[list[tuple[re.Pattern[str], str]]] = [(re.compile(rf"^{k}$"), v) for k, v in _NORMALIZED.items()]
VENDOR_PREFIX: Final = "x_"


def expected_unit(name: str) -> str | None:
    """SI unit for a normalized name; None if the name is not normalized."""
    for pat, unit in _COMPILED:
        if pat.match(name):
            return unit
    return None


def check_point_name(name: str, unit: str) -> str | None:
    """Return an error message, or None if the name/unit pair is acceptable."""
    if name.startswith(VENDOR_PREFIX):
        return None if re.fullmatch(r"x_[a-z0-9_]+", name) else f"geçersiz üretici nokta adı: {name}"
    exp = expected_unit(name)
    if exp is None:
        return f"normalize olmayan nokta adı: {name} (üreticiye özgü ise 'x_' ile başlat)"
    if unit != exp:
        return f"{name}: birim '{unit}' olmalı '{exp}'"
    return None
