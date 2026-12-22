"""Daily site totals from the grid meter and the irradiance sensor (Faz 8/05b, D-078).

PR = E_AC / (P_STC x H_POA / 1 kW/m2): E_AC is the meter's export when the site has a meter, otherwise the inverter
sum; P_STC the site's ``dc_kwp`` (``installed_kw`` when unknown); H_POA the sensor's daily irradiation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Float, cast, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.analytics.energy import SLOT, counter_energy, power_energy
from sunowl.analytics.reactive import reactive_energy
from sunowl.db.schema import DeviceRow, GatewayRow, MeasurementRow, SiteDailyRow, SiteRow

MARGIN = timedelta(hours=6)
MIN_IRRADIATION_WH_M2 = 100.0  # below this (dark day / sensor fault) no PR


def performance_ratio(energy_wh: float, kwp: float, irradiation_wh_m2: float | None) -> float | None:
    if irradiation_wh_m2 is None or irradiation_wh_m2 < MIN_IRRADIATION_WH_M2 or kwp <= 0:
        return None
    return energy_wh / (kwp * irradiation_wh_m2)


@dataclass
class PeriodPR:
    """PR of several days and/or sites: sum of energy over sum of kWp x irradiation (not a mean of daily PRs),
    only over the site-days that have a PR."""

    energy_wh: float = 0.0
    reference_wh: float = 0.0
    days: int = 0

    def add(self, r: SiteDailyRow, site: SiteRow) -> None:
        kwp = site.dc_kwp or site.installed_kw
        if r.pr is None or r.irradiation_wh_m2 is None or kwp <= 0:
            return
        self.energy_wh += r.export_wh if r.export_wh is not None else r.inverter_wh
        self.reference_wh += kwp * r.irradiation_wh_m2
        self.days += 1

    @property
    def value(self) -> float | None:
        return self.energy_wh / self.reference_wh if self.reference_wh > 0 else None


@dataclass
class SiteDay:
    inverter_wh: float
    export_wh: float | None = None
    import_wh: float | None = None
    reactive_ind_varh: float | None = None
    reactive_cap_varh: float | None = None
    irradiation_wh_m2: float | None = None
    pr: float | None = None


async def _series(
    s: AsyncSession, ids: list[int], column: Any, a: datetime, b: datetime, slots: bool
) -> list[tuple[datetime, float]]:
    if not ids:
        return []
    if slots:  # 15-min averages, stamped at the slot middle
        slot = func.date_bin(
            text("INTERVAL '900 seconds'"), MeasurementRow.ts, text("TIMESTAMPTZ '2000-01-01 00:00:00+00'")
        ).label("slot")
        q = select(slot, func.avg(column)).where(
            MeasurementRow.device_id.in_(ids), MeasurementRow.ts >= a, MeasurementRow.ts < b, column.is_not(None)
        )
        rows = (await s.execute(q.group_by(text("slot")).order_by(text("slot")))).all()
        return [(t + SLOT / 2, float(v)) for t, v in rows]
    q = select(MeasurementRow.ts, column).where(
        MeasurementRow.device_id.in_(ids), MeasurementRow.ts >= a, MeasurementRow.ts < b, column.is_not(None)
    )
    return [(t, float(v)) for t, v in (await s.execute(q.order_by(MeasurementRow.ts))).all()]


def _extra(name: str) -> Any:
    return cast(MeasurementRow.extra[name].astext, Float)


async def site_day(s: AsyncSession, site: SiteRow, day: date, inverter_wh: float) -> SiteDay:
    tz = ZoneInfo(site.tz)
    a = datetime.combine(day, datetime.min.time(), tz).astimezone(ZoneInfo("UTC"))
    b = a + timedelta(days=1)
    kinds: dict[str, list[int]] = {}
    for i, kind in (
        await s.execute(
            select(DeviceRow.id, DeviceRow.kind)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .where(GatewayRow.site_id == site.id, DeviceRow.enabled.is_(True), DeviceRow.kind != "inverter")
        )
    ).all():
        kinds.setdefault(kind, []).append(i)
    out = SiteDay(inverter_wh)
    meters = kinds.get("meter", [])[:1]  # one grid-connection meter per site
    if meters:
        power = await _series(s, meters, MeasurementRow.ac_power_w, a - MARGIN, b + MARGIN, slots=True)
        nominal = site.installed_kw * 1000
        exp = counter_energy(
            await _series(s, meters, _extra("energy_export_wh"), a - MARGIN, b + MARGIN, False), power, nominal, tz
        )
        imp = counter_energy(
            await _series(s, meters, _extra("energy_import_wh"), a - MARGIN, b + MARGIN, False), [], nominal, tz
        )
        out.export_wh, out.import_wh = exp.by_day.get(day, 0.0), imp.by_day.get(day, 0.0)
        q = await _series(s, meters, _extra("ac_reactive_power_var"), a, b, slots=True)
        reactive = reactive_energy(power, q, a, b)
        if reactive is not None:
            out.reactive_ind_varh, out.reactive_cap_varh = reactive
    sensors = kinds.get("weather", [])[:1]
    if sensors:
        irr = await _series(s, sensors, _extra("irradiance_w_m2"), a - SLOT, b + SLOT, slots=True)
        out.irradiation_wh_m2 = power_energy(irr, a, b) if irr else None
    energy = out.export_wh if out.export_wh is not None else inverter_wh
    out.pr = performance_ratio(energy, site.dc_kwp or site.installed_kw, out.irradiation_wh_m2)
    return out


async def store_site_day(s: AsyncSession, org_id: str, site: SiteRow, day: date, sd: SiteDay, now: datetime) -> None:
    values = {
        "org_id": org_id,
        "inverter_wh": sd.inverter_wh,
        "export_wh": sd.export_wh,
        "import_wh": sd.import_wh,
        "reactive_ind_varh": sd.reactive_ind_varh,
        "reactive_cap_varh": sd.reactive_cap_varh,
        "irradiation_wh_m2": sd.irradiation_wh_m2,
        "pr": sd.pr,
        "computed_at": now,
    }
    stmt = insert(SiteDailyRow).values(site_id=site.id, day=day, **values)
    await s.execute(stmt.on_conflict_do_update(index_elements=["site_id", "day"], set_=values))
