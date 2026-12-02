"""SunSpec Modbus: model-chain discovery and profile generation (Faz 8/01a).

A SunSpec device starts with the marker 'SunS' (0x5375 0x6E53) at 40000 (alternatives 0, 50000), followed by
models: ``[id, length, <length registers>]`` until id 0xFFFF. Every read uses FC03 and protocol addresses.
Values are integers with a separate power-of-ten scale-factor register (``*_SF``, i16, 0x8000 = not
implemented); the codec applies them through ``Point.scale_sf`` on every read, so a device that changes an SF
is still decoded correctly. Float models (111-113) need no SF.

Model offsets follow the SunSpec Information Model reference (models 1, 101-103, 111-113, 120-123, 160);
verify against the real device's map in the pilot (Faz 10). Model 124 (storage) and the 700 series are
discovered but not mapped.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

import yaml

from sunowl.drivers.profile import (
    MAX_BLOCK_REGS,
    Alarms,
    Block,
    Capability,
    CapabilityName,
    Group,
    Identity,
    Meta,
    Param,
    Point,
    PointType,
    Profile,
    Readback,
    SimControl,
    SimHints,
    Transport,
    Variant,
    WriteStep,
)

MARKER = (0x5375, 0x6E53)  # "SunS"
BASES = (40000, 0, 50000)
END_ID = 0xFFFF
MAX_MODELS = 64
SF_NONE = -0x8000  # i16 "not implemented"
DEFAULT_REVERT_S = 600  # dynamic limit falls back to 100 % if not refreshed (D-007 keepalive)

ReadFn = Callable[[int, int], Awaitable[Sequence[int]]]  # (protocol address, count) -> registers, FC03

U16, I16, U32, F32, ASCII = PointType.U16, PointType.I16, PointType.U32, PointType.F32, PointType.ASCII
_NAN = {U16: (0xFFFF,), I16: (SF_NONE,)}

STATES = {1: "Kapalı", 2: "Uyku", 3: "Başlıyor", 4: "Üretim (MPPT)", 5: "Kısıtlı", 6: "Kapanıyor", 7: "Arıza",
          8: "Bekleme"}  # fmt: skip
FAULT_STATE = 7


class SunSpecError(Exception):
    pass


@dataclass(frozen=True)
class ModelRef:
    id: int
    address: int  # protocol address of the model's first data register (after id and length)
    length: int


@dataclass(frozen=True)
class P:
    """A point at ``off`` registers into the model's data."""

    off: int
    name: str
    type: PointType = U16
    unit: str = ""
    sf: str | None = None
    scale: float = 1.0
    count: int | None = None
    enum: str | None = None


def _sf(off: int, name: str) -> P:
    return P(off, f"x_{name}_sf", I16)


def _common() -> list[P]:  # model 1
    return [
        P(0, "x_manufacturer", ASCII, count=16),
        P(16, "x_model", ASCII, count=16),
        P(40, "x_version", ASCII, count=8),
        P(48, "serial_number", ASCII, count=16),
    ]


