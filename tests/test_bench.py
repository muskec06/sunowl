from dataclasses import replace

from sunowl.bench import BenchResult, average, compare

BASE = BenchResult(
    sites=1,
    inverters=1,
    duration_s=10,
    speed=60,
    fast_round_p50_s=4,
    fast_round_p95_s=5,
    fast_round_max_s=6,
    fast_rounds=3,
    error_rate=0.01,
    readings=10,
    rows_expected=8,
    rows_written=8,
    data_loss=0,
    rows_per_s=100,
    energy_check="ok",
    energy_max_rel_err=0.001,
    passed=True,
)


def test_average_and_compare() -> None:
    avg = average([BASE, replace(BASE, fast_round_p95_s=7, passed=False)])
    assert avg["fast_round_p95_s"] == 6 and avg["passed"] is False and avg["runs"] == 2
    assert avg["energy_check"] == "ok"
    base = average([BASE])
    assert compare(base, base) == []
    worse = average([replace(BASE, fast_round_p95_s=6.5, rows_per_s=70, data_loss=2)])
    regs = compare(worse, base)
    assert any(r.startswith("fast_round_p95_s") for r in regs)
    assert any(r.startswith("rows_per_s") for r in regs)
    assert "data_loss: 2" in regs
