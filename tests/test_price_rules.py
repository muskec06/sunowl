"""PTF tiers, hysteresis, minimum hold, and resolution against calendar rules."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from sunowl.core.fleet import sim_fleet
from sunowl.curtail.price_rules import PriceRule, Tier, price_windows, tier_series
from sunowl.curtail.schedule import ScheduleRule, build_plan, setpoint_at

T0 = datetime(2026, 6, 22, 6, 0, tzinfo=UTC)  # 09:00 Istanbul
H = timedelta(hours=1)
TIERS = (Tier(max_price=1000, preset="med"), Tier(max_price=0, pct=0), Tier(max_price=500, preset="low"))


def series(prices: list[float], start: datetime = T0) -> list[tuple[datetime, float]]:
    return [(start + i * H, p) for i, p in enumerate(prices)]


def test_validation_and_sorting() -> None:
    r = PriceRule(name="ptf", tiers=TIERS)
    assert [t.max_price for t in r.tiers] == [0, 500, 1000]
    with pytest.raises(ValidationError):
        PriceRule(name="x", tiers=())
    with pytest.raises(ValidationError):
        PriceRule(name="x", tiers=(Tier(max_price=1, pct=1), Tier(max_price=1, pct=2)))
    with pytest.raises(ValidationError):
        Tier(max_price=1)


def test_tiers_hysteresis_and_min_hold() -> None:
    r = PriceRule(name="ptf", tiers=TIERS, hysteresis=50, min_hold_h=2)
    got = [i for _, i in tier_series(r, series([800, 300, -5, 20, 40, 60, 600, 1200]))]
    # tighten at once; relax only after 2 h held and when clear of the tier by 50
    assert got == [2, 1, 0, 0, 0, 1, 1, None]
    plain = PriceRule(name="ptf", tiers=TIERS)
    assert [i for _, i in tier_series(plain, series([800, 300, -5, 20, 1200]))] == [2, 1, 0, 1, None]


def test_gap_resets_and_windows_merge() -> None:
    r = PriceRule(name="ptf", tiers=TIERS, hysteresis=1000, min_hold_h=5)
    prices = series([-1, 900]) + series([900, 900], T0 + 3 * H)  # hour 2 missing
    assert [i for _, i in tier_series(r, prices)] == [0, 0, 2, 2]
    w = price_windows([r], prices)
    assert [(lv.name, a, b) for lv, a, b in w] == [
        ("ptf ≤0", T0, T0 + 2 * H),
        ("ptf ≤1000", T0 + 3 * H, T0 + 5 * H),
    ]
    assert price_windows([r.model_copy(update={"enabled": False})], prices) == []


def test_combined_with_calendar_rules() -> None:
    fleet = sim_fleet(2, 2)
    ptf = PriceRule(name="ptf", tiers=TIERS, sites=("GES01",))
    cal = ScheduleRule(name="noon", pct=50, start="12:00", end="14:00")  # 09:00-11:00 UTC
    prices = series([800, 300, -5, -5, 700, 2000])  # 06:00..12:00 UTC
    plan = build_plan(fleet, [cal], T0, T0 + 6 * H, extra=price_windows([ptf], prices))
    g1, g2 = plan[("GES01", "GES01-INV11")], plan[("GES02", "GES02-INV11")]
    pct = [setpoint_at(g1, T0 + i * H) for i in range(6)]
    assert pct == [60, 30, 0, 0, 50, None]  # med, low, 0, 0 (stricter than 50), calendar 50, none
    assert [setpoint_at(g2, T0 + i * H) for i in range(6)] == [None, None, None, 50, 50, None]  # GES02: calendar only
    low_prio = ptf.model_copy(update={"priority": -1})
    p2 = build_plan(fleet, [cal], T0, T0 + 6 * H, extra=price_windows([low_prio], prices))
    assert setpoint_at(p2[("GES01", "GES01-INV11")], T0 + 3 * H) == 50  # calendar outranks the price rule
    assert {s.rule for s in g1} >= {"ptf ≤0", "noon"}