def _inverter_int(mid: int) -> list[P]:  # 101 (1-phase), 102 (split), 103 (3-phase)
    pts = [
        P(0, "ac_current_a", U16, "A", "x_a_sf"),
        P(1, "x_ac_current_l1_a", U16, "A", "x_a_sf"),
        _sf(4, "a"),
        P(8, "ac_voltage_v", U16, "V", "x_v_sf"),
        _sf(11, "v"),
        P(12, "ac_power_w", I16, "W", "x_w_sf"),
        _sf(13, "w"),
        P(14, "frequency_hz", U16, "Hz", "x_hz_sf"),
        _sf(15, "hz"),
        P(16, "x_apparent_power_va", I16, "VA", "x_va_sf"),
        _sf(17, "va"),
        P(18, "ac_reactive_power_var", I16, "var", "x_var_sf"),
        _sf(19, "var"),
        P(20, "cos_phi", I16, "", "x_pf_sf", scale=0.01),  # PF is in percent
        _sf(21, "pf"),
        P(22, "energy_total_wh", U32, "Wh", "x_wh_sf"),
        _sf(24, "wh"),
        P(25, "x_dc_current_a", U16, "A", "x_dca_sf"),
        _sf(26, "dca"),
        P(27, "x_dc_voltage_v", U16, "V", "x_dcv_sf"),
        _sf(28, "dcv"),
        P(29, "dc_power_w", I16, "W", "x_dcw_sf"),
        _sf(30, "dcw"),
        P(31, "temp_inverter_c", I16, "°C", "x_tmp_sf"),
        P(32, "x_temp_sink_c", I16, "°C", "x_tmp_sf"),
        _sf(35, "tmp"),
        P(36, "state", U16, enum="sunspec_state"),
        P(37, "x_state_vendor", U16),
        P(38, "x_evt1", U32),
    ]
    if mid != 101:
        pts += [P(2, "x_ac_current_l2_a", U16, "A", "x_a_sf"), P(9, "x_ac_voltage_l2_v", U16, "V", "x_v_sf")]
    if mid == 103:
        pts += [P(3, "x_ac_current_l3_a", U16, "A", "x_a_sf"), P(10, "x_ac_voltage_l3_v", U16, "V", "x_v_sf")]
    return pts


def _inverter_float(mid: int) -> list[P]:  # 111-113
    pts = [
        P(0, "ac_current_a", F32, "A"),
        P(2, "x_ac_current_l1_a", F32, "A"),
        P(14, "ac_voltage_v", F32, "V"),
        P(20, "ac_power_w", F32, "W"),
        P(22, "frequency_hz", F32, "Hz"),
        P(24, "x_apparent_power_va", F32, "VA"),
        P(26, "ac_reactive_power_var", F32, "var"),
        P(28, "cos_phi", F32, "", scale=0.01),
        P(30, "energy_total_wh", F32, "Wh"),
        P(32, "x_dc_current_a", F32, "A"),
        P(34, "x_dc_voltage_v", F32, "V"),
        P(36, "dc_power_w", F32, "W"),
        P(38, "temp_inverter_c", F32, "°C"),
        P(40, "x_temp_sink_c", F32, "°C"),
        P(46, "state", U16, enum="sunspec_state"),
        P(47, "x_state_vendor", U16),
        P(48, "x_evt1", U32),
    ]
    if mid != 111:
        pts += [P(4, "x_ac_current_l2_a", F32, "A"), P(16, "x_ac_voltage_l2_v", F32, "V")]
    if mid == 113:
        pts += [P(6, "x_ac_current_l3_a", F32, "A"), P(18, "x_ac_voltage_l3_v", F32, "V")]
    return pts


def _nameplate() -> list[P]:  # 120
    return [P(0, "x_der_type", U16), P(1, "x_rated_w", U16, "W", "x_wrtg_sf"), _sf(2, "wrtg")]


def _settings() -> list[P]:  # 121
    return [P(0, "x_wmax_w", U16, "W", "x_wmax_sf"), _sf(20, "wmax")]


def _status() -> list[P]:  # 122
    return [P(0, "x_pv_conn", U16)]


def _controls() -> list[P]:  # 123
    return [
        P(2, "x_conn", U16),
        P(3, "active_power_limit_pct", U16, "%", "x_wmaxlimpct_sf"),
        P(5, "x_wmaxlimpct_rvrttms", U16, "s"),
        P(7, "x_wmaxlim_ena", U16),
        _sf(21, "wmaxlimpct"),
    ]


MPPT_FIXED, MPPT_MODULE = 8, 20


