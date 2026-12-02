from pathlib import Path
from typing import Any

import pytest
import yaml

from sunowl.core.fleet import (
    FleetConfigError,
    dump_fleet,
    load_fleet,
    parse_fleet,
    sim_fleet,
    sim_slave_layout,
)
from sunowl.core.models import CurtailMode

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "fleet.example.yaml"
KNOWN = {"abb_trio_gt05"}


def _base() -> dict[str, Any]:
    return {
        "org": {"id": "o1", "name": "Org"},
        "sites": [
            {
                "code": "GES01",
                "name": "Saha 1",
                "installed_kw": 100,
                "gateways": [
                    {
                        "code": "GW1",
                        "host": "127.0.0.1",
                        "port": 15021,
                        "devices": [
                            {"name": "INV11", "slave_id": 11, "profile": "abb_trio_gt05", "nominal_kw": 27.6},
                            {"name": "INV12", "slave_id": 12, "profile": "abb_trio_gt05", "nominal_kw": 27.6},
                        ],
                    }
                ],
            }
        ],
    }


def _dev(data: dict[str, Any], i: int = 0) -> dict[str, Any]:
    return data["sites"][0]["gateways"][0]["devices"][i]


def test_valid_minimal() -> None:
    f = parse_fleet(_base(), KNOWN)
    site = f.sites[0]
    assert site.curtail_mode is CurtailMode.DYNAMIC
    assert site.tz == "Europe/Istanbul"
    assert f.device_count() == 2
    d = site.gateways[0].devices[0]
    assert (d.presets.high, d.presets.med, d.presets.low) == (100, 60, 30)
    assert d.enabled


def test_duplicate_slave_id_on_gateway() -> None:
    data = _base()
    _dev(data, 1)["slave_id"] = 11
    with pytest.raises(FleetConfigError, match="slave_id 11 tekrar"):
        parse_fleet(data, KNOWN)


def test_same_slave_id_on_different_gateways_ok() -> None:
    data = _base()
    gw2 = {"code": "GW2", "host": "127.0.0.1", "devices": [dict(_dev(data))]}
    data["sites"][0]["gateways"].append(gw2)
    assert parse_fleet(data, KNOWN).device_count() == 3


@pytest.mark.parametrize("value", [-1, 101])
def test_preset_range(value: int) -> None:
    data = _base()
    _dev(data)["presets"] = {"high": value}
    with pytest.raises(FleetConfigError, match=r"presets\.high"):
        parse_fleet(data, KNOWN)


def test_unknown_profile() -> None:
    data = _base()
    _dev(data)["profile"] = "nope"
    with pytest.raises(FleetConfigError, match="bilinmeyen profil: nope"):
        parse_fleet(data, KNOWN)


@pytest.mark.parametrize(
    ("path", "value", "match"),
    [
        (("sites", 0, "tz"), "Mars/Base", "saat dilimi"),
        (("sites", 0, "curtail_mode"), "sometimes", "curtail_mode"),
        (("sites", 0, "gateways", 0, "protocol"), "udp", "protocol"),
        (("sites", 0, "gateways", 0, "devices", 0, "slave_id"), 0, "slave_id"),
        (("sites", 0, "gateways", 0, "devices", 0, "bogus"), 1, "bogus"),
    ],
)
def test_invalid_fields(path: tuple[Any, ...], value: Any, match: str) -> None:
    data = _base()
    node: Any = data
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = value
    with pytest.raises(FleetConfigError, match=match):
        parse_fleet(data, KNOWN)


def test_duplicate_site_code() -> None:
    data = _base()
    data["sites"].append(dict(data["sites"][0]))
    with pytest.raises(FleetConfigError, match="tekrar eden saha"):
        parse_fleet(data, KNOWN)


def test_load_missing_and_bad_yaml(tmp_path: Path) -> None:
    with pytest.raises(FleetConfigError, match="bulunamadı"):
        load_fleet(tmp_path / "x.yaml", KNOWN)
    bad = tmp_path / "bad.yaml"
    bad.write_text("org: [unclosed")
    with pytest.raises(FleetConfigError, match="YAML"):
        load_fleet(bad, KNOWN)


def test_slave_layout() -> None:
    slaves = [s for s, _ in sim_slave_layout()]
    assert slaves[:7] == list(range(11, 18))
    assert slaves[-1] == 57
    assert len(set(slaves)) == 35


def test_example_matches_generator_and_loads() -> None:
    f = load_fleet(EXAMPLE)  # real profiles dir
    assert f == sim_fleet()
    assert f.device_count() == 350
    hosts = {g.host for s in f.sites for g in s.gateways}
    assert hosts == {"127.0.0.1"}
    assert [g.port for s in f.sites for g in s.gateways] == list(range(15021, 15031))


def test_dump_roundtrip() -> None:
    f = sim_fleet(sites=2, inverters=3)
    assert parse_fleet(yaml.safe_load(dump_fleet(f)), KNOWN) == f
