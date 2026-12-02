"""SunSpec discovery, profile generation and scale-factor decoding against a synthetic register map."""

from collections.abc import Sequence

import pytest

from sunowl.drivers.codec import decode_block, encode_point, resolve_step_value
from sunowl.drivers.profile import CapabilityName, Profile
from sunowl.drivers.sunspec import (
    MARKER,
    ModelRef,
    SunSpecError,
    build_profile,
    discover,
    discover_profile,
)

LENGTHS = {1: 66, 103: 50, 120: 26, 121: 30, 122: 44, 123: 24, 160: 8 + 2 * 20}


class Device:
    """Register image of a SunSpec device: 'SunS', models with given lengths, end marker."""

    def __init__(self, ids: Sequence[int], base: int = 40000, lengths: dict[int, int] = LENGTHS) -> None:
        self.regs: dict[int, int] = {base: MARKER[0], base + 1: MARKER[1]}
        self.models: list[ModelRef] = []
        a = base + 2
        for mid in ids:
            n = lengths[mid]
            self.regs[a], self.regs[a + 1] = mid, n
            self.models.append(ModelRef(mid, a + 2, n))
            for i in range(n):
                self.regs[a + 2 + i] = 0
            a += 2 + n
        self.regs[a], self.regs[a + 1] = 0xFFFF, 0
        self.reads = 0

    async def read(self, address: int, count: int) -> list[int]:
        self.reads += 1
        if address not in self.regs:
            raise OSError("illegal data address")
        return [self.regs.get(address + i, 0) for i in range(count)]

    def put(self, prof: Profile, values: dict[str, float | int | str], sfs: dict[str, int]) -> None:
        for name, sf in sfs.items():
            p = prof.point(name)
            self.regs[p.address] = encode_point(p, sf, prof.word_order_of(p))[0]
        for name, v in values.items():
            p = prof.point(name)
            sf = sfs.get(p.scale_sf, 0) if p.scale_sf else 0
            for i, r in enumerate(encode_point(p, v, prof.word_order_of(p), sf)):
                self.regs[p.address + i] = r

    def decode(self, prof: Profile) -> dict[str, object]:
        out: dict[str, object] = {}
        for b in prof.blocks:
            out |= decode_block(prof, b.start, 3, [self.regs.get(b.start + i, 0) for i in range(b.count)], out)  # type: ignore[arg-type]
        return out


CHAIN = (1, 103, 120, 121, 122, 123, 160)
SFS = {"x_w_sf": 1, "x_v_sf": -1, "x_a_sf": -2, "x_hz_sf": -2, "x_wh_sf": 0, "x_pf_sf": -1, "x_va_sf": 1,
       "x_var_sf": 1, "x_dca_sf": -2, "x_dcv_sf": -1, "x_dcw_sf": 1, "x_tmp_sf": -1, "x_wrtg_sf": 1,
       "x_wmax_sf": 1, "x_wmaxlimpct_sf": -2, "x_mppt_dca_sf": -2, "x_mppt_dcv_sf": -1,
       "x_mppt_dcw_sf": 0}  # fmt: skip


async def test_discover_chain_and_alternative_base() -> None:
    dev = Device(CHAIN)
    assert await discover(dev.read) == dev.models
    assert [m.id for m in await discover(Device((1, 113), base=50000, lengths={1: 66, 113: 60}).read)] == [1, 113]
    with pytest.raises(SunSpecError, match="SunS"):
        await discover(Device(()).read, bases=(0,))
    broken = Device((1, 103))
    broken.regs[40000 + 2 + 2 + 66 + 1] = 0  # zero length
    with pytest.raises(SunSpecError, match="bozuk"):
        await discover(broken.read)