def _mppt(length: int) -> list[P]:  # 160: fixed part + N modules
    pts = [_sf(0, "mppt_dca"), _sf(1, "mppt_dcv"), _sf(2, "mppt_dcw"), P(6, "x_mppt_count", U16)]
    for i in range((length - MPPT_FIXED) // MPPT_MODULE):
        o = MPPT_FIXED + i * MPPT_MODULE
        pts += [
            P(o + 9, f"dc{i + 1}_current_a", U16, "A", "x_mppt_dca_sf"),
            P(o + 10, f"dc{i + 1}_voltage_v", U16, "V", "x_mppt_dcv_sf"),
            P(o + 11, f"dc{i + 1}_power_w", U16, "W", "x_mppt_dcw_sf"),
        ]
    return pts


INVERTERS_INT, INVERTERS_FLOAT = (101, 102, 103), (111, 112, 113)
GROUPS: dict[int, Group] = {
    1: Group.STATIC,
    120: Group.STATIC,
    121: Group.STATIC,
    122: Group.SLOW,
    123: Group.SLOW,
    160: Group.SLOW,
    **{m: Group.FAST for m in (*INVERTERS_INT, *INVERTERS_FLOAT)},
}
MIN_LENGTH = {1: 65, 101: 50, 102: 50, 103: 50, 111: 60, 112: 60, 113: 60, 120: 26, 121: 30, 122: 44, 123: 24,
              160: MPPT_FIXED}  # fmt: skip


def model_points(m: ModelRef) -> list[P]:
    if m.id == 1:
        return _common()
    if m.id in INVERTERS_INT:
        return _inverter_int(m.id)
    if m.id in INVERTERS_FLOAT:
        return _inverter_float(m.id)
    table = {120: _nameplate, 121: _settings, 122: _status, 123: _controls}
    if m.id in table:
        return table[m.id]()
    return _mppt(m.length) if m.id == 160 else []


async def discover(read: ReadFn, bases: Sequence[int] = BASES) -> list[ModelRef]:
    """Walk the model chain; raises SunSpecError if no 'SunS' marker or the chain is broken."""
    for base in bases:
        try:
            if tuple(await read(base, 2)) != MARKER:
                continue
        except Exception:  # an illegal-address exception just means "not here"
            continue
        models: list[ModelRef] = []
        addr = base + 2
        for _ in range(MAX_MODELS):
            mid, length = (await read(addr, 2))[:2]
            if mid == END_ID:
                return models
            if length == 0 or addr + 2 + length > 0xFFFF:
                raise SunSpecError(f"bozuk model zinciri: {addr}'de model {mid}, uzunluk {length}")
            models.append(ModelRef(mid, addr + 2, length))
            addr += 2 + length
        raise SunSpecError(f"{MAX_MODELS} modelden uzun zincir")
    raise SunSpecError("SunSpec işareti (SunS) bulunamadı")


@dataclass
class _Builder:
    points: list[Point] = field(default_factory=list[Point])
    names: set[str] = field(default_factory=set[str])

    def add(self, m: ModelRef, p: P) -> None:
        if p.name in self.names or p.off + (p.count or (2 if p.type in (U32, F32) else 1)) > m.length:
            return
        self.names.add(p.name)
        self.points.append(
            Point(
                name=p.name,
                address=m.address + p.off,
                type=p.type,
                count=p.count,
                unit=p.unit,
                scale=p.scale,
                scale_sf=p.sf,
                nan_values=_NAN.get(p.type, ()),
                enum=p.enum,
            )
        )


def _blocks(models: Sequence[ModelRef]) -> list[Block]:
    """One block per mapped model (split at MAX_BLOCK_REGS); neighbours of the same group are merged."""
    blocks: list[Block] = []
    for m in models:
        group = GROUPS.get(m.id)
        if group is None:
            continue
        start, end = m.address, m.address + m.length
        if blocks and blocks[-1].group is group and end - blocks[-1].start <= MAX_BLOCK_REGS:
            prev = blocks.pop()
            blocks.append(Block(name=f"{prev.name}_{m.id}", start=prev.start, count=end - prev.start, group=group))
            continue
        part = 0
        while start < end:
            n = min(MAX_BLOCK_REGS, end - start)
            name = f"m{m.id}" + (f"_{part}" if part else "")
            blocks.append(Block(name=name, start=start, count=n, group=group))
            start, part = start + n, part + 1
    return blocks


def _capabilities(m123: ModelRef, limpct_sf: int, revert_s: int) -> dict[CapabilityName, Capability]:
    """Model 123: WMaxLimPct (percent of WMax, scaled by WMaxLimPct_SF), RvrtTms, WMaxLim_Ena; Conn."""
    a = m123.address
    k = 10.0 ** (-limpct_sf)
    pct = "$percent" if k == 1 else f"$percent*{k:g}"

    def limit(revert: int) -> tuple[tuple[WriteStep, ...], tuple[Readback, ...]]:
        steps = (WriteStep(address=a + 5, value=revert), WriteStep(address=a + 3, value=pct),
                 WriteStep(address=a + 7, value=1))  # fmt: skip
        return steps, (Readback(address=a + 3, expect=pct, tolerance=1), Readback(address=a + 7, expect=1))

    dyn, perm = limit(revert_s), limit(0)
    return {
        CapabilityName.SET_ACTIVE_POWER: Capability(
            params={"percent": Param(min=0, max=100)},
            variants=(
                Variant(mode="dynamic", steps=dyn[0], readback=dyn[1]),
                Variant(mode="permanent", steps=perm[0], readback=perm[1]),
            ),
        ),
        CapabilityName.RESET_ACTIVE_POWER: Capability(
            variants=(
                Variant(steps=(WriteStep(address=a + 7, value=0),), readback=(Readback(address=a + 7, expect=0),)),
            )
        ),
        CapabilityName.REMOTE_ON_OFF: Capability(
            params={"state": Param(values={"on": 1, "off": 0})},
            variants=(
                Variant(
                    steps=(WriteStep(address=a + 2, value="$state"),),
                    readback=(Readback(address=a + 2, expect="$state"),),
                ),
            ),
        ),
    }


def build_profile(
    models: Sequence[ModelRef],
    *,
    base: int = BASES[0],
    limpct_sf: int | None = None,
    revert_s: int = DEFAULT_REVERT_S,
    vendor: str = "SunSpec",
    model_name: str = "",
    profile_id: str | None = None,
) -> Profile:
    """Profile for a discovered chain. ``limpct_sf`` (WMaxLimPct_SF read at discovery) is needed for control:
    without it, or with an unimplemented SF, no power capabilities are offered (read-only device)."""
    if not any(m.id in (*INVERTERS_INT, *INVERTERS_FLOAT) for m in models):
        raise SunSpecError("inverter modeli (101-103 / 111-113) yok")
    for m in models:
        if m.id in MIN_LENGTH and m.length < MIN_LENGTH[m.id]:
            raise SunSpecError(f"model {m.id} kısa: {m.length} < {MIN_LENGTH[m.id]}")
    b = _Builder()
    inverter_seen = False
    for m in models:
        if m.id in (*INVERTERS_INT, *INVERTERS_FLOAT):
            if inverter_seen:  # some devices expose both int and float maps: use the first
                continue
            inverter_seen = True
        for p in model_points(m):
            b.add(m, p)
    ids = [m.id for m in models]
    m123 = next((m for m in models if m.id == 123), None)
    caps = (
        _capabilities(m123, limpct_sf, revert_s)
        if m123 is not None and limpct_sf is not None and limpct_sf != SF_NONE
        else {}
    )
    identity = [Identity(address=base, equals=MARKER[0]), Identity(address=base + 1, equals=MARKER[1])]
    identity += [Identity(address=m.address - 2, equals=m.id) for m in models]
    return Profile(
        meta=Meta(
            id=profile_id or "sunspec_" + "_".join(str(i) for i in ids),
            vendor=vendor,
            models=(model_name,) if model_name else (),
            description="SunSpec, keşiften üretildi: modeller " + ", ".join(str(i) for i in ids),
        ),
        transport=Transport(address_base=0, default_fc=3),
        identity=tuple(identity),
        blocks=tuple(_blocks(models)),
        points=tuple(b.points),
        enums={"sunspec_state": STATES},
        capabilities=caps,
        alarms=Alarms(state_point="state", fault_states=(FAULT_STATE,)),
    )


def _ascii(regs: Sequence[int]) -> str:
    return b"".join(r.to_bytes(2, "big") for r in regs).replace(b"\x00", b"").decode("ascii", "replace").strip()


async def discover_profile(read: ReadFn, revert_s: int = DEFAULT_REVERT_S, bases: Sequence[int] = BASES) -> Profile:
    """Discover the chain, read the identification strings and WMaxLimPct_SF, build the profile."""
    models = await discover(read, bases)
    base = models[0].address - 4 if models else bases[0]
    vendor, model_name = "SunSpec", ""
    common = next((m for m in models if m.id == 1), None)
    if common is not None and common.length >= 32:
        regs = await read(common.address, 32)
        vendor, model_name = _ascii(regs[:16]) or vendor, _ascii(regs[16:32])
    limpct_sf: int | None = None
    m123 = next((m for m in models if m.id == 123), None)
    if m123 is not None and m123.length >= MIN_LENGTH[123]:
        raw = (await read(m123.address + 21, 1))[0]
        limpct_sf = raw - 0x10000 if raw & 0x8000 else raw
    return build_profile(models, base=base, limpct_sf=limpct_sf, revert_s=revert_s, vendor=vendor,
                         model_name=model_name)  # fmt: skip


def profile_yaml(profile: Profile, header: str = "") -> str:
    """YAML text that ``load_profile`` reads back to an equal profile (defaults omitted)."""
    data: Any = profile.model_dump(mode="json", exclude_defaults=True)
    body = str(yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=120))  # pyright: ignore[reportUnknownMemberType]
    return "".join(f"# {line}\n" for line in header.splitlines()) + body


