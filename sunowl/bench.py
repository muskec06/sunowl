"""`sunowl bench`: simulator fleet -> collector -> writer -> PostgreSQL, measured end to end (D-021).

Runs everything in-process on a throwaway database (``<db>_bench``). Reports fast-round p50/p95/max,
error rate, data loss (readings with values vs rows in the DB), rows/s and - when the run starts and
ends at night - per-device energy over the run, DB vs simulator truth.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import statistics
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import asyncpg

from sunowl.collector.health import percentile
from sunowl.collector.poller import Reading
from sunowl.collector.service import Collector
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Fleet, Polling
from sunowl.db.engine import database_url, make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import MeasurementWriter, plain_dsn
from sunowl.drivers.profile import Group, load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.fleet import SimFleet


@dataclass
class BenchResult:
    sites: int
    inverters: int
    duration_s: float
    speed: float
    fast_round_p50_s: float
    fast_round_p95_s: float
    fast_round_max_s: float
    fast_rounds: int
    error_rate: float
    readings: int
    rows_expected: int
    rows_written: int
    data_loss: int
    rows_per_s: float
    energy_check: str  # "ok" | "fail" | "skipped (...)"
    energy_max_rel_err: float | None
    passed: bool


async def _fresh_db(url: str) -> str:
    base, name = url.rsplit("/", 1)
    bench = f"{name}_bench"
    admin = await asyncpg.connect(plain_dsn(f"{base}/postgres"))
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {bench} WITH (FORCE)")
        await admin.execute(f"CREATE DATABASE {bench}")
    finally:
        await admin.close()
    return f"{base}/{bench}"


def _local_fleet(fleet: Fleet, ports: dict[str, int], fast_s: float) -> Fleet:
    sites = []
    for s in fleet.sites:
        gws = tuple(g.model_copy(update={"port": ports[g.code]}) for g in s.gateways)
        sites.append(s.model_copy(update={"gateways": gws}))
    return fleet.model_copy(update={"sites": tuple(sites), "polling": Polling(fast_s=fast_s, slow_s=60, static_s=3600)})


async def run_bench(
    *,
    sites: int = 10,
    inverters: int = 35,
    duration_s: float = 120,
    speed: float = 60,
    start: datetime | None = None,
    seed: int = 1,
    delay_ms: float = 40,
    fast_s: float = 10,
    url: str | None = None,
) -> BenchResult:
    db = await _fresh_db(database_url(url))
    await asyncio.to_thread(upgrade, db)
    fleet = sim_fleet(sites, inverters)
    clock = SimClock(start, speed=speed)
    sim = SimFleet(fleet, clock, seed=seed, delay_ms=delay_ms)
    ports = await sim.start(port_override=0)
    fleet = _local_fleet(fleet, ports, fast_s)
    eng = make_engine(db)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, fleet)
    await eng.dispose()

    def energies() -> tuple[dict[str, float], float]:
        snap = sim.truth()["gateways"]
        power = sum(float(v.get("ac_power_w") or 0) for g in snap.values() for v in g.values())
        return {f"{g}/{sl}": float(v["energy_total_wh"]) for g, d in snap.items() for sl, v in d.items()}, power

    e0, p0 = energies()
    col = Collector(fleet, load_profiles())
    writer = MeasurementWriter(db, fleet.org.id, flush_interval_s=2)
    wq: asyncio.Queue[Reading] = asyncio.Queue()
    wtask = asyncio.create_task(writer.run(wq))
    readings = expected = 0
    col.start()
    t0 = time.perf_counter()
    try:
        while time.perf_counter() - t0 < duration_s:
            try:
                r = await asyncio.wait_for(col.readings.get(), timeout=0.5)
            except TimeoutError:
                continue
            readings += 1
            if r.values and r.group is not Group.STATIC:
                expected += 1
            wq.put_nowait(r)
    finally:
        await col.stop()
        while not col.readings.empty():
            r = col.readings.get_nowait()
            readings += 1
            if r.values and r.group is not Group.STATIC:
                expected += 1
            wq.put_nowait(r)
        for _ in range(100):
            if wq.empty():
                break
            await asyncio.sleep(0.05)
        wtask.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await wtask
        await writer.close()
    elapsed = time.perf_counter() - t0
    e1, p1 = energies()
    await sim.stop()

    conn = await asyncpg.connect(plain_dsn(db))
    try:
        written = int(await conn.fetchval("SELECT count(*) FROM measurements"))
        rows = await conn.fetch(
            """SELECT g.code || '/' || d.slave_id AS k, max(m.energy_total_wh) - min(m.energy_total_wh) AS e
               FROM measurements m JOIN devices d ON d.id = m.device_id JOIN gateways g ON g.id = d.gateway_id
               WHERE m.energy_total_wh IS NOT NULL GROUP BY 1"""
        )
    finally:
        await conn.close()

    if p0 == 0 and p1 == 0:
        errs = []
        for r in rows:
            truth = e1[r["k"]] - e0[r["k"]]
            errs.append(abs(r["e"] - truth) / truth if truth > 0 else abs(r["e"]))
        max_err: float | None = max(errs) if errs else None
        energy = "ok" if max_err is not None and len(errs) == sites * inverters and max_err <= 0.005 else "fail"
    else:
        max_err, energy = None, "skipped (koşu gece başlayıp gece bitmiyor)"

    fast = [r for p in col.pollers.values() for r in p.metrics.rounds if r.group is Group.FAST]
    durs = [r.duration_s for r in fast]
    reqs = sum(r.requests for p in col.pollers.values() for r in p.metrics.rounds)
    errors = sum(r.errors for p in col.pollers.values() for r in p.metrics.rounds)
    res = BenchResult(
        sites=sites,
        inverters=inverters,
        duration_s=round(elapsed, 1),
        speed=speed,
        fast_round_p50_s=round(percentile(durs, 50) or 0, 2),
        fast_round_p95_s=round(percentile(durs, 95) or 0, 2),
        fast_round_max_s=round(max(durs, default=0), 2),
        fast_rounds=len(durs),
        error_rate=round(errors / reqs, 5) if reqs else 0.0,
        readings=readings,
        rows_expected=expected,
        rows_written=written,
        data_loss=expected - written,
        rows_per_s=round(written / elapsed, 1),
        energy_check=energy,
        energy_max_rel_err=None if max_err is None else round(max_err, 6),
        passed=False,
    )
    res.passed = res.fast_round_max_s <= 15 and res.data_loss == 0 and res.energy_check != "fail"
    return res


def average(results: list[BenchResult]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in asdict(results[0]).items():
        vals = [asdict(r)[k] for r in results]
        if isinstance(v, bool):
            out[k] = all(vals)
        elif isinstance(v, (int, float)) and all(isinstance(x, (int, float)) for x in vals):
            mean = round(statistics.fmean(vals), 4)
            out[k] = int(mean) if all(isinstance(x, int) for x in vals) and mean.is_integer() else mean
        else:
            out[k] = vals[0] if len(set(map(str, vals))) == 1 else vals
    out["runs"] = len(results)
    return out


def compare(current: dict[str, Any], baseline: dict[str, Any], tolerance: float = 0.2) -> list[str]:
    """Regressions beyond ``tolerance`` (relative) on key metrics."""
    out: list[str] = []
    for key, worse_if_higher in (("fast_round_p95_s", True), ("error_rate", True), ("rows_per_s", False)):
        b, c = baseline.get(key), current.get(key)
        if not isinstance(b, (int, float)) or not isinstance(c, (int, float)) or b == 0:
            continue
        rel = (c - b) / b
        if (worse_if_higher and rel > tolerance) or (not worse_if_higher and rel < -tolerance):
            out.append(f"{key}: {b} -> {c} ({rel:+.0%})")
    if current.get("data_loss", 0) > 0:
        out.append(f"data_loss: {current['data_loss']}")
    return out


def save(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")


def night_start(days_ago: int = 1) -> datetime:
    """Local (Europe/Istanbul) midnight as UTC, for runs that must start/end at night."""
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("Europe/Istanbul")
    d = datetime.now(tz).date() - timedelta(days=days_ago)
    return datetime(d.year, d.month, d.day, tzinfo=tz)
