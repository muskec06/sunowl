import math

import pytest

from sunowl.drivers.codec import decode_point, encode_point, resolve_step_value
from sunowl.drivers.profile import Point, PointType, WordOrder

ORDERS = list(WordOrder)


def _p(t: PointType, **kw: object) -> Point:
    return Point.model_validate({"name": "x_v", "address": 0, "type": t, **kw})


@pytest.mark.parametrize("order", ORDERS)
@pytest.mark.parametrize(
    ("t", "value"),
    [
        (PointType.U32, 0),
        (PointType.U32, 4_000_000_000),
        (PointType.I32, -123456),
        (PointType.I32, 2_000_000_000),
        (PointType.F32, 230.5),
        (PointType.F32, -0.001),
    ],
)
def test_roundtrip_32(t: PointType, value: float, order: WordOrder) -> None:
    p = _p(t)
    regs = encode_point(p, value, order)
    assert len(regs) == 2
    got = decode_point(p, regs, order)
    assert got is not None and not isinstance(got, str)
    assert math.isclose(got, value, rel_tol=1e-6)


@pytest.mark.parametrize(("t", "value"), [(PointType.U16, 0), (PointType.U16, 65534), (PointType.I16, -32768)])
def test_roundtrip_16(t: PointType, value: int) -> None:
    p = _p(t)
    assert decode_point(p, encode_point(p, value, WordOrder.ABCD), WordOrder.ABCD) == value


# 1.0f = 0x3F800000, 230.5f = 0x43668000
@pytest.mark.parametrize(
    ("order", "regs", "value"),
    [
        (WordOrder.ABCD, [0x3F80, 0x0000], 1.0),
        (WordOrder.CDAB, [0x0000, 0x3F80], 1.0),
        (WordOrder.BADC, [0x803F, 0x0000], 1.0),
        (WordOrder.DCBA, [0x0000, 0x803F], 1.0),
        (WordOrder.ABCD, [0x4366, 0x8000], 230.5),
        (WordOrder.CDAB, [0x8000, 0x4366], 230.5),
    ],
)
def test_known_floats(order: WordOrder, regs: list[int], value: float) -> None:
    assert decode_point(_p(PointType.F32), regs, order) == value
    assert encode_point(_p(PointType.F32), value, order) == regs


def test_unsupported_markers() -> None:
    f = _p(PointType.F32)
    assert decode_point(f, [0xFFFF, 0xFFFF], WordOrder.ABCD) is None
    assert decode_point(f, [0x7FC0, 0x0000], WordOrder.ABCD) is None  # NaN
    assert decode_point(_p(PointType.U32), [0xFFFF, 0xFFFF], WordOrder.ABCD) is None
    u = _p(PointType.U16, nan_values=[0xFFFF])
    assert decode_point(u, [0xFFFF], WordOrder.ABCD) is None
    assert decode_point(_p(PointType.U16), [0xFFFF], WordOrder.ABCD) == 0xFFFF
    assert encode_point(f, None, WordOrder.CDAB) == [0xFFFF, 0xFFFF]


def test_scale_offset() -> None:
    p = _p(PointType.I16, scale=0.1, offset=-40)
    assert decode_point(p, [0xFFF6], WordOrder.ABCD) == pytest.approx(-41.0)
    assert encode_point(p, -41.0, WordOrder.ABCD) == [0xFFF6]
    e = _p(PointType.F32, scale=1000)
    assert decode_point(e, encode_point(e, 12_345_000.0, WordOrder.CDAB), WordOrder.CDAB) == pytest.approx(12_345_000)


def test_ascii() -> None:
    p = _p(PointType.ASCII, count=3)
    regs = encode_point(p, "AB12C", WordOrder.ABCD)
    assert regs == [0x4142, 0x3132, 0x4300]
    assert decode_point(p, regs, WordOrder.ABCD) == "AB12C"


def test_wrong_length_and_range() -> None:
    with pytest.raises(ValueError, match="register beklenir"):
        decode_point(_p(PointType.F32), [1], WordOrder.ABCD)
    with pytest.raises(ValueError, match="aralık"):
        encode_point(_p(PointType.U16), 70000, WordOrder.ABCD)


def test_resolve_step_value() -> None:
    assert resolve_step_value(5, {}) == 5
    assert resolve_step_value("$percent", {"percent": 42}) == 42
    assert resolve_step_value("$percent*10", {"percent": 42.5}) == 425
    with pytest.raises(KeyError):
        resolve_step_value("$x", {})
