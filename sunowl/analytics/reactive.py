"""Reactive energy and the grid operator's reactive penalty limits (ek/04a1, D-092).

Distribution companies bill reactive energy when, over a billing month, the reactive energy drawn exceeds a share
of the active energy drawn from the grid (defaults: inductive 20 %, capacitive 15 %; per site in fleet.yaml, to be
confirmed with each customer's tariff). A PV plant draws from the grid mostly at night, when idle inverter filters
and AC cables are capacitive; that is the usual penalty.

Measured at the grid-connection meter with the profiles' export-positive convention: capacitive (delivered)
Q > 0, inductive (absorbed) Q < 0. Only 15-minute slots in which the site is not exporting are counted, so the
transformer's daytime inductive absorption during export is not set against the small night import. Reactive
energy is integrated from the meter's Q readings (a warning, not a billing replacement); the active energy drawn
is the meter's import counter.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.alarms.engine import AlarmKey, Change
from sunowl.analytics.energy import SLOT
from sunowl.db.schema import SiteDailyRow, SiteRow
from sunowl.drivers.profile import Severity

MIN_IMPORT_WH = 50_000.0  # below this month-to-date import the ratios are too noisy to warn
NEAR = 0.8  # warn at 80 % of a limit
Status = Literal["ok", "near", "over", "insufficient", "no_data"]
KINDS = ("ind", "cap")
NAMES = {"ind": "Endüktif", "cap": "Kapasitif"}


def reactive_energy(
    power: Sequence[tuple[datetime, float]], q: Sequence[tuple[datetime, float]], a: datetime, b: datetime
) -> tuple[float, float] | None:
    """(inductive varh, capacitive varh) drawn in [a, b) from 15-min slot means stamped at the slot middle.

    A slot counts when the meter's mean active power is <= 0 (not exporting) or unknown. None = no Q readings."""
    hours = SLOT.total_seconds() / 3600
    p = dict(power)
    ind = cap = 0.0
    seen = False
    for t, v in q:
        if not a <= t < b:
            continue
        seen = True
        pw = p.get(t)
        if pw is not None and pw > 0:
            continue
        if v < 0:
            ind += -v * hours
        else:
            cap += v * hours
    return (ind, cap) if seen else None


@dataclass
class MonthReactive:
    site_id: int
    month: date  # first day
    days: int
    import_wh: float
    ind_varh: float
    cap_varh: float
    ind_limit_pct: float
    cap_limit_pct: float

    def pct(self, kind: str) -> float | None:
        if self.import_wh <= 0:
            return None
        return 100 * (self.ind_varh if kind == "ind" else self.cap_varh) / self.import_wh

    def limit(self, kind: str) -> float:
        return self.ind_limit_pct if kind == "ind" else self.cap_limit_pct

    def status(self, kind: str) -> Status:
        if self.days == 0:
            return "no_data"
        pct = self.pct(kind)
        if pct is None or self.import_wh < MIN_IMPORT_WH:
            return "insufficient"
        if pct >= self.limit(kind):
            return "over"
        return "near" if pct >= NEAR * self.limit(kind) else "ok"


def month_start(d: date) -> date:
    return d.replace(day=1)


def next_month(d: date) -> date:
    return (d.replace(day=1) + timedelta(days=32)).replace(day=1)


async def month_reactive(s: AsyncSession, site: SiteRow, month: date) -> MonthReactive:
    """Month-to-date totals from ``site_daily`` (days with meter Q readings only)."""
    a, b = month_start(month), next_month(month)
    row = (
        await s.execute(
            select(
                func.count(),
                func.coalesce(func.sum(SiteDailyRow.import_wh), 0.0),
                func.coalesce(func.sum(SiteDailyRow.reactive_ind_varh), 0.0),
                func.coalesce(func.sum(SiteDailyRow.reactive_cap_varh), 0.0),
            ).where(
                SiteDailyRow.site_id == site.id,
                SiteDailyRow.day >= a,
                SiteDailyRow.day < b,
                SiteDailyRow.reactive_ind_varh.is_not(None),
            )
        )
    ).one()
    days, imp, ind, cap = row
    return MonthReactive(
        site.id,
        a,
        int(days),
        float(imp or 0),
        float(ind or 0),
        float(cap or 0),
        site.reactive_ind_limit_pct,
        site.reactive_cap_limit_pct,
    )


def changes_for(site_code: str, m: MonthReactive, ts: datetime) -> list[Change]:
    """Alarm changes for one site: per kind at most one of ``reactive_<kind>_near`` (warning) and
    ``reactive_<kind>_over`` (critical) open; the other codes are cleared. Idempotent through the alarm store."""
    out: list[Change] = []
    source = f"{site_code}/reactive"
    for kind in KINDS:
        st = m.status(kind)
        pct = m.pct(kind)
        levels: tuple[tuple[str, Severity], ...] = (("near", "warning"), ("over", "critical"))
        for level, severity in levels:
            key = AlarmKey(site_code, source, f"reactive_{kind}_{level}")
            if st == level:
                msg = (
                    f"{site_code}: {NAMES[kind]} reaktif oran %{pct:.1f} (sınır %{m.limit(kind):g}, "
                    f"{m.month:%m.%Y} ay başından beri)"
                )
                out.append(Change("open", key, ts, severity, msg, {"pct": round(pct or 0, 2)}))
            else:
                out.append(Change("clear", key, ts))
    return out
