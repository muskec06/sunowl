#!/usr/bin/env python3
"""Phase 5 gate: alarms are complete and on time, with few false alarms.

Simulator only (10 sites x 35 inverters on 127.0.0.1, ephemeral ports, simulated noon). Runs the real
collector, health monitor, alarm service (engine + store + notification outbox) and the notifier (fake
channel) in one process against a fresh database, then injects 50 random faults in waves:
  device alarm codes, underperformance, unresponsive inverters and whole gateways down.

Pass criteria (docs/steps/faz-5/04):
  - every fault raises its alarm within one poll round (fast_s) of injection (+2 s processing slack);
    comm loss within two rounds (the collector needs 3 consecutive failures to call a device offline);
  - false alarms (an alarm on a source with no injected fault) <= 2 % of all alarms;
  - every alarm change reaches the (fake) notification channel.

Alarm timers that only add a fixed wait (underperf 15 min) are set to 0 here; clear hysteresis is
shortened to 20 s so the run fits in minutes. Both are unit tested (tests/test_alarms.py).

Usage: uv run python scripts/gate_faz5.py [--json evals/faz5_gate.json] [--seed 5]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_faz3 import fresh_db

from sunowl.alarms.channels import FakeChannel
from sunowl.alarms.engine import Change
from sunowl.alarms.notify import Notifier
from sunowl.alarms.service import AlarmService
from sunowl.collector.health import HealthMonitor
from sunowl.collector.service import Collector
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import AlarmPolicy, NotifyPolicy, NotifyRule
from sunowl.db.engine import database_url, make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import EventRow, NotificationRow
from sunowl.db.sync import sync_fleet
from sunowl.drivers.profile import load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.faults import FaultController
from sunowl.sim.fleet import SimFleet

NOON = datetime(2026, 6, 21, 9, 50, tzinfo=UTC)  # 12:50 Istanbul, sun high
SITES, INV = 10, 35
WAVES, PER_WAVE = 5, 10
TICK_S = 1.0
ALARM_CODES = [38, 13, 32, 33, 46, 52, 62, 64, 21, 25, 27, 41, 50]  # mixed critical / warning / info


@dataclass
class Fault:
    kind: str  # alarm | underperform | unresponsive | gateway_down
    gateway: str
    slave: int | None
    expect: str  # alarm code expected
    kw: dict[str, Any]
    injected: float = 0.0
    detected: float | None = None
    cleared: float | None = None

    @property
    def source(self) -> str:
        return self.gateway if self.slave is None else f"{self.gateway}/{self.slave}"


def plan(rng: random.Random, gateways: list[str], slaves: list[int]) -> list[list[Fault]]:
    kinds = ["alarm"] * 20 + ["underperform"] * 15 + ["unresponsive"] * 12 + ["gateway_down"] * 3
    rng.shuffle(kinds)
    down_gw = rng.sample(gateways, 3)
    used: set[tuple[str, int]] = set()
    faults: list[Fault] = []
    gw_iter = iter(down_gw)
    for k in kinds:
        if k == "gateway_down":
            faults.append(Fault(k, next(gw_iter), None, "gateway_down", {}))
            continue
        while True:
            gw, s = rng.choice([g for g in gateways if g not in down_gw]), rng.choice(slaves)
            if (gw, s) not in used:
                used.add((gw, s))
                break
        if k == "alarm":
            code = rng.choice(ALARM_CODES)
            faults.append(Fault(k, gw, s, f"alarm:{code}", {"code": code}))
        elif k == "underperform":
            faults.append(Fault(k, gw, s, "underperf", {"factor": round(rng.uniform(0.2, 0.7), 2)}))
        else:
            faults.append(Fault(k, gw, s, "comm_lost", {}))
    return [faults[i : i + PER_WAVE] for i in range(0, len(faults), PER_WAVE)]


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--seed", type=int, default=5)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    url = await fresh_db(database_url())
    await asyncio.to_thread(upgrade, url)
    fleet = sim_fleet(SITES, INV)
    sim = SimFleet(fleet, ManualClock(NOON), seed=args.seed)
    ports = await sim.start(port_override=0)
    sites = []
    for site in fleet.sites:
        gws = tuple(g.model_copy(update={"host": "127.0.0.1", "port": ports[g.code]}) for g in site.gateways)
        sites.append(site.model_copy(update={"gateways": gws}))
    policy = AlarmPolicy(underperf_for_s=0, clear_s=20)
    fleet = fleet.model_copy(update={"sites": tuple(sites), "alarms": policy})
    fast_s = fleet.polling.fast_s
    # One poll round (+2 s processing). Comm loss needs 3 consecutive failed requests before a device is
    # declared offline (collector, offline_after=3), which takes up to two rounds: budget two rounds.
    budget = {"alarm": fast_s + 2.0, "underperform": fast_s + 2.0, "gateway_down": fast_s + 2.0}
    budget["unresponsive"] = 2 * fast_s + 2.0

    eng = make_engine(url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, fleet)
    profiles = load_profiles()
    col = Collector(fleet, profiles)
    svc = AlarmService(fleet, profiles, sf)
    monitor = HealthMonitor(col.workers, col.pollers)
    fake = FakeChannel("fake")
    notifier = Notifier(
        fleet.org.id,
        NotifyPolicy(
            rules=(NotifyRule(name="all", channel="fake", to=("gate",), min_severity="info"),),
            quiet_hours=None,
            summary_at=None,
        ),
        {"fake": fake},
        sf,
    )
    fc = FaultController(sim)
    t0 = time.monotonic()

    def vnow() -> datetime:
        return NOON + timedelta(seconds=time.monotonic() - t0)

    notifier.now = vnow
    opened: list[tuple[float, Change]] = []
    cleared: list[tuple[float, Change]] = []

    async def step() -> None:
        while not col.readings.empty():
            svc.observe(col.readings.get_nowait())
        now = vnow()
        for ch in await svc.tick(monitor.check(now), now):
            (opened if ch.kind == "open" else cleared).append((time.monotonic(), ch))
        await notifier.process()

    async def run_for(seconds: float, until: Any = None) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            await step()
            if until is not None and until():
                return
            await asyncio.sleep(TICK_S)

    col.start()
    gateways = sorted(sim.gateways)
    slaves = sorted(next(iter(sim.gateways.values())).devices)
    waves = plan(rng, gateways, slaves)
    print(f"warm-up {2 * fast_s:.0f} s ...", flush=True)
    await run_for(2 * fast_s + 5)
    baseline_false = len(opened)
    print(f"alarms during warm-up (no faults): {baseline_false}", flush=True)

    all_faults: list[Fault] = []
    try:
        for wi, wave in enumerate(waves, 1):
            mark = len(opened)
            for f in wave:
                await fc.inject("gateway_down" if f.kind == "gateway_down" else f.kind, f.gateway, f.slave, **f.kw)
                f.injected = time.monotonic()
            all_faults += wave

            def detected(w: list[Fault] = wave, m: int = mark) -> bool:
                for f in w:
                    if f.detected is None:
                        for ts, ch in opened[m:]:
                            if ch.key.source == f.source and ch.key.code == f.expect:
                                f.detected = ts
                                break
                return all(f.detected is not None for f in w)

            await run_for(4 * fast_s + 30, detected)
            detected()
            await run_for(fast_s)  # let follow-on alarms (if any) show up before clearing
            n_det = sum(f.detected is not None for f in wave)
            print(f"wave {wi}: {n_det}/{len(wave)} detected", flush=True)
            for f in wave:
                await fc.clear(f.gateway, f.slave)
            cmark = len(cleared)

            def all_clear(w: list[Fault] = wave, m: int = cmark) -> bool:
                for f in w:
                    if f.cleared is None:
                        for ts, ch in cleared[m:]:
                            if ch.key.source == f.source and ch.key.code == f.expect:
                                f.cleared = ts
                                break
                return all(f.cleared is not None for f in w) and not svc.engine.open_keys

            await run_for(policy.clear_s + 6 * fast_s + 30, all_clear)
            all_clear()
        await run_for(3 * TICK_S)
    finally:
        await col.stop()
        await sim.stop()

    expected = {(f.source, f.expect) for f in all_faults}
    lat = sorted((f.detected - f.injected) for f in all_faults if f.detected is not None)
    by_kind: dict[str, dict[str, Any]] = {}
    for f in all_faults:
        d = by_kind.setdefault(f.kind, {"n": 0, "detected": 0, "max_s": 0.0})
        d["n"] += 1
        if f.detected is not None:
            d["detected"] += 1
            d["max_s"] = round(max(d["max_s"], f.detected - f.injected), 2)
    false = [ch for _, ch in opened if (ch.key.source, ch.key.code) not in expected]
    on_time = sum(1 for f in all_faults if f.detected is not None and f.detected - f.injected <= budget[f.kind])
    async with sf() as s:
        n_events = await s.scalar(select(func.count()).select_from(EventRow).where(EventRow.kind == "alarm"))
        pending = await s.scalar(
            select(func.count()).select_from(NotificationRow).where(NotificationRow.sent_at.is_(None))
        )
        n_notes = await s.scalar(select(func.count()).select_from(NotificationRow))
    await eng.dispose()
    false_pct = 100 * len(false) / max(1, len(opened))
    out = {
        "fleet": {"sites": SITES, "inverters": SITES * INV, "fast_s": fast_s, "seed": args.seed},
        "faults": len(all_faults),
        "by_kind": by_kind,
        "detected": sum(f.detected is not None for f in all_faults),
        "on_time": on_time,
        "budget_s": budget,
        "latency_s": {
            "p50": round(lat[len(lat) // 2], 2) if lat else None,
            "max": round(lat[-1], 2) if lat else None,
        },
        "cleared": sum(f.cleared is not None for f in all_faults),
        "alarms_opened": len(opened),
        "false_alarms": len(false),
        "false_pct": round(false_pct, 2),
        "false_examples": sorted({f"{c.key.source} {c.key.code}" for c in false})[:10],
        "events_alarm_rows": n_events,
        "notifications": {"rows": n_notes, "pending": pending, "sent_messages": len(fake.sent)},
        "warmup_alarms": baseline_false,
    }
    out["pass"] = (
        out["on_time"] == len(all_faults)
        and false_pct <= 2.0
        and pending == 0
        and len(fake.sent) == n_notes
        and baseline_false == 0
    )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if args.json:
        args.json.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    sys.exit(0 if out["pass"] else 1)


if __name__ == "__main__":
    asyncio.run(main())
