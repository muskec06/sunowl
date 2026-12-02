#!/usr/bin/env python3
"""Phase 6 gate, part b: automatic curtailment on the live simulator, 24 h accelerated.

Simulator only (127.0.0.1, ephemeral ports). Three sites x 35 inverters: GES01 and GES02 in automatic mode,
GES03 left manual (control group). Simulated time runs at --speed x real time from 11:00 local. The real
collector workers, command runner (executor + read-back) and keepalive run with the scheduler against a
fresh database, using synthetic simulator prices and the rules below.

Measured:
  1. every inverter's commanded limit (sim register state) equals the plan setpoint at each sample, except
     within a grace period after a plan change (command latency); GES03 always 100 %;
  2. after 24 h the scheduler is stopped while limits are active: leases lapse, keepalive stops and every
     inverter returns to 100 % within lease + inverter timeout (+ margin).

The inverter fallback timeout (register 504) and policy.dynamic_timeout_s are set to 15 min so keepalive
keeps up at 60x speed; at speed 1 the production 2 min applies.

Usage: uv run python scripts/gate_faz6.py [--json evals/faz6_gate.json] [--speed 60]
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import sys
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_faz3 import fresh_db

from sunowl.collector.service import Collector
from sunowl.control.executor import Executor
from sunowl.control.keepalive import KeepAlive
from sunowl.control.runner import CommandRunner
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import ControlPolicy, Polling
from sunowl.curtail.price_rules import PriceRule, Tier, price_windows
from sunowl.curtail.schedule import ScheduleRule, build_plan, setpoint_at
from sunowl.curtail.scheduler import Scheduler
from sunowl.db.engine import database_url, make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import AuditRow, CommandRow, CurtailRuleRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import load_profiles
from sunowl.prices.provider import SimPriceProvider
from sunowl.prices.store import upsert_prices
from sunowl.sim.clock import SimClock
from sunowl.sim.fleet import SimFleet

TZ = ZoneInfo("Europe/Istanbul")
DAY = date(2026, 4, 14)
START = datetime(2026, 4, 14, 11, 0, tzinfo=TZ).astimezone(UTC)
TIMEOUT_MIN = 15
LEASE_S = 300
GRACE = timedelta(minutes=10)  # sim time allowed for a plan change to reach every inverter
AUTO = ("GES01", "GES02")
SCHEDULE = [ScheduleRule(name="ges02-sozlesme", sites=("GES02",), start="11:00", end="15:00", pct=70, priority=1)]
PRICE = [
    PriceRule(
        name="ptf",
        tiers=(Tier(max_price=0, pct=0), Tier(max_price=500, preset="low"), Tier(max_price=1000, preset="med")),
        hysteresis=50,
        min_hold_h=2,
    )
]


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--speed", type=float, default=60.0)
    ap.add_argument("--hours", type=float, default=24.0)
    args = ap.parse_args()

    url = await fresh_db(database_url())
    await asyncio.to_thread(upgrade, url)
    clock = SimClock(START, speed=args.speed)
    fleet = sim_fleet(3, 35)
    sim = SimFleet(fleet, clock, seed=6, delay_ms=5)
    ports = await sim.start(port_override=0)
    sites = []
    for site in fleet.sites:
        gws = tuple(
            g.model_copy(update={"port": ports[g.code], "timeout_s": 0.5, "inter_request_delay_ms": 0})
            for g in site.gateways
        )
        sites.append(site.model_copy(update={"gateways": gws}))
    fleet = fleet.model_copy(
        update={
            "sites": tuple(sites),
            "control": ControlPolicy(dynamic_timeout_s=TIMEOUT_MIN * 60),
            "polling": Polling(fast_s=30, slow_s=300, static_s=3600),
        }
    )
    for gw in sim.gateways.values():
        for dev in gw.devices.values():
            dev._set_reg(504, TIMEOUT_MIN)  # inverter fallback timeout (site setting)

    eng = make_engine(url)
    sf = session_factory(eng)
    prov = SimPriceProvider(seed=6)
    async with sf() as s, s.begin():
        await sync_fleet(s, fleet)
        await s.execute(update(SiteRow).where(SiteRow.code.in_(AUTO)).values(auto_curtail=True))
        for d in (DAY - timedelta(days=1), DAY, DAY + timedelta(days=1)):
            await upsert_prices(s, fleet.org.id, await prov.fetch_day(d), prov.name, START)
        for r in SCHEDULE:
            spec = r.model_dump(mode="json", exclude={"name", "enabled"})
            s.add(CurtailRuleRow(org_id="demo", kind="schedule", name=r.name, enabled=True, spec=spec,
                                 updated_at=START, updated_by="gate"))  # fmt: skip
        for r in PRICE:
            spec = r.model_dump(mode="json", exclude={"name", "enabled"})
            s.add(CurtailRuleRow(org_id="demo", kind="price", name=r.name, enabled=True, spec=spec,
                                 updated_at=START, updated_by="gate"))  # fmt: skip
    end = START + timedelta(hours=args.hours)
    prices = [
        (p.ts, p.price)
        for d in (DAY - timedelta(days=1), DAY, DAY + timedelta(days=1))
        for p in await prov.fetch_day(d)
    ]
    plan = build_plan(fleet, SCHEDULE, START, end + timedelta(hours=1), extra=price_windows(PRICE, prices))

    profiles = load_profiles()
    col = Collector(fleet, profiles)
    col.start()
    runner = CommandRunner(url, fleet.org.id, Executor(col.workers, profiles), poll_s=0.5, now=clock.now)
    keepalive = KeepAlive(runner.sessions, fleet.org.id, runner.executor, gate=runner.gate, tick_s=0.5, now=clock.now)
    scheduler = Scheduler(fleet, sf, lease_s=LEASE_S, now=clock.now)
    stop_sched = asyncio.Event()
    tasks = [
        asyncio.create_task(runner.run()),
        asyncio.create_task(keepalive.run()),
        asyncio.create_task(scheduler.run(stop_sched, period_s=60 / args.speed)),
    ]

    def drain_readings() -> None:
        while not col.readings.empty():
            col.readings.get_nowait()

    # expected setpoint per inverter and the last time it changed
    devs = [(site.code, gw.code, d) for site in fleet.sites for gw in site.gateways for d in gw.devices]
    changes: dict[str, list[datetime]] = {}
    for site, _, d in devs:
        segs = plan.get((site, d.name), [])
        changes[d.name] = sorted({x.start for x in segs} | {x.end for x in segs})

    def expected(site: str, name: str, t: datetime) -> float:
        if site not in AUTO:
            return 100.0
        segs = plan.get((site, name))
        v = setpoint_at(segs, t) if segs else None
        return 100.0 if v is None else v

    def in_grace(name: str, t: datetime) -> bool:
        return any(c <= t < c + GRACE for c in changes[name]) or t < START + GRACE

    samples = ok = graced = 0
    bad: list[str] = []
    ges03_max_dev = 0.0
    last_print = 0.0
    try:
        while clock.now() < end:
            await asyncio.sleep(2.0)
            drain_readings()
            t = clock.now()
            for site, gw, d in devs:
                sd = sim.gateways[gw].devices[d.slave_id]
                got = sd.target_pct(t)
                want = expected(site, d.name, t)
                if site == "GES03":
                    ges03_max_dev = max(ges03_max_dev, abs(got - 100))
                samples += 1
                if abs(got - want) < 0.5:
                    ok += 1
                elif in_grace(d.name, t):
                    graced += 1
                elif len(bad) < 20:
                    bad.append(f"{t.astimezone(TZ):%d.%m %H:%M} {d.name}: inverter {got:g} plan {want:g}")
                else:
                    bad.append("")
            if time.monotonic() - last_print > 60:
                last_print = time.monotonic()
                print(
                    f"{t.astimezone(TZ):%d.%m %H:%M} samples {samples} ok {ok} grace {graced} bad {len(bad)}",
                    flush=True,
                )

        # 2. stop the scheduler while limits are active; everything must return to 100 % by itself
        t_stop = clock.now()
        limited_at_stop = sum(1 for _, gw, d in devs if sim.gateways[gw].devices[d.slave_id].target_pct(t_stop) < 100)
        stop_sched.set()
        budget = timedelta(seconds=LEASE_S + TIMEOUT_MIN * 60) + timedelta(minutes=5)
        back_at: datetime | None = None
        while clock.now() - t_stop < budget + timedelta(minutes=10):
            await asyncio.sleep(1.0)
            drain_readings()
            t = clock.now()
            if all(sim.gateways[gw].devices[d.slave_id].target_pct(t) >= 100 for _, gw, d in devs):
                back_at = t
                break
        async with sf() as s:
            lapsed = await s.scalar(
                select(func.count()).select_from(AuditRow).where(AuditRow.action == "keepalive.lapsed")
            )
            n_cmds = await s.scalar(select(func.count()).select_from(CommandRow))
            detail = [
                f"{c.created_at.astimezone(TZ):%H:%M:%S} {c.cmd_type} {(c.params or {}).get('pct')} "
                f"n={len((c.target or {}).get('devices', []))} {c.status} {c.updated_at.astimezone(TZ):%H:%M:%S}"
                for c in await s.scalars(select(CommandRow).order_by(CommandRow.id))
            ]
            statuses = dict(
                (await s.execute(select(CommandRow.status, func.count()).group_by(CommandRow.status))).all()
            )
    finally:
        stop_sched.set()
        for tk in tasks:
            tk.cancel()
        for tk in tasks:
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await tk
        with contextlib.suppress(Exception):
            await runner.close(0)
        await col.stop()
        await sim.stop()
        await eng.dispose()

    real_bad = [b for b in bad if b]
    n_bad = len(bad)
    back_min = None if back_at is None else round((back_at - t_stop).total_seconds() / 60, 1)
    out: dict[str, Any] = {
        "sim": {
            "start": START.isoformat(),
            "hours": args.hours,
            "speed": args.speed,
            "sites": 3,
            "inverters": len(devs),
        },
        "rules": [r.name for r in SCHEDULE] + [r.name for r in PRICE],
        "auto_sites": list(AUTO),
        "samples": samples,
        "correct": ok,
        "in_grace": graced,
        "wrong": n_bad,
        "wrong_examples": real_bad[:10],
        "ges03_max_deviation_pct": ges03_max_dev,
        "commands": n_cmds,
        "command_statuses": statuses,
        "command_log": detail[:40],
        "stop": {
            "limited_at_stop": limited_at_stop,
            "all_100_after_min": back_min,
            "budget_min": budget.total_seconds() / 60,
            "leases_lapsed": lapsed,
        },
    }
    out["pass"] = (
        n_bad == 0
        and ges03_max_dev == 0
        and limited_at_stop > 0
        and back_min is not None
        and back_min <= budget.total_seconds() / 60
        and set(statuses) <= {"verified"}
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if args.json:
        args.json.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    sys.exit(0 if out["pass"] else 1)


if __name__ == "__main__":
    asyncio.run(main())
