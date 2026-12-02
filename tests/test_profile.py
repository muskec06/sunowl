from pathlib import Path
from typing import Any

import pytest
import yaml

from sunowl.drivers.codec import decode_block, encode_point
from sunowl.drivers.points import check_point_name, expected_unit
from sunowl.drivers.profile import CapabilityName, Profile, ProfileError, load_profile, load_profiles

FIX = Path(__file__).parent / "fixtures" / "profiles"
DEMO = FIX / "demo_vendor.yaml"


def _raw() -> dict[str, Any]:
    return yaml.safe_load(DEMO.read_text())


def test_load_demo() -> None:
    p = load_profile(DEMO)
    assert p.protocol_address(10) == 9
    live = next(b for b in p.blocks if b.name == "live")
    assert [x.name for x in p.points_in(live)] == ["state", "x_temp_raw", "ac_power_w", "energy_total_wh", "alarm"]
    cap = p.capabilities[CapabilityName.SET_ACTIVE_POWER]
    assert cap.select("dynamic").steps[-1].address == 508
    assert cap.select("dynamic", legacy=True).steps[0].address == 210
    with pytest.raises(KeyError):
        cap.select("permanent")
    assert load_profiles(FIX).keys() == {"demo_vendor"}


def test_decode_block_from_profile() -> None:
    p = load_profile(DEMO)
    regs = [0] * 8
    order = p.transport.default_word_order
    regs[0] = 6
    regs[1:2] = encode_point(p.point("x_temp_raw"), -5.5, order)
    regs[2:4] = encode_point(p.point("ac_power_w"), 20500.0, order)
    regs[4:6] = encode_point(p.point("energy_total_wh"), 1_500_000.0, order)
    regs[6] = 0xFFFF
    vals = decode_block(p, 10, 4, regs)
    assert vals["state"] == 6 and p.enum_label("state", 6) == "Run"
    assert vals["x_temp_raw"] == pytest.approx(-5.5)
    assert vals["ac_power_w"] == 20500.0
    assert vals["energy_total_wh"] == pytest.approx(1_500_000)
    assert vals["alarm"] is None
    assert "heartbeat" not in vals  # fc3 point not in an fc4 block
    assert p.enum_label("state", 99) == "bilinmeyen (99)"


@pytest.mark.parametrize(
    ("mutate", "match"),
    [
        (lambda d: d["points"].append({"name": "power", "address": 10}), "normalize olmayan"),
        (lambda d: d["points"].append({"name": "ac_voltage_v", "address": 17, "unit": "kV"}), "birim"),
        (lambda d: d["points"].append({"name": "state", "address": 17}), "tekrar eden"),
        (lambda d: d["points"].append({"name": "x_far", "address": 900}), "bloğunda değil"),
        (lambda d: d["points"].append({"name": "x_e", "address": 17, "enum": "nope"}), "bilinmeyen enum"),
        (lambda d: d["blocks"].append({"name": "big", "start": 0, "count": 200}), "count"),
        (lambda d: d["points"].append({"name": "x_s", "address": 17, "type": "ascii"}), "count gerekli"),
        (
            lambda d: d["capabilities"].update(
                {"reset_alarms": {"variants": [{"steps": [{"address": 181, "value": "$x"}]}]}}
            ),
            "tanımsız parametre",
        ),
        (lambda d: d["capabilities"].update({"fly": {"variants": [{}]}}), "capabilities"),
    ],
)
def test_invalid_profiles(tmp_path: Path, mutate: Any, match: str) -> None:
    d = _raw()
    mutate(d)
    f = tmp_path / "demo_vendor.yaml"
    f.write_text(yaml.safe_dump(d))
    with pytest.raises(ProfileError, match=match):
        load_profile(f)


def test_id_must_match_filename(tmp_path: Path) -> None:
    f = tmp_path / "other.yaml"
    f.write_text(DEMO.read_text())
    with pytest.raises(ProfileError, match="dosya adı"):
        load_profile(f)


def test_point_names() -> None:
    assert expected_unit("dc2_voltage_v") == "V"
    assert expected_unit("string12_current_a") == "A"
    assert expected_unit("power") is None
    assert check_point_name("x_vendor_thing", "") is None
    assert check_point_name("x_Bad", "") is not None
    assert check_point_name("ac_power_w", "W") is None


def test_profile_model_is_frozen() -> None:
    p = load_profile(DEMO)
    assert isinstance(p, Profile)
    with pytest.raises(ValueError):
        p.meta.id = "x"  # type: ignore[misc]
