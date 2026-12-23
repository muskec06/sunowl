"""Vendor-neutral device profile schema (YAML) and loader.

A profile describes how to read a device (blocks + points), how to decode
codes (enums), how to identify it, and how to perform control capabilities
(ordered write steps + read-back verification). Addresses in a profile are in
the vendor's documented space; ``transport.address_base`` converts them to
protocol (0-based) addresses.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal, cast

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from sunowl.drivers.points import check_point_name

PROFILES_DIR = Path(__file__).resolve().parent / "profiles"
MAX_BLOCK_REGS = 125


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PointType(StrEnum):
    U16 = "u16"
    I16 = "i16"
    U32 = "u32"
    I32 = "i32"
    F32 = "f32"
    U64 = "u64"  # four registers, ABCD or CDAB (word order reversed)
    ASCII = "ascii"


class WordOrder(StrEnum):
    ABCD = "ABCD"  # big-endian, high word first
    CDAB = "CDAB"  # low word first (word swap)
    BADC = "BADC"  # byte swap within words
    DCBA = "DCBA"  # little-endian


class Group(StrEnum):
    FAST = "fast"
    SLOW = "slow"
    STATIC = "static"
    OPTIONAL = "optional"


class CapabilityName(StrEnum):
    SET_ACTIVE_POWER = "set_active_power"
    RESET_ACTIVE_POWER = "reset_active_power"
    REMOTE_ON_OFF = "remote_on_off"
    RESET_ALARMS = "reset_alarms"
    HEARTBEAT = "heartbeat"
    SET_REACTIVE_POWER = "set_reactive_power"  # fixed Q, % of nominal (ek/04b)
    SET_POWER_FACTOR = "set_power_factor"  # fixed cos phi
    RESET_REACTIVE_POWER = "reset_reactive_power"  # back to cos phi = 1 / Q = 0


ReadFc = Literal[3, 4]
WriteFc = Literal[6, 16]
Addr = Annotated[int, Field(ge=0, le=65535)]


DeviceKind = Literal["inverter", "meter", "weather"]


class Meta(_M):
    id: str = Field(pattern=r"^[a-z0-9_]+$")
    kind: DeviceKind = "inverter"
    vendor: str
    models: tuple[str, ...] = ()
    description: str = ""
    doc: str = ""


class Transport(_M):
    address_base: Literal[0, 1] = 0
    default_fc: ReadFc = 3
    default_word_order: WordOrder = WordOrder.ABCD
    min_interval_ms: int = Field(default=0, ge=0, le=5000, description="shortest pause between requests on the line")
    broadcast_write: bool = Field(default=False, description="FC06/FC16 to unit 0 is applied by every device")


def line_interval_s(profiles: Mapping[str, Profile], names: Iterable[str]) -> float:
    """Pause the slowest device of an RS-485 line needs between two requests."""
    return max((profiles[n].transport.min_interval_ms for n in names if n in profiles), default=0) / 1000


class Block(_M):
    name: str
    fc: ReadFc | None = None
    start: Addr
    count: int = Field(ge=1, le=MAX_BLOCK_REGS)
    group: Group = Group.FAST
    requires: dict[str, int] = Field(
        default_factory=dict[str, int], description="read only when these points last read these values"
    )

    @property
    def end(self) -> int:
        return self.start + self.count


class Point(_M):
    name: str
    address: Addr
    type: PointType = PointType.U16
    fc: ReadFc | None = None
    count: int | None = Field(default=None, ge=1, le=64, description="registers, ascii only")
    word_order: WordOrder | None = None
    terms: int = Field(default=1, ge=1, le=4, description="sum of this many consecutive values (e.g. L1 + L2 + L3)")
    scale: float = 1.0
    offset: float = 0.0
    unit: str = ""
    nan_values: tuple[int, ...] = ()
    raw_map: dict[int, int] = Field(default_factory=dict[int, int], description="special raw value -> its meaning")
    enum: str | None = None
    scale_sf: str | None = Field(
        default=None, description="i16 point holding a power-of-ten exponent (SunSpec SF): value *= 10**sf"
    )

    sf_step: int = Field(default=1, ge=1, le=6, description="exponent per unit of scale_sf (3: 0 = kilo, 1 = mega)")

    @model_validator(mode="after")
    def _check(self) -> Point:
        if self.type is PointType.ASCII and self.count is None:
            raise ValueError(f"{self.name}: ascii nokta için count gerekli")
        if self.type is not PointType.ASCII and self.count is not None:
            raise ValueError(f"{self.name}: count yalnızca ascii için")
        if self.terms > 1 and (self.type is PointType.ASCII or self.enum is not None):
            raise ValueError(f"{self.name}: terms yalnızca sayısal nokta için")
        return self

    @property
    def size(self) -> int:
        """Registers the point covers."""
        return self.width * self.terms

    @property
    def width(self) -> int:
        """Registers of one value."""
        if self.type is PointType.ASCII:
            assert self.count is not None
            return self.count
        if self.type is PointType.U64:
            return 4
        return 2 if self.type in (PointType.U32, PointType.I32, PointType.F32) else 1


class Identity(_M):
    """Device is compatible only if the register at ``address`` equals ``equals``."""

    address: Addr
    fc: ReadFc | None = None
    equals: int


class Param(_M):
    """Capability parameter: numeric range or a symbolic value map."""

    min: float | None = None
    max: float | None = None
    values: dict[str, int] | None = None

    @model_validator(mode="after")
    def _check(self) -> Param:
        if self.values is None and (self.min is None or self.max is None):
            raise ValueError("param: ya min/max ya da values gerekli")
        return self


# A step value is a literal int or "$param" (optionally "$param*k").
StepValue = int | Annotated[str, Field(pattern=r"^\$[a-z_]+(\*\d+(\.\d+)?)?$")]


# Register encoding of a step value: u16 (default), i16 (two's complement) or f32 (two registers, profile word order).
StepType = Literal["u16", "i16", "f32"]


class WriteStep(_M):
    address: Addr
    value: StepValue
    fc: WriteFc = 6
    type: StepType = "u16"
    if_differs: bool = Field(default=False, description="read first; written only when the value changes (flash)")


class Readback(_M):
    address: Addr
    fc: ReadFc = 3
    expect: StepValue
    tolerance: float = Field(default=0, ge=0)
    type: StepType = "u16"


class Variant(_M):
    """One way to perform a capability (e.g. dynamic vs permanent, new vs legacy API)."""

    mode: Literal["dynamic", "permanent"] | None = None
    legacy: bool = False
    steps: tuple[WriteStep, ...] = ()
    readback: tuple[Readback, ...] = ()
    read: Addr | None = Field(default=None, description="read-only capability (e.g. heartbeat) register")
    read_fc: ReadFc = 3


class Capability(_M):
    params: dict[str, Param] = {}
    variants: tuple[Variant, ...] = Field(min_length=1)

    def select(self, mode: str | None = None, legacy: bool = False) -> Variant:
        for v in self.variants:
            if v.legacy == legacy and (mode is None or v.mode is None or v.mode == mode):
                return v
        raise KeyError(f"uygun varyant yok (mode={mode}, legacy={legacy})")


Condition = Literal["running", "idle", "remote_off", "fault"]


class SimControl(_M):
    """Simulator control semantics: which holding register plays which role (profile addresses)."""

    unit: int | None = None  # 0 = permille, 1 = percent
    mode: int | None = None  # 0 = dynamic, 1 = permanent
    dynamic_power: int | None = None
    permanent_power: int | None = None
    reset_power: int | None = None
    ramp: int | None = None  # full-scale ramp time = value * ramp_step_s
    ramp_step_s: float = 4.0
    dynamic_timeout_min: int | None = None
    remote_off: int | None = None  # 1 = off
    alarm_reset: int | None = None
    legacy_dynamic_power: int | None = None
    legacy_permanent_power: int | None = None
    legacy_reset_power: int | None = None
    # reactive (ek/04b): mode 0 = PF fixed, 1 = Q fixed; Q % is i16, PF is f32 (signs: negative = capacitive)
    reactive_mode: int | None = None
    permanent_q_pct: int | None = None
    permanent_pf: int | None = None
    reset_reactive: int | None = None
    # SunSpec model 123 style: limit register (scaled by limit_sf), enable flag, revert timeout (s), connect
    limit_pct: int | None = None
    limit_sf: int | None = None
    limit_enable: int | None = None
    revert_s: int | None = None
    connect: int | None = None  # 0 = disconnected (remote off), 1 = connected
    limit_scale: float = 1.0  # limit register unit in percent (e.g. 0.1 for a 0.1 % register)
    limit_enable_value: int = 1  # value of limit_enable that turns the limit on (anything else: off)
    connect_on: int = 1
    connect_off: int = 0


class SimHints(_M):
    """Simulator hints: point values per operating condition and holding-register defaults."""

    states: dict[Condition, dict[str, int]] = {}
    holding_defaults: dict[int, int] = {}
    control: SimControl = SimControl()
    strings_always: bool = False  # strings measured by the inverter itself (no optional board)


Severity = Literal["info", "warning", "critical"]

_RANGE = re.compile(r"^(\d+|0x[0-9A-Fa-f]+)-(\d+|0x[0-9A-Fa-f]+)$")


def _codes(key: object) -> list[int] | None:
    """Codes of a "548-563" range key; None for anything else."""
    m = _RANGE.match(key) if isinstance(key, str) else None
    return list(range(int(m[1], 0), int(m[2], 0) + 1)) if m else None


def _expand_table(table: object) -> object:
    """Enum table with range keys: ``"548-563": "String {1}"`` numbers the texts from 1."""
    if not isinstance(table, dict):
        return table
    out: dict[object, object] = {}
    for key, text in cast("dict[object, object]", table).items():
        codes = _codes(key)
        if codes is None:
            out[key] = text
            continue
        for i, code in enumerate(codes):
            out[code] = re.sub(r"\{(\d+)\}", lambda m, i=i: str(int(m[1]) + i), str(text))
    return out


def _expand_codes(codes: object) -> object:
    if not isinstance(codes, list | tuple):
        return codes
    return [c for x in cast("list[object]", codes) for c in (_codes(x) or [x])]


class Alarms(_M):
    """How the device reports its own alarms (Faz 5). Codes not listed default to ``default_severity``."""

    point: str | None = None  # enum point with the current alarm code
    normal: tuple[int, ...] = (0,)  # "no alarm"
    night: tuple[int, ...] = ()  # expected when there is no sun (never raised)
    default_severity: Severity = "critical"
    warning: tuple[int, ...] = ()
    info: tuple[int, ...] = ()
    warning_point: str | None = None  # second enum point: warning codes (0 = none), always severity warning
    state_point: str | None = None  # operating state point
    fault_states: tuple[int, ...] = ()  # states that are a fault on their own
    valid_states: tuple[int, ...] = ()  # ``point`` holds the last code otherwise: read as normal[0] (same block)
    bits: dict[
        str, tuple[int, ...]
    ] = {}  # bit field point -> code of bit 0, 1, ... (texts: its enum or that of ``point``)

    @field_validator("normal", "night", "warning", "info", mode="before")
    @classmethod
    def _ranges(cls, v: object) -> object:
        return _expand_codes(v)

    def active_bits(self, values: Mapping[str, object]) -> list[tuple[str, int]]:
        """(bit field point, alarm code) of every bit that is set."""
        out: list[tuple[str, int]] = []
        for name, codes in self.bits.items():
            v = values.get(name)
            if isinstance(v, int):
                out += [(name, c) for i, c in enumerate(codes) if v >> i & 1]
        return out

    def severity(self, code: int) -> Severity:
        if code in self.info:
            return "info"
        return "warning" if code in self.warning else self.default_severity


class Strings(_M):
    """String monitoring (Faz 7/03): per-string current points (name = MPPT digit + letter, e.g. "1A") and
    board status words whose non-zero value is a fault."""

    currents: dict[str, str] = {}
    status_points: tuple[str, ...] = ()

    def mppt(self, string: str) -> str:
        """MPPT of a string name: its leading digits ("10B" -> "10")."""
        m = re.match(r"\d+", string)
        return m.group() if m else string[:1]

    def mppts(self) -> list[str]:
        return sorted({self.mppt(s) for s in self.currents}, key=int)


class Profile(_M):
    meta: Meta
    transport: Transport = Transport()
    identity: tuple[Identity, ...] = ()
    blocks: tuple[Block, ...] = ()
    points: tuple[Point, ...] = ()
    enums: dict[str, dict[int, str]] = {}
    enum_text: dict[str, dict[str, dict[int, str]]] = {}  # language -> enum -> translated texts (may be partial)
    capabilities: dict[CapabilityName, Capability] = {}
    alarms: Alarms = Alarms()
    strings: Strings = Strings()
    sim: SimHints = SimHints()

    @field_validator("enums", mode="before")
    @classmethod
    def _enum_ranges(cls, v: object) -> object:
        return {k: _expand_table(t) for k, t in cast("dict[str, object]", v).items()} if isinstance(v, dict) else v

    @field_validator("enum_text", mode="before")
    @classmethod
    def _enum_text_ranges(cls, v: object) -> object:
        if not isinstance(v, dict):
            return v
        langs = cast("dict[str, dict[str, object]]", v)
        return {lang: {k: _expand_table(t) for k, t in tables.items()} for lang, tables in langs.items()}

    def fc_of(self, item: Block | Point | Identity) -> int:
        return item.fc if item.fc is not None else self.transport.default_fc

    def word_order_of(self, p: Point) -> WordOrder:
        return p.word_order or self.transport.default_word_order

    def protocol_address(self, address: int) -> int:
        return address - self.transport.address_base

    def point(self, name: str) -> Point:
        for p in self.points:
            if p.name == name:
                return p
        raise KeyError(name)

    def points_in(self, block: Block) -> list[Point]:
        fc = self.fc_of(block)
        return [
            p
            for p in self.points
            if self.fc_of(p) == fc and block.start <= p.address and p.address + p.size <= block.end
        ]

    def enum_table(self, enum: str, lang: str | None = None) -> dict[int, str]:
        """Code -> text; codes without a translation keep the vendor's text."""
        return {**self.enums[enum], **self.enum_text.get(lang or "", {}).get(enum, {})}

    def enum_label(self, point_name: str, value: int | None, lang: str | None = None) -> str | None:
        p = self.point(point_name)
        if p.enum is None or value is None:
            return None
        return self.enum_table(p.enum, lang).get(value, f"bilinmeyen ({value})")

    @model_validator(mode="after")
    def _check(self) -> Profile:
        errors: list[str] = []
        names = [p.name for p in self.points]
        errors += [f"tekrar eden nokta: {n}" for n in sorted({n for n in names if names.count(n) > 1})]
        for ap in (self.alarms.point, self.alarms.warning_point, self.alarms.state_point, *self.alarms.bits):
            if ap is not None and ap not in names:
                errors.append(f"alarms: bilinmeyen nokta {ap}")
        for sp in [*self.strings.currents.values(), *self.strings.status_points]:
            if sp not in names:
                errors.append(f"strings: bilinmeyen nokta {sp}")
        for b in self.blocks:
            errors += [f"{b.name}: requires bilinmeyen nokta {r}" for r in b.requires if r not in names]
        for lang, tables in self.enum_text.items():
            for name, table in tables.items():
                if extra := sorted(set(table) - set(self.enums.get(name, {}))):
                    errors.append(f"enum_text.{lang}.{name}: enums'ta olmayan kod {extra}")
        for p in self.points:
            if (msg := check_point_name(p.name, p.unit)) is not None:
                errors.append(msg)
            if p.scale_sf is not None and (p.scale_sf not in names or self.point(p.scale_sf).type is not PointType.I16):
                errors.append(f"{p.name}: scale_sf i16 bir nokta olmalı ({p.scale_sf})")
            if p.enum is not None and p.enum not in self.enums:
                errors.append(f"{p.name}: bilinmeyen enum {p.enum}")
            if self.fc_of(p) == 4 and not any(
                self.fc_of(b) == 4 and b.start <= p.address and p.address + p.size <= b.end for b in self.blocks
            ):
                errors.append(f"{p.name}: hiçbir okuma bloğunda değil")
        for name, cap in self.capabilities.items():
            for v in cap.variants:
                for val in [s.value for s in v.steps] + [r.expect for r in v.readback]:
                    if isinstance(val, str) and val[1:].split("*")[0] not in cap.params:
                        errors.append(f"{name}: tanımsız parametre {val}")
        if errors:
            raise ValueError("; ".join(errors))
        return self


class ProfileError(ValueError):
    pass


def load_profile(path: str | Path) -> Profile:
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
        prof = Profile.model_validate(data)
    except (OSError, yaml.YAMLError) as e:
        raise ProfileError(f"{p.name}: {e}") from None
    except ValidationError as e:
        msgs = [
            f"{'.'.join(str(x) for x in err['loc'])}: {err['msg'].removeprefix('Value error, ')}" for err in e.errors()
        ]
        raise ProfileError(f"{p.name}: " + "\n".join(msgs)) from None
    if prof.meta.id != p.stem:
        raise ProfileError(f"{p.name}: meta.id ({prof.meta.id}) dosya adıyla aynı olmalı")
    return prof


def load_profiles(directory: Path = PROFILES_DIR) -> dict[str, Profile]:
    return {p.stem: load_profile(p) for p in sorted(directory.glob("*.yaml"))}