async def test_profile_decodes_scaled_values() -> None:
    dev = Device(CHAIN)
    prof = build_profile(dev.models, limpct_sf=-2)
    assert prof.meta.id == "sunspec_1_103_120_121_122_123_160"
    assert all(b.count <= 125 for b in prof.blocks) and {b.group for b in prof.blocks} == {"static", "fast", "slow"}
    truth: dict[str, float | int | str] = {
        "serial_number": "SN123",
        "x_manufacturer": "ACME Solar",
        "ac_power_w": 18_430,
        "ac_voltage_v": 231.4,
        "ac_current_a": 26.71,
        "x_ac_current_l3_a": 26.5,
        "frequency_hz": 50.01,
        "cos_phi": 0.99,
        "energy_total_wh": 123_456_789,
        "dc_power_w": 19_000,
        "temp_inverter_c": 41.5,
        "state": 4,
        "x_rated_w": 27_600,
        "active_power_limit_pct": 55.5,
        "dc1_current_a": 9.87,
        "dc2_voltage_v": 640.2,
        "dc2_power_w": 6321,
    }
    dev.put(prof, truth, SFS)
    got = dev.decode(prof)
    for k, v in truth.items():
        assert got[k] == (v if isinstance(v, str) else pytest.approx(v, rel=1e-6)), k
    assert prof.enum_label("state", 4) == "Üretim (MPPT)"
    # an unimplemented SF (0x8000) makes its values None instead of wrong
    dev.regs[prof.point("x_w_sf").address] = 0x8000
    assert dev.decode(prof)["ac_power_w"] is None
    # SF in an earlier block (known) is used when the value's block does not contain it
    m160 = next(b for b in prof.blocks if b.start <= prof.point("dc1_current_a").address < b.start + b.count)
    p = prof.point("dc1_current_a")
    regs = [dev.regs[p.address]]
    assert decode_block(prof, p.address, 3, regs, {"x_mppt_dca_sf": -2})["dc1_current_a"] == pytest.approx(9.87)
    assert decode_block(prof, p.address, 3, regs)["dc1_current_a"] is None
    assert m160.group == "slow"


async def test_capabilities_from_model_123() -> None:
    dev = Device(CHAIN)
    a = dev.models[5].address
    dev.regs[a + 21] = (-2) & 0xFFFF  # WMaxLimPct_SF
    dev.put(build_profile(dev.models), {"x_manufacturer": "ACME", "x_model": "AX-30"}, {})
    prof = await discover_profile(dev.read, revert_s=300)
    assert (prof.meta.vendor, prof.meta.models) == ("ACME", ("AX-30",))
    cap = prof.capabilities[CapabilityName.SET_ACTIVE_POWER]
    dyn, perm = cap.select("dynamic"), cap.select("permanent")
    assert [(s.address - a, resolve_step_value(s.value, {"percent": 37.5})) for s in dyn.steps] == [
        (5, 300),
        (3, 3750),
        (7, 1),
    ]
    assert perm.steps[0].value == 0 and dyn.readback[0].address == a + 3
    reset = prof.capabilities[CapabilityName.RESET_ACTIVE_POWER].select()
    assert reset.steps[0].address == a + 7 and reset.steps[0].value == 0
    assert prof.capabilities[CapabilityName.REMOTE_ON_OFF].params["state"].values == {"on": 1, "off": 0}
    assert [i.equals for i in prof.identity] == [*MARKER, *CHAIN]
    # no model 123 / unimplemented SF -> read-only
    assert build_profile(Device((1, 103)).models).capabilities == {}
    assert build_profile(dev.models, limpct_sf=-0x8000).capabilities == {}


async def test_float_model_and_validation() -> None:
    dev = Device((1, 113, 160), lengths={1: 66, 113: 60, 160: 8 + 20})
    prof = build_profile(dev.models)
    assert prof.point("ac_power_w").type == "f32" and prof.point("ac_power_w").scale_sf is None
    dev.put(prof, {"ac_power_w": 12_345.5, "energy_total_wh": 5e6, "dc1_voltage_v": 600}, {"x_mppt_dcv_sf": 0})
    got = dev.decode(prof)
    assert got["ac_power_w"] == pytest.approx(12_345.5) and got["dc1_voltage_v"] == 600
    assert "dc2_voltage_v" not in got
    with pytest.raises(SunSpecError, match="inverter"):
        build_profile([ModelRef(1, 40004, 66)])
    with pytest.raises(SunSpecError, match="kısa"):
        build_profile([ModelRef(103, 40004, 40)])
    with pytest.raises(ValueError, match="scale_sf"):
        Profile.model_validate(
            {
                "meta": {"id": "x", "vendor": "v"},
                "points": [{"name": "ac_power_w", "address": 0, "unit": "W", "scale_sf": "x_nope"}],
            }
        )