# Simulator reference device: a three-phase integer-model inverter with two MPPTs (Faz 8/01b).
SIM_CHAIN: tuple[tuple[int, int], ...] = ((1, 66), (103, 50), (120, 26), (121, 30), (122, 44), (123, 24),
                                          (160, MPPT_FIXED + 2 * MPPT_MODULE))  # fmt: skip
SIM_SF = {"x_a_sf": -2, "x_v_sf": -1, "x_w_sf": 1, "x_hz_sf": -2, "x_va_sf": 1, "x_var_sf": 1, "x_pf_sf": -1,
          "x_wh_sf": 0, "x_dca_sf": -2, "x_dcv_sf": -1, "x_dcw_sf": 1, "x_tmp_sf": -1, "x_wrtg_sf": 1,
          "x_wmax_sf": 1, "x_wmaxlimpct_sf": -2, "x_mppt_dca_sf": -2, "x_mppt_dcv_sf": -1,
          "x_mppt_dcw_sf": 0}  # fmt: skip
SIM_ID = "sunspec_sim"


def sim_chain(base: int = BASES[0]) -> list[ModelRef]:
    out: list[ModelRef] = []
    a = base + 2
    for mid, n in SIM_CHAIN:
        out.append(ModelRef(mid, a + 2, n))
        a += 2 + n
    return out


