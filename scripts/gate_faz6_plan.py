#!/usr/bin/env python3
"""Phase 6 gate, part a: plans equal an independent hand calculation.

Seven days of recorded hourly PTF (evals/faz6_ptf_7d.json; synthetic simulator prices until an EPİAŞ
account is available, D-059) and a realistic rule set run through the production path
(schedule.build_plan + price_rules.price_windows) for the 10 x 35 simulator fleet. A reference written
here from the rule definitions, slot by slot and without the production code, must give the same
setpoint for every device and 15-minute slot.

Usage: uv run python scripts/gate_faz6_plan.py [--json evals/faz6_gate_plan.json] [--record]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Device
from sunowl.curtail.price_rules import PriceRule, Tier, price_windows
from sunowl.curtail.schedule import ScheduleRule, build_plan, setpoint_at
from sunowl.prices.provider import SimPriceProvider, day_hours

ROOT = Path(__file__).resolve().parent.parent
PRICES = ROOT / "evals" / "faz6_ptf_7d.json"
TZ = ZoneInfo("Europe/Istanbul")
FIRST = date(2026, 4, 13)  # Monday; spring: deep midday dips, some days at or below zero
DAYS = 7
HOLIDAY = date(2026, 4, 15)
SLOT = timedelta(minutes=15)

SCHEDULE = [
    ScheduleRule(
        name="ofis-ogle", days=(0, 1, 2, 3, 4), start="11:00", end="15:00", sites=("GES01", "GES02"), pct=70, priority=1
    ),
    ScheduleRule(name="tatil", start="10:00", end="16:00", holidays="only", pct=0, priority=5),
    ScheduleRule(name="string2-gece", start="22:00", end="02:00", tags=("string2",), preset="med"),
    ScheduleRule(
        name="hafta-sonu", days=(5, 6), start="12:00", end="13:30", sites=("GES03",), preset="low", priority=2
    ),
    ScheduleRule(name="kapali", pct=0, enabled=False),
]
PRICE = [
    PriceRule(
        name="ptf",
        tiers=(Tier(max_price=0, pct=0), Tier(max_price=500, preset="low"), Tier(max_price=1000, preset="med")),
        hysteresis=50,
        min_hold_h=2,
    ),
    PriceRule(name="ges10-negatif", sites=("GES10",), tiers=(Tier(max_price=-1, pct=0),), priority=9),
]


async def load_prices(record: bool) -> list[tuple[datetime, float]]:
    if record or not PRICES.exists():
        sim = SimPriceProvider(seed=6)
        rows = [p for i in range(DAYS) for p in await sim.fetch_day(FIRST + timedelta(days=i))]
        PRICES.write_text(
            json.dumps(
                {
                    "source": "sim (synthetic, SimPriceProvider seed 6) - not EPİAŞ data",
                    "unit": "TRY/MWh",
                    "prices": [[p.ts.isoformat(), p.price] for p in rows],
                },
                indent=1,
            )
            + "\n"
        )
    data = json.loads(PRICES.read_text())
    return [(datetime.fromisoformat(t), float(p)) for t, p in data["prices"]]


# ---- reference: straight from the rule definitions ------------------------------------------------
def ref_level(device: Device, preset: str | None, pct: float | None) -> float:
    return (
        pct
        if pct is not None
        else {"high": device.presets.high, "med": device.presets.med, "low": device.presets.low}[str(preset)]
    )


def ref_matches(sites: tuple[str, ...], tags: tuple[str, ...], site: str, device: Device) -> bool:
    return (not sites or site in sites) and (not tags or bool(set(tags) & set(device.tags)))


def ref_schedule_active(r: ScheduleRule, t: datetime) -> bool:
    """Is local time t inside the rule? A window that wraps midnight belongs to the day it starts."""
    if not r.enabled:
        return False
    loc = t.astimezone(TZ)
    start = time(int(r.start[:2]), int(r.start[3:]))
    end = time(0) if r.end == "24:00" else time(int(r.end[:2]), int(r.end[3:]))
    wraps = r.end == "24:00" or end <= start
    if loc.time() >= start and (wraps or loc.time() < end):
        day = loc.date()
    elif wraps and loc.time() < end:
        day = loc.date() - timedelta(days=1)
    else:
        return False
    if day.weekday() not in r.days or day in r.except_dates:
        return False
    if r.holidays == "skip" and day == HOLIDAY:
        return False
    return not (r.holidays == "only" and day != HOLIDAY)


def ref_price_tiers(r: PriceRule, prices: list[tuple[datetime, float]]) -> dict[datetime, Tier | None]:
    tiers = sorted(r.tiers, key=lambda x: x.max_price)
    out: dict[datetime, Tier | None] = {}
    current: int | None = None
    hours_in = 0
    for ts, price in prices:
        wanted = None
        for i, tier in enumerate(tiers):
            if price <= tier.max_price:
                wanted = i
                break
        if current is None:
            new = wanted
        elif wanted is not None and wanted <= current:
            new = wanted  # tighter or the same: at once
        elif hours_in < r.min_hold_h:
            new = current  # held too short to relax
        else:
            new = None
            for i in range(current, len(tiers)):
                if price <= tiers[i].max_price + r.hysteresis:
                    new = i
                    break
        hours_in = hours_in + 1 if (new is not None and new == current) else (0 if new is None else 1)
        current = new
        out[ts] = None if new is None else tiers[new]
    return out


def reference(
    prices: list[tuple[datetime, float]], start: datetime, end: datetime
) -> dict[tuple[str, str], list[float | None]]:
    fleet = sim_fleet(10, 35)
    price_tiers = {r.name: ref_price_tiers(r, prices) for r in PRICE if r.enabled}
    slots = []
    t = start
    while t < end:
        slots.append(t)
        t += SLOT
    out: dict[tuple[str, str], list[float | None]] = {}
    for site in fleet.sites:
        for gw in site.gateways:
            for dev in gw.devices:
                row: list[float | None] = []
                for t in slots:
                    cands: list[tuple[int, float, str]] = []
                    for r in SCHEDULE:
                        if ref_schedule_active(r, t) and ref_matches(r.sites, r.tags, site.code, dev):
                            cands.append((r.priority, ref_level(dev, r.preset, r.pct), r.name))
                    for r in PRICE:
                        tier = price_tiers.get(r.name, {}).get(t.replace(minute=0))
                        if tier is not None and ref_matches(r.sites, r.tags, site.code, dev):
                            cands.append(
                                (r.priority, ref_level(dev, tier.preset, tier.pct), f"{r.name} ≤{tier.max_price:g}")
                            )
                    if not cands:
                        row.append(None)
                        continue
                    top = max(c[0] for c in cands)
                    best = min((c for c in cands if c[0] == top), key=lambda c: (c[1], c[2]))
                    row.append(best[1])
                out[(site.code, dev.name)] = row
    return out


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--record", action="store_true", help="re-record the 7-day price file")
    args = ap.parse_args()
    prices = await load_prices(args.record)
    start = day_hours(FIRST)[0]
    end = start + timedelta(days=DAYS)
    assert prices[0][0] == start and len(prices) == DAYS * 24
    fleet = sim_fleet(10, 35)
    t0 = datetime.now(UTC)
    plan = build_plan(fleet, SCHEDULE, start, end, [HOLIDAY], extra=price_windows(PRICE, prices))
    build_s = (datetime.now(UTC) - t0).total_seconds()
    ref = reference(prices, start, end)
    mismatches: list[dict[str, Any]] = []
    limited = 0
    levels: Counter[float] = Counter()
    for key, row in ref.items():
        segs = plan.get(key, [])
        for i, want in enumerate(row):
            t = start + i * SLOT
            got = setpoint_at(segs, t)
            if got is not None:
                limited += 1
                levels[got] += 1
            if got != want:
                mismatches.append({"device": "/".join(key), "t": t.isoformat(), "plan": got, "ref": want})
    slots = sum(len(r) for r in ref.values())
    price_list = [p for _, p in prices]
    out = {
        "prices": {
            "file": str(PRICES.relative_to(ROOT)),
            "hours": len(prices),
            "min": min(price_list),
            "max": max(price_list),
            "hours_le_0": sum(p <= 0 for p in price_list),
        },
        "fleet_devices": len(ref),
        "slots_compared": slots,
        "slots_limited": limited,
        "setpoint_histogram": {f"{k:g}": v for k, v in sorted(levels.items())},
        "mismatches": len(mismatches),
        "mismatch_examples": mismatches[:10],
        "build_plan_s": round(build_s, 3),
    }
    winners = {seg.rule.split(" ≤")[0] for segs in plan.values() for seg in segs}
    enabled = {r.name for r in SCHEDULE if r.enabled} | {r.name for r in PRICE if r.enabled}
    out["rules_never_winning"] = sorted(enabled - winners)
    out["pass"] = out["mismatches"] == 0 and limited > 0 and not out["rules_never_winning"]
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if args.json:
        args.json.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    sys.exit(0 if out["pass"] else 1)


if __name__ == "__main__":
    asyncio.run(main())
