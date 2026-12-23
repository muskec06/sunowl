"""Huawei / Sungrow profiles against the manufacturers' documents: values a real device sends that the simulator
does not (missing inputs, stale fault codes, alarm bit fields)."""

from datetime import UTC, datetime

import pytest

from sunowl.alarms.engine import AlarmEngine
from sunowl.collector.poller import Reading
from sunowl.core.fleet import sim_fleet
from sunowl.drivers.codec import Value, decode_block
from sunowl.drivers.profile import Alarms, Group, Profile, load_profiles

PROFILES = load_profiles()
SG = PROFILES["sungrow_sg_cx"]
HW = PROFILES["huawei_sun2000"]
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)


def _sungrow_run(state: int, code: int) -> dict[str, Value]:
    regs = [0] * 43
    regs[5038 - 5003], regs[5045 - 5003] = state, code
    regs[5013 - 5003] = regs[5014 - 5003] = 0xFFFF  # one-MPPT model
    return decode_block(SG, 5003, 4, regs)


def test_sungrow_missing_inputs_read_none() -> None:
    v = _sungrow_run(0, 0)
    assert v["dc2_voltage_v"] is None and v["dc2_current_a"] is None and v["dc1_voltage_v"] == 0
    ext = decode_block(SG, 5130, 4, [6000, 105] + [0xFFFF] * 6)  # SG110CX: 9 MPPT
    assert ext["dc9_voltage_v"] == pytest.approx(600) and ext["dc9_current_a"] == pytest.approx(10.5)
    assert ext["dc10_voltage_v"] is None and ext["dc12_current_a"] is None
    strings = decode_block(SG, 7013, 4, [512] * 10 + [0xFFFF] * 14)  # SG50CX: 10 strings
    assert strings["string10_current_a"] == pytest.approx(5.12) and strings["string11_current_a"] is None


def test_sungrow_fault_code_only_in_fault_or_alarm_state() -> None:
    assert _sungrow_run(0x5500, 10)["alarm"] == 10
    assert _sungrow_run(0x9100, 548)["alarm"] == 548
    assert _sungrow_run(0, 10)["alarm"] == 0  # running again: the register still holds the last fault


def test_sungrow_code_ranges() -> None:
    def label(c: int) -> str | None:
        return SG.enum_label("alarm", c)

    assert label(548) == "String 1 anormal" and label(563) == "String 16 anormal"
    assert label(580) == "String 17 anormal" and label(595) == "String 32 anormal"
    assert label(81) == "PV4 anormal" and label(227) == "PV12 anormal"
    assert SG.alarms.severity(550) == "warning" and SG.alarms.severity(450) == "critical"
    assert SG.enum_label("x_device_type", 0x2C06) == "SG110CX"


def test_huawei_blocks_have_no_undefined_registers() -> None:
    """Section 6.3.2: a request that touches an undefined address fails as a whole."""
    for b in HW.blocks:
        covered = {a for p in HW.points_in(b) for a in range(p.address, p.address + p.size)}
        undocumented_here = set(range(b.start, b.end)) - covered
        assert undocumented_here <= {32067, 32068}, b.name  # line voltages BC / CA: defined, not used


@pytest.mark.parametrize("bits", [{}, {"x_alarm3": 1 << 6}, {"x_alarm1": 1 << 7, "x_alarm3": 1 << 6}])
def test_huawei_alarm_bits_raise_alarms(bits: dict[str, int]) -> None:
    eng = AlarmEngine(sim_fleet(1, 1, profile="huawei_sun2000", nominal_kw=100), PROFILES)
    dev = next(iter(eng.devs))
    values: dict[str, Value] = {"ac_power_w": 50_000.0, "alarm": 0, "inverter_state": 512}
    values |= {"x_alarm1": 0, "x_alarm2": 0, "x_alarm3": 0, **bits}
    eng.observe(Reading(dev, NOON, Group.FAST, values, ()))
    conds = {k.code: c for k, c in eng.conditions(NOON).items()}
    want = {"alarm:2015": "warning"} if "x_alarm3" in bits else {}
    want |= {"alarm:2032": "critical"} if "x_alarm1" in bits else {}
    assert {k: c.severity for k, c in conds.items()} == want
    if want:
        assert "PV string kaybı" in conds["alarm:2015"].message


def test_range_expansion_is_optional() -> None:
    a = Alarms.model_validate({"warning": [1, "5-7"], "bits": {"x_b": [10, 11]}})
    assert a.warning == (1, 5, 6, 7) and a.active_bits({"x_b": 2}) == [11] and a.active_bits({"x_b": None}) == []
    p = Profile.model_validate({"meta": {"id": "t", "vendor": "T"}, "enums": {"e": {0: "a", "3-4": "b {7}"}}})
    assert p.enums["e"] == {0: "a", 3: "b 7", 4: "b 8"}