def sim_profile() -> Profile:
    """The profile discovery produces for the simulated device, plus simulator hints (chain registers, SFs)."""
    models = sim_chain()
    prof = build_profile(models, limpct_sf=SIM_SF["x_wmaxlimpct_sf"], vendor="SunOwl", model_name="SIM-SUNSPEC-3P",
                         profile_id=SIM_ID)  # fmt: skip
    defaults = {m.address - 1: m.length for m in models}
    end = models[-1].address + models[-1].length
    defaults |= {end: END_ID, end + 1: 0}
    defaults |= {prof.point(k).address: v & 0xFFFF for k, v in SIM_SF.items()}
    m123 = next(m.address for m in models if m.id == 123)
    defaults |= {m123 + 2: 1, m123 + 3: 10_000, m123 + 7: 0}  # connected, 100.00 %, limit disabled
    hints = SimHints(
        states={
            "running": {"state": 4},
            "idle": {"state": 2},
            "remote_off": {"state": 8},
            "fault": {"state": FAULT_STATE},
        },
        holding_defaults=dict(sorted(defaults.items())),
        control=SimControl(
            limit_pct=m123 + 3, limit_sf=m123 + 21, limit_enable=m123 + 7, revert_s=m123 + 5, connect=m123 + 2
        ),
    )
    meta = prof.meta.model_copy(update={"description": "SunSpec simülatör cihazı (keşif çıktısı + sim ipuçları)"})
    return prof.model_copy(update={"sim": hints, "meta": meta})
