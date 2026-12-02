#!/usr/bin/env python3
"""Phase 0 gate (one-off): start the 10x35 simulator in-process, read identity + fast blocks from every
inverter with a profile-driven pymodbus reader (one connection/queue per gateway, gateways in parallel),
and compare decoded values with simulator truth (f32 word order included).

Usage: uv run python scripts/gate_faz0.py [--sites 10] [--inverters 35] [--delay-ms 40] [--json out.json]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from datetime import UTC, datetime
from typing import Any

from pymodbus.client import AsyncModbusTcpClient

from sunowl.core.fleet import sim_fleet
from sunowl.drivers.codec import decode_block, identity_mismatches
from sunowl.drivers.profile import Group, Profile, load_profiles
from sunowl.sim.clock import ManualClock
from sunowl.sim.fleet import SimFleet

START = datetime(2026, 6, 21, 9, 30, tzinfo=UTC)


async def read_gateway(port: int, slaves: list[int], prof: Profile) -> dict[int, dict[str, Any]]:
    """Sequential reads on one gateway (single RS-485 line)."""
    out: dict[int, dict[str, Any]] = {}
    client = AsyncModbusTcpClient("127.0.0.1", port=port, timeout=3, retries=1)
    await client.connect()
    try:
        for slave in slaves:
            res: dict[str, Any] = {"values": {}, "errors": []}
            idregs: dict[tuple[int, int], int] = {}
            for ident in prof.identity:
                rr = await client.read_input_registers(prof.protocol_address(ident.address), count=1, device_id=slave)
                if not rr.isError():
                    idregs[(prof.fc_of(ident), ident.address)] = rr.registers[0]
            res["identity"] = identity_mismatches(prof, idregs)
            for b in prof.blocks:
                if b.group is not Group.FAST:
                    continue
                rr = await client.read_input_registers(prof.protocol_address(b.start), count=b.count, device_id=slave)
                if rr.isError():
                    res["errors"].append(f"block {b.name}: {rr}")
                    continue
                res["values"].update(decode_block(prof, b.start, prof.fc_of(b), list(rr.registers)))
            out[slave] = res
    finally:
        client.close()
    return out


def compare(got: dict[str, Any], truth: dict[str, Any]) -> list[str]:
    bad: list[str] = []
    for name, v in got.items():
        if name not in truth:
            continue
        t = truth[name]
        if isinstance(t, float):
            if v is None or not math.isclose(v, t, rel_tol=1e-6, abs_tol=1e-6):
                bad.append(f"{name}: {v} != {t}")
        elif v != t:
            bad.append(f"{name}: {v} != {t}")
    return bad


async def run(sites: int, inverters: int, delay_ms: float) -> dict[str, Any]:
    prof = load_profiles()["abb_trio_gt05"]
    fleet = sim_fleet(sites, inverters)
    clock = ManualClock(START)
    sf = SimFleet(fleet, clock, seed=1, delay_ms=delay_ms)
    ports = await sf.start(port_override=0)
    t0 = time.perf_counter()
    try:
        results = await asyncio.gather(
            *(read_gateway(ports[code], sorted(gw.devices), prof) for code, gw in sf.gateways.items())
        )
    finally:
        elapsed = time.perf_counter() - t0
        truth = sf.truth()["gateways"]
        await sf.stop()
    ok = 0
    failures: list[str] = []
    compared = 0
    for code, res in zip(sf.gateways, results, strict=True):
        for slave, r in res.items():
            mism = compare(r["values"], truth[code][str(slave)])
            compared += sum(1 for n in r["values"] if n in truth[code][str(slave)])
            problems = r["identity"] + r["errors"] + mism
            if problems:
                failures.append(f"{code}/{slave}: {'; '.join(problems)[:200]}")
            else:
                ok += 1
    total = fleet.device_count()
    max_conc = max(g.stats.max_concurrent for g in sf.gateways.values())
    return {
        "devices": total,
        "ok": ok,
        "failures": failures[:20],
        "values_compared": compared,
        "elapsed_s": round(elapsed, 2),
        "requests": sum(g.stats.requests for g in sf.gateways.values()),
        "max_concurrent_per_gateway": max_conc,
        "passed": ok == total and max_conc == 1,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sites", type=int, default=10)
    ap.add_argument("--inverters", type=int, default=35)
    ap.add_argument("--delay-ms", type=float, default=40)
    ap.add_argument("--json")
    a = ap.parse_args()
    res = asyncio.run(run(a.sites, a.inverters, a.delay_ms))
    print(json.dumps(res, indent=2, ensure_ascii=False))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2, ensure_ascii=False)
    raise SystemExit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
