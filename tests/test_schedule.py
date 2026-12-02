"""Calendar rules -> 15-minute setpoint plan."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Presets
from sunowl.curtail.schedule import ScheduleRule, Segment, build_plan, setpoint_at

TZ = ZoneInfo("Europe/Istanbul")
MON = date(2026, 6, 22)  # a Monday


def L(d: date, h: int, m: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, h, m, tzinfo=TZ).astimezone(UTC)


def day_range(d: date, days: int = 1) -> tuple[datetime, datetime]:
    return L(d, 0), L(d + timedelta(days=days), 0)


FLEET = sim_fleet(2, 4)  # GES01/GES02, INV11..14; tags string1/string2


def test_validation() -> None:
    with pytest.raises(ValidationError):
        ScheduleRule(name="x")  # neither preset nor pct
    with pytest.raises(ValidationError):
        ScheduleRule(name="x", pct=50, preset="low")
    with pytest.raises(ValidationError):
        ScheduleRule(name="x", pct=50, start="10:10")  # not on the 15-minute grid
    with pytest.raises(ValidationError):
        ScheduleRule(name="x", pct=50, days=(7,))
    with pytest.raises(ValidationError):
        ScheduleRule(name="x", pct=50, valid_from=MON, valid_to=MON - timedelta(days=1))


def test_weekday_window_site_and_segments() -> None:
    r = ScheduleRule(name="noon", days=(0, 1, 2, 3, 4), start="11:00", end="14:30", sites=("GES01",), pct=40)
    plan = build_plan(FLEET, [r], *day_range(MON, 7))
    assert set(plan) == {("GES01", f"GES01-INV{s}") for s in (11, 12, 13, 14)}
    segs = plan[("GES01", "GES01-INV11")]
    assert len(segs) == 5  # Mon..Fri only
    assert segs[0] == Segment(L(MON, 11), L(MON, 14, 30), 40, "noon")
    assert setpoint_at(segs, L(MON, 14, 15)) == 40 and setpoint_at(segs, L(MON, 14, 30)) is None
    assert setpoint_at(segs, L(MON + timedelta(days=5), 12)) is None  # Saturday


def test_presets_tags_priority_and_tie() -> None:
    fleet = sim_fleet(1, 4)
    dev = list(fleet.sites[0].gateways[0].devices)
    dev[0] = dev[0].model_copy(update={"presets": Presets(low=20)})
    dev[1] = dev[1].model_copy(update={"tags": ("string2",)})
    gw = fleet.sites[0].gateways[0].model_copy(update={"devices": tuple(dev)})
    fleet = fleet.model_copy(update={"sites": (fleet.sites[0].model_copy(update={"gateways": (gw,)}),)})
    rules = [
        ScheduleRule(name="all-low", preset="low", start="10:00", end="16:00"),
        ScheduleRule(name="s2-med", preset="med", tags=("string2",), start="12:00", end="13:00", priority=1),
        ScheduleRule(name="tie-35", pct=35, start="15:00", end="16:00"),
    ]
    plan = build_plan(fleet, rules, *day_range(MON))
    inv11, inv12 = plan[("GES01", "GES01-INV11")], plan[("GES01", "GES01-INV12")]
    assert setpoint_at(inv11, L(MON, 11)) == 20  # device preset low=20
    assert setpoint_at(inv11, L(MON, 12, 30)) == 20  # the tag rule does not match INV11
    assert setpoint_at(inv12, L(MON, 12, 30)) == 60  # priority beats the stricter rule
    assert setpoint_at(inv12, L(MON, 15, 30)) == 30  # same priority: lower setpoint (30 < 35) wins
    assert [s.rule for s in inv12] == ["all-low", "s2-med", "all-low"]


def test_midnight_wrap_holidays_exceptions_validity() -> None:
    night = ScheduleRule(name="night", start="22:00", end="02:00", pct=0, days=(6,))  # Sunday night
    plan = build_plan(FLEET, [night], *day_range(MON - timedelta(days=1), 2))
    segs = plan[("GES02", "GES02-INV11")]
    assert segs == [Segment(L(MON - timedelta(days=1), 22), L(MON, 2), 0, "night")]
    hol = MON + timedelta(days=1)
    rules = [
        ScheduleRule(name="workday", pct=50, start="12:00", end="13:00", holidays="skip", except_dates=(MON,)),
        ScheduleRule(name="holiday", pct=10, start="12:00", end="13:00", holidays="only"),
        ScheduleRule(name="june", pct=70, start="08:00", end="09:00", valid_to=MON + timedelta(days=2)),
    ]
    p = build_plan(FLEET, rules, *day_range(MON, 5), holidays=[hol])[("GES01", "GES01-INV12")]
    at = lambda d, h: setpoint_at(p, L(MON + timedelta(days=d), h))  # noqa: E731
    assert [at(i, 12) for i in range(5)] == [None, 10, 50, 50, 50]  # Mon excepted, Tue holiday
    assert [at(i, 8) for i in range(5)] == [70, 70, 70, None, None]


def test_disabled_devices_and_rules_and_partial_range() -> None:
    fleet = sim_fleet(1, 2)
    dev = fleet.sites[0].gateways[0].devices
    gw = (
        fleet.sites[0]
        .gateways[0]
        .model_copy(update={"devices": (dev[0].model_copy(update={"enabled": False}), dev[1])})
    )
    fleet = fleet.model_copy(update={"sites": (fleet.sites[0].model_copy(update={"gateways": (gw,)}),)})
    rules = [ScheduleRule(name="a", pct=50), ScheduleRule(name="off", pct=0, enabled=False)]
    plan = build_plan(fleet, rules, L(MON, 10, 7), L(MON, 11, 1))
    assert list(plan) == [("GES01", dev[1].name)]
    assert plan[("GES01", dev[1].name)] == [Segment(L(MON, 10), L(MON, 11, 15), 50, "a")]  # aligned to 15 min
    with pytest.raises(ValueError):
        build_plan(fleet, rules, datetime(2026, 6, 22), datetime(2026, 6, 23))
