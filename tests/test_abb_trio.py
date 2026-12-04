from pathlib import Path

import pytest
import yaml

from sunowl.drivers.codec import Value, decode_block, identity_mismatches, resolve_step_value
from sunowl.drivers.profile import CapabilityName, Group, Profile, load_profiles

DUMP = Path(__file__).parent / "fixtures" / "abb_trio_dump.yaml"


@pytest.fixture(scope="module")
def profile() -> Profile:
    return load_profiles()["abb_trio_gt05"]


def _decoded(profile: Profile) -> dict[str, Value]:
    dump = yaml.safe_load(DUMP.read_text())
    out: dict[str, Value] = {}
    for start, words in dump.items():
        regs = [int(w, 16) for w in words.split()]
        out.update(decode_block(profile, int(start), 4, regs))
    return out


def test_blocks(profile: Profile) -> None:
    assert [(b.start, b.count, b.group) for b in profile.blocks] == [
        (100, 24, Group.STATIC),
        (124, 8, Group.FAST),
        (132, 20, Group.FAST),
        (152, 22, Group.SLOW),
        (301, 2, Group.SLOW),
        (506, 9, Group.STATIC),
        (308, 2, Group.OPTIONAL),
        (310, 5, Group.SLOW),
        (315, 10, Group.OPTIONAL),
        (325, 45, Group.SLOW),
    ]
    assert {b.name: b.requires for b in profile.blocks if b.requires} == {
        "comm_board": {"x_comm_board_present": 1},
        "fuse_status": {"x_fuse_board_present": 1},
        "comm_inputs": {"x_comm_board_present": 1},
        "fuse_strings": {"x_fuse_board_present": 1},
    }
    assert profile.protocol_address(124) == 123


def test_sample_dump_values(profile: Profile) -> None:
    v = _decoded(profile)

    def label(name: str) -> str | None:
        raw = v[name]
        assert isinstance(raw, int)
        return profile.enum_label(name, raw)

    assert v["map_start"] == 4370 and v["map_size"] == 72 and v["slave_address"] == 11
    assert v["serial_number"] == "123456-3G21"
    assert label("model_code") == "TRIO-27.6-400"
    assert label("grid_standard") == "TURKEY HV"
    assert label("state") == "Run"
    assert label("inverter_state") == "MPPT"
    assert label("dc1_state") == "MPPT"
    assert label("alarm") == "No Alarm"
    assert v["energy_day_wh"] == 85250.0
    assert v["energy_total_wh"] == pytest.approx(412_345_500, rel=1e-6)  # kWh -> Wh
    assert v["ac_voltage_v"] == 231.5
    assert v["ac_current_a"] == 30.25
    assert v["ac_power_w"] == 20500.0
    assert v["frequency_hz"] == pytest.approx(50.01, abs=1e-4)
    assert v["dc1_power_w"] == 10600.0 and v["dc2_voltage_v"] == 630.0 and v["dc1_current_a"] == 16.5625
    assert v["temp_inverter_c"] == 48.5 and v["temp_booster_c"] == 52.25
    assert v["iso_resistance_mohm"] == 12.5
    assert v["cos_phi"] == pytest.approx(0.998, abs=1e-6)


def test_identity(profile: Profile) -> None:
    assert identity_mismatches(profile, {(4, 100): 4370, (4, 101): 72}) == []
    bad = identity_mismatches(profile, {(4, 100): 4370, (4, 101): 70})
    assert bad == ["101: beklenen 72, okunan 70"]
    assert len(identity_mismatches(profile, {})) == 2


def test_state_tables_complete(profile: Profile) -> None:
    assert profile.enums["global_state"][25] == "Remote OFF"
    assert profile.enums["alarm_state"][50] == "Remote Off (E035)"
    assert len(profile.enums["alarm_state"]) == 65
    assert set(profile.enums["dcdc_state"]) == set(range(20))


@pytest.mark.parametrize(
    ("mode", "legacy", "writes"),
    [
        ("dynamic", False, [(501, 1), (502, 0), (508, 40)]),
        ("permanent", False, [(501, 1), (502, 1), (512, 40)]),
        ("dynamic", True, [(210, 40)]),
        ("permanent", True, [(212, 40)]),
    ],
)
def test_set_active_power_steps(profile: Profile, mode: str, legacy: bool, writes: list[tuple[int, int]]) -> None:
    v = profile.capabilities[CapabilityName.SET_ACTIVE_POWER].select(mode, legacy)
    assert [(s.address, resolve_step_value(s.value, {"percent": 40})) for s in v.steps] == writes
    assert v.readback[-1].address == writes[-1][0]
    assert all(s.fc == 6 for s in v.steps)


def test_other_capabilities(profile: Profile) -> None:
    caps = profile.capabilities
    assert caps[CapabilityName.RESET_ACTIVE_POWER].select().steps[0].address == 515
    assert caps[CapabilityName.RESET_ACTIVE_POWER].select(legacy=True).steps[0].address == 215
    onoff = caps[CapabilityName.REMOTE_ON_OFF]
    assert onoff.params["state"].values == {"on": 0, "off": 1}
    assert onoff.select().steps[0].address == 180
    assert caps[CapabilityName.RESET_ALARMS].select().steps[0].address == 181
    assert caps[CapabilityName.HEARTBEAT].select().read == 300
