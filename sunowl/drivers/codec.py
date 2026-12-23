"""Register <-> value codec driven by profile points.

Decoded values are SI: ``raw * scale * 10**sf + offset`` (``sf`` only for points with ``scale_sf``). Unsupported markers
(per-point ``nan_values``, all-0xFFFF 32-bit words, float NaN/inf) decode to None.
"""

from __future__ import annotations

import math
import struct
from collections.abc import Mapping, Sequence

from sunowl.drivers.profile import Point, PointType, Profile, WordOrder

Value = float | int | str | None

_FMT = {PointType.U32: ">I", PointType.I32: ">i", PointType.F32: ">f"}


def _regs_to_bytes(regs: Sequence[int], order: WordOrder) -> bytes:
    """Reorder two 16-bit registers into big-endian ABCD bytes."""
    hi, lo = regs[0], regs[1]
    if order in (WordOrder.CDAB, WordOrder.DCBA):
        hi, lo = lo, hi
    raw = hi.to_bytes(2, "big") + lo.to_bytes(2, "big")
    if order in (WordOrder.BADC, WordOrder.DCBA):
        raw = bytes([raw[1], raw[0], raw[3], raw[2]])
    return raw


def _bytes_to_regs(raw: bytes, order: WordOrder) -> list[int]:
    if order in (WordOrder.BADC, WordOrder.DCBA):
        raw = bytes([raw[1], raw[0], raw[3], raw[2]])
    hi, lo = int.from_bytes(raw[0:2], "big"), int.from_bytes(raw[2:4], "big")
    return [lo, hi] if order in (WordOrder.CDAB, WordOrder.DCBA) else [hi, lo]


def _dwords(regs: Sequence[int], order: WordOrder) -> tuple[Sequence[int], Sequence[int]]:
    """High and low 32-bit halves of a 64-bit value (low half first when the words are swapped)."""
    swapped = order in (WordOrder.CDAB, WordOrder.DCBA)
    return (regs[2:4], regs[0:2]) if swapped else (regs[0:2], regs[2:4])


def decode_raw(point: Point, regs: Sequence[int], order: WordOrder) -> float | int | str | None:
    """Decode registers to the raw (unscaled) value; None for unsupported markers."""
    if len(regs) != point.width:
        raise ValueError(f"{point.name}: {point.width} register beklenir, {len(regs)} geldi")
    if any(not 0 <= r <= 0xFFFF for r in regs):
        raise ValueError(f"{point.name}: register aralık dışı")
    t = point.type
    if t is PointType.ASCII:
        text = b"".join(r.to_bytes(2, "big") for r in regs)
        return text.replace(b"\x00", b"").decode("ascii", errors="replace").strip()
    if t is PointType.U16:
        raw: float | int = regs[0]
    elif t is PointType.I16:
        raw = regs[0] - 0x10000 if regs[0] & 0x8000 else regs[0]
    elif t is PointType.U64:
        if all(r == 0xFFFF for r in regs):
            return None
        raw = int.from_bytes(b"".join(_regs_to_bytes(w, order) for w in _dwords(regs, order)), "big")
    else:
        if regs[0] == 0xFFFF and regs[1] == 0xFFFF:
            return None
        (raw,) = struct.unpack(_FMT[t], _regs_to_bytes(regs, order))
        if isinstance(raw, float) and not math.isfinite(raw):
            return None
    if isinstance(raw, int) and raw in point.nan_values:
        return None
    if isinstance(raw, int) and raw in point.raw_map:
        return point.raw_map[raw]
    return raw


def decode_point(point: Point, regs: Sequence[int], order: WordOrder) -> Value:
    if len(regs) != point.size:
        raise ValueError(f"{point.name}: {point.size} register beklenir, {len(regs)} geldi")
    raw = decode_raw(point, regs[: point.width], order)
    for i in range(point.width, point.size, point.width):
        term = decode_raw(point, regs[i : i + point.width], order)
        if not isinstance(raw, int | float) or not isinstance(term, int | float):
            return None  # a partial sum would look like a real, lower value
        raw += term
    if raw is None or isinstance(raw, str):
        return raw
    if point.scale == 1.0 and point.offset == 0.0:
        return raw
    return raw * point.scale + point.offset


def apply_sf(value: Value, sf: Value, step: int = 1) -> Value:
    """Scale by a SunSpec-style power-of-ten exponent; a missing/unimplemented exponent gives None."""
    if value is None or isinstance(value, str):
        return value
    if not isinstance(sf, int) or not -10 <= sf * step <= 10:
        return None
    sf *= step
    return value * 10.0**sf if sf < 0 else value * 10**sf


def encode_point(point: Point, value: Value, order: WordOrder, sf: int = 0) -> list[int]:
    """Inverse of decode_point (used by the simulator and tests). None -> 0xFFFF marker.

    ``sf`` is the exponent the device reports in ``point.scale_sf`` (ignored for points without one).
    """
    if sf and point.scale_sf is not None and isinstance(value, int | float):
        value = value / 10.0 ** (sf * point.sf_step)
    if point.terms > 1:
        return _encode_one(point, value / point.terms if isinstance(value, int | float) else value, order) * point.terms
    return _encode_one(point, value, order)


