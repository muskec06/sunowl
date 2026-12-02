#!/usr/bin/env python3
"""Phase 4 gate: safe control against the simulator, through the real processes.

Starts `sunowl sim` (examples/fleet.example.yaml: 10 sites x 35 inverters, 127.0.0.1 only, real-time
clock at noon), `sunowl collect` (with the command runner + keepalive) and `sunowl api` on a fresh
database, then:
  1. unauthorised commands are refused (no login, viewer, self-approval, operator approval, other org);
  2. 350 inverters to 30% (dynamic): one site-wide command per site, approved by a second person;
     all verified (read-back + power ceiling) within 90 s; broadcast send + read-back within 10 s;
  3. keepalive holds the limit beyond the inverter timeout (120 s);
  4. collector killed (SIGKILL): every inverter returns to 100% by itself after the timeout;
  5. audit log complete for every command (requested -> approved -> queued -> sent -> verified).

Usage: uv run python scripts/gate_faz4.py [--json evals/faz4_gate.json]
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import asyncpg
import httpx

from sunowl.db.engine import database_url
from sunowl.db.writer import plain_dsn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_faz3 import run

ROOT = Path(__file__).resolve().parent.parent
FLEET = ROOT / "examples" / "fleet.example.yaml"
API_PORT, CTL_PORT = 18000, 15000
PW = "gate-password-1"
USERS = {"admin": "gate@demo.io", "admin2": "admin2@demo.io", "operator": "op@demo.io", "viewer": "v@demo.io"}
PCT = 30
TIMEOUT_S = 120  # ABB reg 504 = 2 min (sim default) = ControlPolicy.dynamic_timeout_s


async def fresh_db(url: str, suffix: str) -> str:
    base, name = url.rsplit("/", 1)
    db = f"{name}{suffix}"
    admin = await asyncpg.connect(plain_dsn(f"{base}/postgres"))
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)")
        await admin.execute(f"CREATE DATABASE {db}")
    finally:
        await admin.close()
    return f"{base}/{db}"


async def truth() -> dict[str, dict[str, Any]]:
    """Simulator ground truth per device ("GW/slave"), over the fault-control port."""
    reader, writer = await asyncio.open_connection("127.0.0.1", CTL_PORT, limit=1 << 24)
    try:
        writer.write(b'{"op": "truth"}\n')
        await writer.drain()
        data = json.loads(await reader.readline())["truth"]["gateways"]
    finally:
        writer.close()
    return {f"{gw}/{slave}": v for gw, devs in data.items() for slave, v in devs.items()}


def limits(t: dict[str, dict[str, Any]]) -> list[float]:
    return [float(v["active_power_limit_pct"]) for v in t.values()]


def ts(s: str) -> float:
    return datetime.fromisoformat(s).timestamp()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--warmup", type=float, default=20)
    a = ap.parse_args()

    db = asyncio.run(fresh_db(database_url(None), "_gate4"))
    env = {**os.environ, "SUNOWL_DATABASE_URL": db, "SUNOWL_JWT_SECRET": "gate4-" + "x" * 32}
    uv = ["uv", "run", "sunowl"]
    run([*uv, "db", "upgrade"], env)
    run([*uv, "config", "sync", "--config", str(FLEET)], env)
    for role, email in USERS.items():
        run([*uv, "user", "add", "--email", email, "--org", "demo", "--role", role.rstrip("2"), "--password", PW], env)
    run([*uv, "user", "add", "--email", "z@zz.io", "--org", "zz", "--password", PW], env)

    logs = ROOT / "data" / "gate4"
    logs.mkdir(parents=True, exist_ok=True)
    procs: dict[str, subprocess.Popen[bytes]] = {}

    def start(cmd: list[str], name: str) -> None:
        f = (logs / f"{name}.log").open("wb")
        procs[name] = subprocess.Popen(
            cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT, start_new_session=True
        )

    def kill(name: str, sig: int = signal.SIGTERM) -> None:
        p = procs.get(name)
        if p is not None and p.poll() is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, sig)
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.wait(timeout=15)

    result: dict[str, Any] = {}
    checks: dict[str, bool] = {}
    try:
        start([*uv, "sim", "--config", str(FLEET), "--start", "2026-06-21T12:00:00+03:00", "--speed", "1"], "sim")
        time.sleep(3)
        start([*uv, "collect", "--config", str(FLEET)], "collect")
        start([*uv, "api", "--port", str(API_PORT)], "api")
        time.sleep(a.warmup)
        base = f"http://127.0.0.1:{API_PORT}"
        c: dict[str, httpx.Client] = {}
        for role, email in [*USERS.items(), ("zz", "z@zz.io")]:
            c[role] = httpx.Client(base_url=base, timeout=30)
            c[role].post("/auth/login", json={"email": email, "password": PW}).raise_for_status()
        sites = c["operator"].get("/sites").json()
        assert len(sites) == 10, sites

        # 1. refusals
        body = {"cmd_type": "set_power", "target": {"site_id": sites[0]["id"]}, "pct": PCT}
        probe = c["operator"].post("/commands", json=body).json()
        refusals = {
            "no_login": httpx.post(f"{base}/commands", json=body).status_code == 401,
            "viewer_create": c["viewer"].post("/commands", json=body).status_code == 403,
            "operator_approve": c["operator"].post(f"/commands/{probe['id']}/approve").status_code == 403,
            "other_org_create": c["zz"].post("/commands", json=body).status_code == 404,
            "other_org_approve": c["zz"].post(f"/commands/{probe['id']}/approve").status_code == 404,
        }
        own = c["admin"].post("/commands", json=body).json()
        refusals["self_approve"] = c["admin"].post(f"/commands/{own['id']}/approve").status_code == 403
        for x in (probe, own):
            c["admin"].post(f"/commands/{x['id']}/cancel").raise_for_status()
        before = limits(asyncio.run(truth()))
        refusals["no_device_change"] = all(v == 100 for v in before)
        checks["refusals"] = all(refusals.values())
        result["refusals"] = refusals

        # 2. 350 inverters to 30 %
        ids = [
            c["operator"].post("/commands", json=body | {"target": {"site_id": s["id"]}}).json()["id"] for s in sites
        ]
        t0 = time.time()
        for i in ids:
            c["admin"].post(f"/commands/{i}/approve").raise_for_status()
        done: dict[int, dict[str, Any]] = {}
        while len(done) < len(ids) and time.time() - t0 < 180:
            for i in ids:
                if i not in done:
                    cmd = c["viewer"].get(f"/commands/{i}").json()
                    if cmd["status"] in ("verified", "partial", "failed", "expired"):
                        done[i] = cmd | {"_done_s": time.time() - t0}
            time.sleep(0.5)
        t_all = max(d["_done_s"] for d in done.values()) if len(done) == len(ids) else None
        devices = [r for d in done.values() for r in (d["result"] or {}).get("devices", {}).values()]
        audit = c["admin"].get("/audit", params={"action": "command.", "limit": 500}).json()["items"]
        by_cmd: dict[int, dict[str, Any]] = {}
        for e in audit:
            by_cmd.setdefault(int(e["target"].split(":")[1]), {})[e["action"]] = e
        send_s = [
            ts(by_cmd[i]["command.sent"]["ts"])
            - ts(by_cmd[i]["command.approved"]["ts"])
            + max(float(r.get("readback_s") or 0) for r in (done[i]["result"] or {}).get("devices", {}).values())
            for i in ids
            if i in done and "command.sent" in by_cmd.get(i, {})
        ]
        tr = asyncio.run(truth())
        lim = limits(tr)
        nominal_w = 27_600
        result["curtail"] = {
            "commands": len(ids),
            "statuses": sorted({d["status"] for d in done.values()}),
            "devices": len(devices),
            "devices_ok": sum(1 for r in devices if r["ok"]),
            "broadcast": sum(1 for r in devices if r.get("broadcast")),
            "verify_all_s": None if t_all is None else round(t_all, 1),
            "send_max_s": round(max(send_s), 2) if send_s else None,
            "truth_limit_max_pct": max(lim),
            "truth_power_max_w": round(max(float(v["ac_power_w"]) for v in tr.values()), 1),
            "truth_power_sum_kw": round(sum(float(v["ac_power_w"]) for v in tr.values()) / 1000, 1),
        }
        checks["curtail_350_verified_90s"] = bool(
            t_all is not None and t_all <= 90 and len(devices) == 350 and all(r["ok"] for r in devices)
        )
        checks["broadcast_send_10s"] = bool(send_s and max(send_s) <= 10 and result["curtail"]["broadcast"] == 350)
        checks["truth_at_limit"] = max(lim) <= PCT + 0.5 and all(
            float(v["ac_power_w"]) <= nominal_w * (PCT / 100 + 0.02) for v in tr.values()
        )

        # 3. keepalive holds past the inverter timeout
        hold_until = t0 + (t_all or 0) + TIMEOUT_S + 30
        while time.time() < hold_until:
            time.sleep(5)
        lim = limits(asyncio.run(truth()))
        cur = c["viewer"].get("/curtailments").json()
        result["keepalive"] = {
            "held_s": round(time.time() - t0 - (t_all or 0), 1),
            "truth_limit_max_pct": max(lim),
            "curtailments": len(cur),
            "failures": sum(r["failures"] for r in cur),
        }
        checks["keepalive_holds"] = max(lim) <= PCT + 0.5 and len(cur) == 350

        # 4. kill the collector: inverters fall back to 100 % on their own
        t_kill = time.time()
        kill("collect", signal.SIGKILL)
        first_rise = all_full = None
        while time.time() - t_kill < TIMEOUT_S + 120:
            lim = limits(asyncio.run(truth()))
            if first_rise is None and max(lim) > PCT + 0.5:
                first_rise = time.time() - t_kill
            if min(lim) >= 100:
                all_full = time.time() - t_kill
                break
            time.sleep(2)
        result["fallback"] = {
            "first_rise_s": None if first_rise is None else round(first_rise, 1),
            "all_100_s": None if all_full is None else round(all_full, 1),
            "truth_limit_min_pct": min(lim),
        }
        # nothing rises before the timeout (minus the last keepalive refresh age, <= timeout/2)
        checks["fallback_after_timeout"] = bool(
            all_full is not None and first_rise is not None and first_rise >= TIMEOUT_S / 2 - 5
        )

        # 5. audit complete
        chain = ["command.requested", "command.approved", "command.queued", "command.sent", "command.verified"]
        audit = c["admin"].get("/audit", params={"action": "command.", "limit": 500}).json()["items"]
        seq: dict[int, list[dict[str, Any]]] = {}
        for e in reversed(audit):
            seq.setdefault(int(e["target"].split(":")[1]), []).append(e)
        ok_chain = [
            [e["action"] for e in seq.get(i, [])] == chain
            and seq[i][0]["actor"] == USERS["operator"]
            and seq[i][1]["actor"] == USERS["admin"]
            for i in ids
        ]
        cancelled = all([e["action"] for e in seq.get(x["id"], [])][-1] == "command.cancelled" for x in (probe, own))
        result["audit"] = {"commands_complete": sum(ok_chain), "refused_logged_as_cancelled": cancelled}
        checks["audit_complete"] = all(ok_chain) and cancelled
        for cl in c.values():
            cl.close()
    finally:
        for name in list(procs):
            kill(name)

    result["checks"] = checks
    result["passed"] = bool(checks) and all(checks.values())
    text = json.dumps(result, indent=2, ensure_ascii=False)
    print(text)
    if a.json:
        Path(a.json).write_text(text + "\n")
    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
