"""Read-only field probe (faz-10/01a): plausibility, word-order detection, latency, never a write."""

import click
import pytest
from typer.testing import CliRunner

from sunowl.cli import app
from sunowl.collector.probe import check_counters, check_values, probe_site, read_only
from sunowl.collector.worker import GatewayWorker, WritesLocked
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Device, Fleet
from sunowl.drivers.profile import Group, WordOrder, load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.fleet import SimFleet
from tests.test_poller import NOON

PROFILES = load_profiles()
INV = Device(name="GES01-INV11", slave_id=11, profile="abb_trio_gt05", nominal_kw=27.6)


def test_check_values() -> None:
    good = {"ac_voltage_v": 231.0, "frequency_hz": 50.01, "ac_power_w": 20_000.0, "energy_total_wh": 1.2e8,
            "temp_inverter_c": 45.0, "slave_address": 11, "serial_number": "123456", "cos_phi": 1.0}  # fmt: skip
    assert check_values(INV, good) == []
    bad = check_values(INV, {**good, "ac_voltage_v": 4.6e-41, "frequency_hz": 3.2e9, "slave_address": 12})
    msgs = " | ".join(f.message for f in bad)
    assert [f.level for f in bad] == ["fail", "fail", "fail"]
    assert "ac_voltage_v" in msgs and "frequency_hz" in msgs and "word order" in msgs
    assert "adres 12, fleet.yaml'da 11" in msgs
    assert check_values(INV, {"ac_power_w": float("nan")})[0].level == "fail"
    assert check_counters(INV, [{"energy_total_wh": 10.0}, {"energy_total_wh": 9.0}])[0].level == "fail"
    assert check_counters(INV, [{"energy_total_wh": 10.0}, {}, {"energy_total_wh": 10.5}]) == []


def test_read_only_locks_every_gateway() -> None:
    f = read_only(sim_fleet(2, 1))
    assert all(s.writes is False and all(g.writes is False for g in s.gateways) for s in f.sites)


async def _sim(inverters: int = 3) -> tuple[SimFleet, Fleet]:
    fleet = sim_fleet(1, inverters, meter="janitza_umg")
    sf = SimFleet(fleet, ManualClock(NOON), seed=2, delay_ms=2)
    ports = await sf.start(port_override=0)
    s = fleet.sites[0]
    gws = tuple(g.model_copy(update={"port": ports[g.code], "timeout_s": 0.3, "inter_request_delay_ms": 0})
                for g in s.gateways)  # fmt: skip
    return sf, fleet.model_copy(update={"sites": (s.model_copy(update={"gateways": gws}),)})


async def test_probe_sim_site_passes() -> None:
    sf, fleet = await _sim()
    try:
        rep = await probe_site(fleet, "GES01", PROFILES, rounds=2, pause_s=0)
    finally:
        await sf.stop()
    md = rep.to_markdown()
    assert rep.ok, md
    [g] = rep.gateways
    assert len(g.devices) == 4 and all(d.answered for d in g.devices.values())
    assert g.errors == 0 and g.p(0.5) is not None and g.suggested_period(Group.FAST) is not None
    assert "GEÇTİ" in md and "GES01-INV11" in md and "127.0.0.1" not in md  # gateways by code, never by host
    assert "| GES01-GW1 | 4/4 |" in md


async def test_probe_flags_wrong_word_order_and_missing_device() -> None:
    sf, fleet = await _sim(2)
    abb = PROFILES["abb_trio_gt05"]
    wrong = abb.model_copy(
        update={"transport": abb.transport.model_copy(update={"default_word_order": WordOrder.ABCD})}
    )
    s = fleet.sites[0]
    gw = s.gateways[0]
    ghost = Device(name="GES01-INV40", slave_id=40, profile="abb_trio_gt05", nominal_kw=27.6)
    gw = gw.model_copy(update={"devices": (*gw.devices, ghost)})
    fleet = fleet.model_copy(update={"sites": (s.model_copy(update={"gateways": (gw,)}),)})
    try:
        rep = await probe_site(fleet, "GES01", {**PROFILES, "abb_trio_gt05": wrong}, rounds=1, pause_s=0)
    finally:
        await sf.stop()
    fs = rep.findings()
    assert not rep.ok
    assert any(f.device == "GES01-INV40" and "yanıt yok" in f.message for f in fs)
    assert any(f.device == "GES01-INV11" and "word order" in f.message for f in fs)
    assert "SORUN VAR" in rep.to_markdown()


async def test_probe_worker_refuses_writes() -> None:
    f = read_only(sim_fleet(1, 1))
    w = GatewayWorker(f.sites[0].gateways[0])
    with pytest.raises(WritesLocked):
        await w.write(11, 1000, [1])


def test_cli_unknown_site_and_read_only_flag(tmp_path: object) -> None:
    r = CliRunner().invoke(app, ["collect", "--help"])
    assert "--read-only" in click.unstyle(r.output)  # colours are forced on GitHub Actions
    r = CliRunner().invoke(app, ["probe", "--site", "NOPE", "--config", "examples/fleet.example.yaml"])
    assert r.exit_code != 0 and isinstance(r.exception, LookupError)


def test_pilot_template_is_write_locked() -> None:
    from pathlib import Path

    from sunowl.core.fleet import load_fleet

    f = load_fleet(Path("examples/fleet.pilot-ges01.example.yaml"))
    gw = f.sites[0].gateways[0]
    assert f.sites[0].writes is False and gw.writes is False and gw.host == "192.0.2.10"  # RFC 5737, not real
