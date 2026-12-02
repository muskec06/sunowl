#!/usr/bin/env python3
"""Phase 7 gate: analytics accuracy on a simulated month.

Simulator only, no network. Two sites x 35 simulated inverters run from 24 March (profile history) to the end of
April 2026; every 5 minutes AC power and the lifetime energy counter (rounded through float32 kWh like the
register) are written to a fresh database, as the collector would. Injected: 5 inverters with a lasting
underperformance, 1 inverter with a single bad day (must not be flagged), a counter reset, a 2-hour data gap
for a whole site and a 3-day midday curtailment (limit history in curtail_intervals). Then the production path
runs: `rollup_day` for every April day, the monthly site report and the chronic underperformer list.

Pass: each site's April energy in the report within +-0.5 % of the simulator truth; all 5 underperformers flagged,
the one-day device and every healthy device not; PDF and Excel render.

Usage: uv run python scripts/gate_faz7.py [--json evals/faz7_gate.json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import struct
import sys
import time as wall
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import asyncpg
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_faz3 import fresh_db, plain_dsn

from sunowl.analytics.performance import chronic
from sunowl.analytics.rollup import rollup_day
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import database_url, make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import CurtailIntervalRow, DeviceRow, EnergyDailyRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.reports.data import build_site_report
from sunowl.reports.render import to_pdf, to_xlsx
from sunowl.sim.clock import ManualClock
from sunowl.sim.fleet import SimFleet

TZ = ZoneInfo("Europe/Istanbul")
FIRST, LAST = date(2026, 4, 1), date(2026, 4, 30)
SIM_START = datetime(2026, 3, 24, 21, 0, tzinfo=TZ).astimezone(UTC)
SIM_END = datetime(2026, 5, 1, 3, 0, tzinfo=TZ).astimezone(UTC)
STEP = timedelta(minutes=5)
WEAK = {"GES01-INV14": 0.90, "GES01-INV25": 0.93, "GES01-INV47": 0.88, "GES02-INV12": 0.92, "GES02-INV53": 0.85}
ONE_BAD_DAY = ("GES01-INV33", date(2026, 4, 10), 0.6)
RESET = ("GES02-INV21", datetime(2026, 4, 12, 12, 0, tzinfo=TZ).astimezone(UTC))
GAP = ("GES01", datetime(2026, 4, 20, 10, 0, tzinfo=TZ).astimezone(UTC), datetime(2026, 4, 20, 12, 0, tzinfo=TZ))
CURTAIL = ("GES02", [date(2026, 4, d) for d in (5, 6, 7)], time(11), time(14), 30.0)
TOL = 0.005


def f32_kwh(wh: float) -> float:
    """The register holds float32 kWh (profile scale 1000)."""
    return struct.unpack("<f", struct.pack("<f", wh / 1000))[0] * 1000


def local(t: datetime) -> datetime:
    return t.astimezone(TZ)


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    t0 = wall.monotonic()
    url = await fresh_db(database_url())
    await asyncio.to_thread(upgrade, url)
    fleet = sim_fleet(2, 35)
    sim = SimFleet(fleet, ManualClock(SIM_START), seed=7)
    devs = {d.name: (site.code, d) for site in fleet.sites for gw in site.gateways for d in gw.devices}
    simdev = {dev.name: dev for gw in sim.gateways.values() for dev in gw.devices.values()}
    eng = make_engine(url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, fleet)
    async with sf() as s:
        ids: dict[str, int] = dict((await s.execute(select(DeviceRow.name, DeviceRow.id))).all())
        site_ids: dict[str, int] = dict((await s.execute(select(SiteRow.code, SiteRow.id))).all())
    for name, f in WEAK.items():
        simdev[name].underperform = f
    for dev in simdev.values():
        dev._set_reg(504, 10)  # inverter fallback timeout (min) > sample step, as keepalive would keep it

    truth_month: dict[str, float] = {}
    rows: list[tuple[datetime, int, str, float, float]] = []
    conn = await asyncpg.connect(plain_dsn(url))
    written = 0
    curtail_site, curtail_days, c_from, c_to, c_pct = CURTAIL
    t = SIM_START
    try:
        while t < SIM_END:
            t += STEP
            lt = local(t)
            for name, dev in simdev.items():
                site = devs[name][0]
                if name == ONE_BAD_DAY[0]:
                    dev.underperform = ONE_BAD_DAY[2] if lt.date() == ONE_BAD_DAY[1] else 1.0
                limited = site == curtail_site and lt.date() in curtail_days and c_from <= lt.time() < c_to
                if limited:  # keepalive refreshes the dynamic limit
                    dev.cmd_mode, dev.cmd_pct, dev.cmd_t = "dynamic", c_pct, t
                elif dev.cmd_mode != "none" and lt.time() >= c_to:
                    dev.cmd_mode, dev.cmd_pct = "none", 100.0
                dev.update(t)
                if name == RESET[0] and t == RESET[1]:
                    dev.energy_total_wh = 0.0
                if lt.date() == LAST and lt.time() >= time(23, 55):
                    truth_month.setdefault(name, dev.energy_month_wh)
                if site == GAP[0] and GAP[1] <= t < GAP[2]:
                    continue
                rows.append((t, ids[name], "demo", float(dev.truth["ac_power_w"]), f32_kwh(dev.energy_total_wh)))  # type: ignore[arg-type]
            if len(rows) >= 50_000:
                await conn.copy_records_to_table(
                    "measurements", records=rows, columns=["ts", "device_id", "org_id", "ac_power_w", "energy_total_wh"]
                )
                written += len(rows)
                rows.clear()
                print(f"{lt:%d.%m %H:%M} {written} rows ({wall.monotonic() - t0:.0f} s)", flush=True)
        if rows:
            await conn.copy_records_to_table(
                "measurements", records=rows, columns=["ts", "device_id", "org_id", "ac_power_w", "energy_total_wh"]
            )
            written += len(rows)
    finally:
        await conn.close()
    sim_s = wall.monotonic() - t0
    async with sf() as s, s.begin():  # limit history as keepalive.record / _lapse write it
        for d in curtail_days:
            a = datetime.combine(d, c_from, TZ).astimezone(UTC)
            b = datetime.combine(d, c_to, TZ).astimezone(UTC)
            for name, (site, _) in devs.items():
                if site == curtail_site:
                    s.add(CurtailIntervalRow(org_id="demo", device_id=ids[name], pct=c_pct, start=a, end=b))
    t1 = wall.monotonic()
    d = FIRST
    while d <= LAST:
        async with sf() as s, s.begin():
            await rollup_day(s, "demo", d)
        d += timedelta(days=1)
    rollup_s = wall.monotonic() - t1
    sites_out: dict[str, Any] = {}
    async with sf() as s:
        for code, sid in sorted(site_ids.items()):
            rep = await build_site_report(s, "demo", sid, FIRST, LAST)
            truth = sum(v for n, v in truth_month.items() if devs[n][0] == code) / 1000
            got = rep.total.energy_kwh
            dev_err = []
            for dl in rep.devices:
                tv = truth_month[dl.name] / 1000
                dev_err.append((abs(dl.totals.energy_kwh - tv) / tv, dl.name))
            pdf, xlsx = to_pdf(rep), to_xlsx(rep)
            sites_out[code] = {
                "truth_kwh": round(truth, 1),
                "report_kwh": round(got, 1),
                "error_pct": round(100 * (got - truth) / truth, 4),
                "device_max_error_pct": round(100 * max(dev_err)[0], 4),
                "device_max_error": max(dev_err)[1],
                "availability_pct": round(rep.total.availability_pct or 0, 2),
                "curtail_loss_kwh": round(rep.total.loss_kwh, 1),
                "curtailed_h": rep.total.curtailed_h,
                "missing_days": [x.isoformat() for x in rep.missing_days],
                "pdf_bytes": len(pdf),
                "xlsx_bytes": len(xlsx),
            }
        perf_rows = [
            (code, name, day, y, r)
            for code, name, day, y, r in (
                await s.execute(
                    select(
                        SiteRow.code,
                        DeviceRow.name,
                        EnergyDailyRow.day,
                        EnergyDailyRow.perf_yield,
                        EnergyDailyRow.perf_ref,
                    )
                    .join(SiteRow, SiteRow.id == EnergyDailyRow.site_id)
                    .join(DeviceRow, DeviceRow.id == EnergyDailyRow.device_id)
                    .where(EnergyDailyRow.day >= FIRST, EnergyDailyRow.day <= LAST)
                )
            ).all()
        ]
        reset_dev, reset_day = ids[RESET[0]], local(RESET[1]).date()
        breaks = await s.scalar(
            select(EnergyDailyRow.counter_breaks).where(
                EnergyDailyRow.device_id == reset_dev, EnergyDailyRow.day == reset_day
            )
        )
    await eng.dispose()
    perf = chronic(perf_rows)
    flagged = {p.device: round(p.index or 0, 4) for p in perf if p.flagged}
    index = {p.device: round(p.index or 0, 4) for p in perf}
    missed = sorted(set(WEAK) - set(flagged))
    false_pos = sorted(set(flagged) - set(WEAK))
    healthy = [v for n, v in index.items() if n not in WEAK and n != ONE_BAD_DAY[0]]
    out: dict[str, Any] = {
        "sim": {"sites": 2, "inverters": len(devs), "month": "2026-04", "step_min": 5, "rows": written},
        "sites": sites_out,
        "underperformers": {
            "injected": WEAK,
            "flagged": flagged,
            "missed": missed,
            "false_positives": false_pos,
            "one_bad_day": {"device": ONE_BAD_DAY[0], "index": index.get(ONE_BAD_DAY[0])},
            "healthy_min_index": min(healthy),
        },
        "counter_reset_breaks": breaks,
        "timing_s": {"simulate_and_write": round(sim_s), "rollup_30_days": round(rollup_s, 1)},
    }
    out["pass"] = (
        all(abs(v["error_pct"]) <= TOL * 100 for v in sites_out.values())
        and not missed
        and not false_pos
        and all(v["pdf_bytes"] > 0 and v["xlsx_bytes"] > 0 for v in sites_out.values())
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if args.json:
        args.json.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    sys.exit(0 if out["pass"] else 1)


if __name__ == "__main__":
    asyncio.run(main())
