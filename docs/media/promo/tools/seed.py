"""Promo demo: backfill sunowl_promo with simulated history, then keep serving the same sim fleet live."""

import asyncio
import json
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import asyncpg
from sqlalchemy import select

from sunowl.analytics.rollup import rollup_day
from sunowl.api.admin import add_user
from sunowl.core.fleet import dump_fleet, sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import MEASUREMENT_COLUMNS, MEASUREMENT_INT_COLUMNS, DeviceRow
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import _COLSET, COLUMNS
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

URL = "postgresql+asyncpg://sunowl:sunowl@localhost:5432/sunowl_promo"  # local throwaway demo database
OUT = Path(sys.argv[1])
DAYS = 6


class HybridClock:
    def __init__(self, t: datetime) -> None:
        self.t, self.live, self.off = t, False, 0.0

    def now(self) -> datetime:
        return datetime.now(UTC) if self.live else self.t


async def main() -> None:
    fleet = sim_fleet(10, 35, meter="janitza_umg", sensor="irradiance_sensor")
    await asyncio.to_thread(OUT.write_text, dump_fleet(fleet))
    fresh = "--fresh" in sys.argv
    if fresh:
        await asyncio.to_thread(upgrade, URL)
    eng = make_engine(URL)
    sf_ = session_factory(eng)
    if fresh:
        async with sf_() as s, s.begin():
            await sync_fleet(s, fleet)
            await add_user(
                s, email="admin@sunowl.io", password="SunOwl-demo-1", org_id="demo", role="admin", name="Admin"
            )
            await add_user(
                s, email="operator@sunowl.io", password="SunOwl-demo-1", org_id="demo", role="operator", name="Operatör"
            )
    async with sf_() as s:
        ids = {r.name: r.id for r in await s.scalars(select(DeviceRow))}
    tz = ZoneInfo("Europe/Istanbul")
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    start_local = datetime.combine(now.astimezone(tz).date() - timedelta(days=DAYS), datetime.min.time(), tz)
    clock = HybridClock(start_local.astimezone(UTC))
    sim = SimFleet(fleet, clock, seed=1, delay_ms=25)
    devs = [d for g in sim.gateways.values() for d in g.devices.values()]
    conn = await asyncpg.connect(URL.replace("postgresql+asyncpg://", "postgresql://"))
    t, n, t0 = clock.t, 0, time.time()
    today0 = datetime.combine(now.astimezone(tz).date(), datetime.min.time(), tz).astimezone(UTC)
    while t < now - timedelta(minutes=2):
        step = timedelta(minutes=5 if t >= today0 - timedelta(hours=1) else 15)
        t += step
        clock.t = t
        recs = []
        for d in devs:
            d.update(t)
            vals = d.truth
            extra = {k: v for k, v in vals.items() if k not in _COLSET and v is not None}
            recs.append(
                (
                    t,
                    ids[d.name],
                    "demo",
                    *(None if vals.get(c) is None else float(vals[c]) for c in MEASUREMENT_COLUMNS),
                    *(None if vals.get(c) is None else int(vals[c]) for c in MEASUREMENT_INT_COLUMNS),
                    json.dumps(extra) if extra else None,
                )
            )
        if fresh:
            await conn.copy_records_to_table("measurements", records=recs, columns=list(COLUMNS))
        n += len(recs)
    await conn.close()
    print(f"backfill {n} rows in {time.time() - t0:.0f}s up to {t}", flush=True)
    if fresh:
        for i in range(DAYS + 1):
            async with sf_() as s, s.begin():
                print(
                    date.fromordinal(start_local.date().toordinal() + i),
                    await rollup_day(s, "demo", start_local.date() + timedelta(days=i)),
                    flush=True,
                )
    await eng.dispose()
    clock.live = True
    bound = await sim.start()
    print(f"sim live: {len(bound)} gateways", flush=True)
    await FaultController(sim).serve(port=15000)
    await asyncio.Event().wait()


asyncio.run(main())
