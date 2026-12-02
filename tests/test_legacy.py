import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from sunowl.cli import app
from sunowl.core.fleet import load_fleet
from sunowl.core.legacy import import_legacy

FIX = Path(__file__).parent / "fixtures"


def _load(name: str) -> Any:
    return json.loads((FIX / name).read_text())


def test_single_gateway() -> None:
    res = import_legacy(_load("legacy_single.json"), site="GES05", org_id="acme")
    assert res.errors == []
    assert res.fleet is not None
    site = res.fleet.sites[0]
    assert site.code == "GES05" and res.fleet.org.id == "acme"
    gw = site.gateways[0]
    assert (gw.host, gw.port) == ("192.0.2.10", 502)
    d11, d12, d21 = gw.devices
    assert (d11.presets.high, d11.presets.med, d11.presets.low) == (100, 60, 20)
    assert d12.presets.med == 50
    assert d21.slave_id == 21 and d21.tags == ("string2",) and d21.nominal_kw == 20
    assert all(d.profile == "abb_trio_gt05" for d in gw.devices)
    assert "INV-12: power_med yok, 50 kullanıldı" in res.warnings
    assert site.installed_kw == round(27.6 * 2 + 20, 1)


def test_multi_reports_duplicate_slave() -> None:
    res = import_legacy(_load("legacy_multi.json"))
    assert res.fleet is None
    assert res.errors == ["GES02-GW1: slave_id 11 tekrar ediyor (GES02-11, GES02-11b)"]


def test_multi_ok_and_aliases() -> None:
    data = _load("legacy_multi.json")
    data["sites"][1]["inverters"].pop()
    res = import_legacy(data)
    assert res.fleet is not None and res.errors == []
    assert [s.code for s in res.fleet.sites] == ["GES01", "GES02"]
    assert res.fleet.sites[0].gateways[0].devices[1].slave_id == 12  # "unit" alias
    assert res.fleet.sites[1].gateways[0].devices[0].tags == ("string1", "east")


def test_site_mapping_and_bare_list() -> None:
    inv = [{"name": "A", "id": 31, "power_high": 100, "power_med": 50, "power_low": 30, "kw": 20}]
    res = import_legacy({"GES03": {"host": "192.0.2.13", "inverters": inv}})
    assert res.fleet is not None and res.fleet.sites[0].code == "GES03"
    res = import_legacy(inv, host="192.0.2.14", site="GES04")
    assert res.fleet is not None and res.fleet.sites[0].gateways[0].host == "192.0.2.14"
    res = import_legacy(inv)
    assert res.fleet is None and "gateway adresi yok" in res.errors[0]


def test_invalid_values() -> None:
    bad = {"ip": "192.0.2.1", "inverters": [{"name": "X", "slave_id": 11, "power_high": 150}]}
    res = import_legacy(bad)
    assert res.fleet is None and "high" in res.errors[0] and "100" in res.errors[0]
    assert import_legacy({"foo": 1}).errors


def test_cli_writes_valid_fleet(tmp_path: Path) -> None:
    out = tmp_path / "fleet.yaml"
    r = CliRunner().invoke(app, ["import-legacy", str(FIX / "legacy_single.json"), "-o", str(out)])
    assert r.exit_code == 0, r.output
    assert "uyarı: INV-12: power_med yok" in r.output
    assert load_fleet(out).device_count() == 3
    r = CliRunner().invoke(app, ["import-legacy", str(FIX / "legacy_multi.json"), "-o", str(out)])
    assert r.exit_code == 1
