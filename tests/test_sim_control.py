import asyncio
from datetime import UTC, datetime

import pytest
from pymodbus.client import AsyncModbusTcpClient

from sunowl.core.fleet import sim_fleet
from sunowl.drivers.codec import decode_block
from sunowl.drivers.profile import load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.device import SimInverter
from sunowl.sim.faults import FaultController, send_command
from sunowl.sim.fleet import SimFleet

PROFILE = load_profiles()["abb_trio_gt05"]
NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)
GW = "GES01-GW1"


def _fleet(inverters: int = 3) -> tuple[SimFleet, ManualClock]:
    clock = ManualClock(NOON)
    return SimFleet(sim_fleet(1, inverters), clock, seed=3, delay_ms=1), clock


def _w(dev: SimInverter, clock: ManualClock, plc: int, value: int) -> None:
    assert dev.write(plc - 1, [value], clock.now()) is None


def _reg(dev: SimInverter, plc: int) -> int:
    return dev.regs[3][plc - 1]


def _step(dev: SimInverter, clock: ManualClock, seconds: float) -> None:
    clock.advance(seconds)
    dev.update(clock.now())


def test_dynamic_ramp_then_timeout_returns_to_full() -> None:
    sf, clock = _fleet(1)
    dev = sf.gateways[GW].devices[11]
    _w(dev, clock, 501, 1)
    _w(dev, clock, 502, 0)
    _w(dev, clock, 508, 40)
    assert dev.limit_pct == 100  # ramp: 503=15 -> 60 s full scale
    _step(dev, clock, 18)
    assert dev.limit_pct == pytest.approx(70, abs=0.5)
    _step(dev, clock, 30)
    assert dev.limit_pct == 40
    assert dev.ac_power_w(clock.now()) <= 0.4 * 27600 + 1e-6
    _step(dev, clock, 60)  # keepalive refresh inside timeout (504=2 min)
    _w(dev, clock, 508, 40)
    _step(dev, clock, 110)
    assert dev.limit_pct == 40
    _step(dev, clock, 20)  # 130 s since last write > 120 s
    assert dev.target_pct(clock.now()) == 100
    _step(dev, clock, 60)
    assert dev.limit_pct == 100


def test_permanent_reset_and_permille() -> None:
    sf, clock = _fleet(1)
    dev = sf.gateways[GW].devices[11]
    _w(dev, clock, 503, 0)  # no ramp
    _w(dev, clock, 501, 0)  # permille
    _w(dev, clock, 512, 255)
    _w(dev, clock, 502, 1)
    assert dev.limit_pct == pytest.approx(25.5)
    _step(dev, clock, 3600)  # permanent: no timeout
    assert dev.limit_pct == pytest.approx(25.5)
    _w(dev, clock, 515, 1)
    assert dev.limit_pct == 100 and _reg(dev, 515) == 0 and _reg(dev, 512) == 1000


def test_legacy_api() -> None:
    sf, clock = _fleet(1)
    dev = sf.gateways[GW].devices[11]
    _w(dev, clock, 503, 0)
    _w(dev, clock, 212, 30)
    assert dev.limit_pct == 30
    _w(dev, clock, 215, 1)
    assert dev.limit_pct == 100 and _reg(dev, 212) == 100


def test_remote_off_and_alarm_reset() -> None:
    sf, clock = _fleet(1)
    dev = sf.gateways[GW].devices[11]
    _w(dev, clock, 180, 1)
    assert dev.truth["state"] == 25 and dev.truth["ac_power_w"] == 0
    _w(dev, clock, 180, 0)
    assert dev.truth["state"] == 6
    dev.set_alarm(38)
    dev.update(clock.now())
    assert dev.truth["alarm"] == 38 and dev.truth["state"] == 9
    _w(dev, clock, 181, 1)
    assert dev.truth["alarm"] == 0 and dev.truth["state"] == 6 and _reg(dev, 181) == 0


async def test_broadcast_and_faults_over_network() -> None:
    sf, clock = _fleet(3)
    ports = await sf.start(port_override=0)
    fc = FaultController(sf)
    ctl = await fc.serve(port=0)
    ctl_port = ctl.sockets[0].getsockname()[1]
    sf.gateways[GW].absent_timeout_s = 0.05
    c = AsyncModbusTcpClient("127.0.0.1", port=ports[GW], timeout=1, retries=0)
    try:
        assert await c.connect()
        # broadcast: no answer, applied to every slave
        await c.write_register(502, 0, device_id=0, no_response_expected=True)  # PLC 503 ramp=0
        await c.write_register(507, 50, device_id=0, no_response_expected=True)  # PLC 508 dynamic=50
        await asyncio.sleep(0.05)
        assert all(d.limit_pct == 50 for d in sf.gateways[GW].devices.values())

        # unresponsive -> gateway answers 0x0B
        assert (
            await send_command({"op": "inject", "kind": "unresponsive", "gateway": GW, "slave": 11}, port=ctl_port)
        )["ok"]
        rr = await c.read_input_registers(123, count=8, device_id=11)
        assert rr.isError() and rr.exception_code == 0x0B
        # busy -> exception 06
        await fc.inject("busy", GW, 12)
        rr = await c.read_input_registers(123, count=8, device_id=12)
        assert rr.isError() and rr.exception_code == 0x06
        # alarm code
        await fc.inject("alarm", GW, 13, code=38)
        rr = await c.read_input_registers(123, count=8, device_id=13)
        assert decode_block(PROFILE, 124, 4, rr.registers)["alarm"] == 38
        # underperform
        dev13 = sf.gateways[GW].devices[13]
        await fc.clear(GW, 13)
        full = dev13.ac_power_w(clock.now())
        await fc.inject("underperform", GW, 13, factor=0.5)
        assert dev13.ac_power_w(clock.now()) < full
        # slow line
        await fc.inject("slow_line", GW, delay_ms=150)
        loop = asyncio.get_running_loop()
        t0 = loop.time()
        assert not (await c.read_input_registers(123, count=8, device_id=13)).isError()
        assert loop.time() - t0 >= 0.14
        # gateway down -> connection fails; clear brings it back on the same port
        await fc.inject("gateway_down", GW)
        c.close()
        c2 = AsyncModbusTcpClient("127.0.0.1", port=ports[GW], timeout=0.5, retries=0, reconnect_delay=0)
        assert not await c2.connect()
        await fc.clear(GW)
        c3 = AsyncModbusTcpClient("127.0.0.1", port=ports[GW], timeout=1, retries=0)
        assert await c3.connect()
        for sid in (11, 12, 13):
            assert not (await c3.read_input_registers(123, count=8, device_id=sid)).isError()
        assert sf.gateways[GW].delay_s == 0.001
        c3.close()
        bad = await send_command({"op": "inject", "kind": "nope", "gateway": GW}, port=ctl_port)
        assert not bad["ok"]
    finally:
        c.close()
        ctl.close()
        await sf.stop()