def _encode_one(point: Point, value: Value, order: WordOrder) -> list[int]:
    t = point.type
    if t is PointType.ASCII:
        assert point.count is not None
        raw_text = str(value or "").encode("ascii")[: point.count * 2].ljust(point.count * 2, b"\x00")
        return [int.from_bytes(raw_text[i : i + 2], "big") for i in range(0, len(raw_text), 2)]
    if value is None:
        if point.nan_values:
            return [point.nan_values[0] & 0xFFFF] * point.width
        return [0xFFFF] * point.width
    if isinstance(value, str):
        raise TypeError(f"{point.name}: sayısal değer beklenir")
    raw = (value - point.offset) / point.scale
    if t is PointType.F32:
        return _bytes_to_regs(struct.pack(">f", raw), order)
    n = round(raw)
    if t is PointType.U16:
        if not 0 <= n <= 0xFFFF:
            raise ValueError(f"{point.name}: u16 aralık dışı {n}")
        return [n]
    if t is PointType.I16:
        if not -0x8000 <= n <= 0x7FFF:
            raise ValueError(f"{point.name}: i16 aralık dışı {n}")
        return [n & 0xFFFF]
    if t is PointType.U64:
        b = n.to_bytes(8, "big")
        halves = [_bytes_to_regs(b[:4], order), _bytes_to_regs(b[4:], order)]
        if order in (WordOrder.CDAB, WordOrder.DCBA):
            halves.reverse()
        return halves[0] + halves[1]
    return _bytes_to_regs(struct.pack(_FMT[t], n), order)


def decode_block(
    profile: Profile, block_start: int, fc: int, regs: Sequence[int], known: Mapping[str, Value] | None = None
) -> dict[str, Value]:
    """Decode all profile points of ``fc`` fully inside ``regs`` read from ``block_start``.

    Scale-factor points are taken from the same block first, then from ``known`` (earlier reads).
    """
    out: dict[str, Value] = {}
    end = block_start + len(regs)
    for p in profile.points:
        if profile.fc_of(p) != fc or p.address < block_start or p.address + p.size > end:
            continue
        i = p.address - block_start
        out[p.name] = decode_point(p, regs[i : i + p.size], profile.word_order_of(p))
    for p in profile.points:
        if p.scale_sf is not None and p.name in out:
            sf = out[p.scale_sf] if p.scale_sf in out else (known or {}).get(p.scale_sf)
            out[p.name] = apply_sf(out[p.name], sf, p.sf_step)
    a = profile.alarms
    if a.valid_states and a.point in out and a.state_point in out and out[a.state_point] not in a.valid_states:
        out[a.point] = a.normal[0]  # the register still holds the previous fault
    return out


def resolve_step_value(value: int | str, params: dict[str, float | int]) -> int:
    """Resolve a capability step value: literal int, "$name" or "$name*k"."""
    if isinstance(value, int):
        return value
    name, _, factor = value[1:].partition("*")
    if name not in params:
        raise KeyError(f"parametre eksik: {name}")
    return round(params[name] * (float(factor) if factor else 1.0))


def resolve_step_number(value: int | str, params: dict[str, float | int]) -> float:
    """Like resolve_step_value without rounding (f32 steps such as a power factor)."""
    if isinstance(value, int):
        return float(value)
    name, _, factor = value[1:].partition("*")
    if name not in params:
        raise KeyError(f"parametre eksik: {name}")
    return float(params[name]) * (float(factor) if factor else 1.0)


def step_size(kind: str) -> int:
    return 2 if kind == "f32" else 1


def encode_step(value: float, kind: str, order: WordOrder) -> list[int]:
    """Registers for a capability step value of type u16 / i16 / f32."""
    if kind == "f32":
        return _bytes_to_regs(struct.pack(">f", value), order)
    n = round(value)
    if kind == "i16":
        if not -0x8000 <= n <= 0x7FFF:
            raise ValueError(f"i16 aralık dışı {n}")
        return [n & 0xFFFF]
    if not 0 <= n <= 0xFFFF:
        raise ValueError(f"u16 aralık dışı {n}")
    return [n]


def decode_step(regs: Sequence[int], kind: str, order: WordOrder) -> float:
    if kind == "f32":
        return float(struct.unpack(">f", _regs_to_bytes(regs, order))[0])
    v = regs[0]
    return float(v - 0x10000 if kind == "i16" and v >= 0x8000 else v)


def identity_mismatches(profile: Profile, values: dict[tuple[int, int], int]) -> list[str]:
    """Compare identity registers; ``values`` maps (fc, profile address) -> raw register.

    Empty result means the device is compatible with the profile; otherwise it is 'uyumsuz'.
    """
    out: list[str] = []
    for ident in profile.identity:
        key = (profile.fc_of(ident), ident.address)
        got = values.get(key)
        if got != ident.equals:
            out.append(f"{ident.address}: beklenen {ident.equals}, okunan {got}")
    return out
