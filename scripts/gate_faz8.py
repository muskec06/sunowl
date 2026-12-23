#!/usr/bin/env python3
"""Phase 8 gate: one mixed-brand simulated site through the real processes (sim, collect, api).

Site GES01 (127.0.0.1 only): GW1 5 x ABB TRIO + Janitza grid meter + irradiance sensor, GW2 5 x SunSpec,
GW3 4 x Huawei SUN2000, GW4 4 x Sungrow SG CX, GW5 2 x Solis + 2 x Growatt + 2 x GoodWe on one line.
Checks:
  1. every device online; each inverter's API power within 3 % (or 300 W) of the simulator truth;
     normalized points present for every brand; site power = inverter sum, meter export ~ sum x 0.985;
  2. a site-wide 40 % dynamic command: every brand with a documented dynamic limit verified (ABB, SunSpec, Huawei,
     Sungrow, Solis, Growatt), GoodWe (monitoring only) refused per device -> "partial";
     meter and sensor never targeted; then Growatt 60 % permanent and a site reset;
  3. a Huawei grid-loss fault shows up as an alarm with the vendor label;
  4. screens' endpoints answer for the mixed site (devices, detail, power history, strings, alarms,
     analytics after a rollup, PDF report).

Usage: uv run python scripts/gate_faz8.py [--json evals/faz8_gate.json]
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
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import yaml

from sunowl.core.models import Device, Fleet, Gateway, Org, Site
from sunowl.db.engine import database_url
from sunowl.sim.faults import send_command

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate_faz3 import run
from gate_faz4 import fresh_db

ROOT = Path(__file__).resolve().parent.parent
API_PORT, CTL_PORT, BASE_PORT = 18080, 15080, 15180
PW = "gate-password-1"
USERS = {"admin": "gate@demo.io", "admin2": "admin2@demo.io", "operator": "op@demo.io", "viewer": "v@demo.io"}
PCT = 40
DYNAMIC_OK = {"abb_trio_gt05", "sunspec_sim", "huawei_sun2000", "sungrow_sg_cx", "solis_3p", "growatt_max"}
REFUSED = {"goodwe_dt"}


def mixed_fleet() -> Fleet:
    def inv(gw: int, slave: int, profile: str, kw: float) -> Device:
        return Device(name=f"GES01-G{gw}-{slave:02d}", slave_id=slave, profile=profile, nominal_kw=kw)

    gws = {
        1: [inv(1, s, "abb_trio_gt05", 27.6) for s in range(11, 16)]
        + [
            Device(name="GES01-METER", slave_id=200, profile="janitza_umg", kind="meter"),
            Device(name="GES01-IRR", slave_id=201, profile="irradiance_sensor", kind="weather"),
        ],
        2: [inv(2, s, "sunspec_sim", 27.6) for s in range(1, 6)],
        3: [inv(3, s, "huawei_sun2000", 100) for s in range(1, 5)],
        4: [inv(4, s, "sungrow_sg_cx", 110) for s in range(1, 5)],
        5: [inv(5, 1, "solis_3p", 50), inv(5, 2, "solis_3p", 50), inv(5, 3, "growatt_max", 50),
            inv(5, 4, "growatt_max", 50), inv(5, 5, "goodwe_dt", 50), inv(5, 6, "goodwe_dt", 50)],
    }  # fmt: skip
    gateways = tuple(
        Gateway(code=f"GES01-GW{n}", host="127.0.0.1", port=BASE_PORT + n, devices=tuple(d)) for n, d in gws.items()
    )
    kw = sum(d.nominal_kw for g in gateways for d in g.devices)
    # simulator on 127.0.0.1 only, so writes are allowed (D-090)
    # no lat/lon: the alarm engine's night test would use the real clock
    site = Site(
        code="GES01",
        name="GES 01 karışık (sim)",
        installed_kw=kw,
        dc_kwp=round(kw * 1.12, 1),
        writes=True,
        gateways=gateways,
    )
    return Fleet(org=Org(id="demo", name="Demo Org"), sites=(site,))


async def truth() -> dict[str, dict[str, Any]]:
    r = await send_command({"op": "truth"}, port=CTL_PORT)
    return {f"{gw}/{slave}": v for gw, devs in r["truth"]["gateways"].items() for slave, v in devs.items()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--warmup", type=float, default=30)
    a = ap.parse_args()
    t_start = time.time()
    fleet = mixed_fleet()
    logs = ROOT / "data" / "gate8"
    logs.mkdir(parents=True, exist_ok=True)
    cfg = logs / "fleet.yaml"
    cfg.write_text(yaml.safe_dump(fleet.model_dump(mode="json", exclude_defaults=True), sort_keys=False))
    kinds = {
        f"{g.code}/{d.slave_id}": (d.profile, d.kind, d.nominal_kw) for g in fleet.sites[0].gateways for d in g.devices
    }

    db = asyncio.run(fresh_db(database_url(None), "_gate8"))
    env = {**os.environ, "SUNOWL_DATABASE_URL": db, "SUNOWL_JWT_SECRET": "gate8-" + "x" * 32}
    uv = ["uv", "run", "sunowl"]
    run([*uv, "db", "upgrade"], env)
    run([*uv, "config", "sync", "--config", str(cfg)], env)
    for role, email in USERS.items():
        run([*uv, "user", "add", "--email", email, "--org", "demo", "--role", role.rstrip("2"), "--password", PW], env)
    procs: dict[str, subprocess.Popen[bytes]] = {}

    def start(cmd: list[str], name: str) -> None:
        f = (logs / f"{name}.log").open("wb")
        procs[name] = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT,
                                       start_new_session=True)  # fmt: skip

    def stop_all() -> None:
        for p in procs.values():
            if p.poll() is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(p.pid, signal.SIGTERM)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    p.wait(timeout=15)

    result: dict[str, Any] = {"devices": len(kinds)}
    checks: dict[str, bool] = {}
    try:
        start([*uv, "sim", "--config", str(cfg), "--start", "2026-06-21T12:00:00+03:00", "--speed", "1",
               "--control-port", str(CTL_PORT)], "sim")  # fmt: skip
        time.sleep(3)
        start([*uv, "collect", "--config", str(cfg)], "collect")
        start([*uv, "api", "--port", str(API_PORT)], "api")
        time.sleep(a.warmup)
        base = f"http://127.0.0.1:{API_PORT}"
        c: dict[str, httpx.Client] = {}
        for role, email in USERS.items():
            c[role] = httpx.Client(base_url=base, timeout=30)
            c[role].post("/auth/login", json={"email": email, "password": PW}).raise_for_status()
        v = c["viewer"]
        site_id = v.get("/sites").json()[0]["id"]

        # 1. data
        devs = v.get(f"/sites/{site_id}/devices").json()
        tr = asyncio.run(truth())
        by_key = {f"{d['gateway']}/{d['slave_id']}": d for d in devs}
        offline = sorted(k for k, d in by_key.items() if d["status"] != "online")
        power_err: dict[str, float] = {}
        missing: dict[str, list[str]] = {}
        for key, (_profile, kind, kw) in kinds.items():
            d = v.get(f"/devices/{by_key[key]['id']}").json()
            lv = d.get("last_values") or {}
            need = (
                ["ac_power_w", "energy_total_wh", "frequency_hz"]
                if kind == "inverter"
                else ["ac_power_w", "energy_export_wh"]
                if kind == "meter"
                else ["irradiance_w_m2"]
            )
            if miss := [n for n in need if lv.get(n) is None]:
                missing[key] = miss
            if kind == "inverter" and lv.get("ac_power_w") is not None:
                t = float(tr[key]["ac_power_w"])
                power_err[key] = abs(float(lv["ac_power_w"]) - t) / max(t, 10_000 * kw / 1000)
        summ = v.get(f"/sites/{site_id}/summary").json()
        inv_sum = sum(float(tr[k]["ac_power_w"]) for k, x in kinds.items() if x[1] == "inverter")
        result["data"] = {
            "offline": offline,
            "missing_points": missing,
            "power_err_max_pct": round(100 * max(power_err.values()), 2) if power_err else None,
            "site_power_kw": round(summ["power_w"] / 1000, 1),
            "truth_power_kw": round(inv_sum / 1000, 1),
            "export_kw": None if summ.get("export_w") is None else round(summ["export_w"] / 1000, 1),
            "irradiance_w_m2": summ.get("irradiance_w_m2"),
        }
        checks["all_online"] = not offline
        checks["points_per_brand"] = not missing
        checks["power_within_3pct"] = bool(power_err) and max(power_err.values()) <= 0.03
        checks["site_power_is_inverter_sum"] = abs(summ["power_w"] - inv_sum) <= 0.03 * inv_sum
        checks["meter_export"] = summ.get("export_w") is not None and abs(summ["export_w"] - 0.985 * inv_sum) <= (
            0.03 * inv_sum
        )

        # 2. control
        def wait(cmd_id: int) -> dict[str, Any]:
            t0 = time.time()
            while time.time() - t0 < 120:
                cmd = v.get(f"/commands/{cmd_id}").json()
                if cmd["status"] in ("verified", "partial", "failed", "expired"):
                    return cmd | {"_s": round(time.time() - t0, 1)}
                time.sleep(0.5)
            return cmd

        def command(body: dict[str, Any]) -> dict[str, Any]:
            x = c["operator"].post("/commands", json=body).json()
            if x["status"] == "requested":  # site-wide commands need a second person; device targets auto-approve
                c["admin2"].post(f"/commands/{x['id']}/approve").raise_for_status()
            return wait(x["id"])

        def outcome(cmd: dict[str, Any]) -> dict[str, tuple[bool, str | None]]:
            res = (cmd.get("result") or {}).get("devices", {})
            ids = {d["id"]: f"{d['gateway']}/{d['slave_id']}" for d in devs}
            return {ids[int(i)]: (r["ok"], r.get("error")) for i, r in res.items()}

        dyn = command({"cmd_type": "set_power", "target": {"site_id": site_id}, "pct": PCT, "mode": "dynamic"})
        out = outcome(dyn)
        time.sleep(3)
        tr = asyncio.run(truth())
        lim = {k: float(tr[k]["active_power_limit_pct"]) for k in out}
        ok_brands = {kinds[k][0] for k, (ok, _) in out.items() if ok}
        refused = {kinds[k][0]: err for k, (ok, err) in out.items() if not ok}
        result["control_dynamic"] = {
            "status": dyn["status"],
            "seconds": dyn.get("_s"),
            "targets": len(out),
            "ok_brands": sorted(ok_brands),
            "refused": refused,
            "limits_ok": all(abs(lim[k] - PCT) < 0.6 for k, (ok, _) in out.items() if ok),
        }
        checks["dynamic_capable_verified"] = ok_brands == DYNAMIC_OK and result["control_dynamic"]["limits_ok"]
        checks["dynamic_refused_per_device"] = set(refused) == REFUSED and dyn["status"] == "partial"
        checks["meter_sensor_not_targeted"] = all(kinds[k][1] == "inverter" for k in out)
        growatt = [d["id"] for d in devs if kinds[f"{d['gateway']}/{d['slave_id']}"][0] == "growatt_max"]
        perm = command({"cmd_type": "set_power", "target": {"devices": growatt}, "pct": 60, "mode": "permanent"})
        reset = command({"cmd_type": "reset_power", "target": {"site_id": site_id}})
        t0 = time.time()
        while True:  # ABB ramps back to 100 % (sim ramp register), the others step
            tr = asyncio.run(truth())
            not_full = sorted(
                k for k, x in kinds.items() if x[1] == "inverter" and x[0] != "goodwe_dt"
                and float(tr[k]["active_power_limit_pct"]) < 99.5
            )  # fmt: skip
            if not not_full or time.time() - t0 > 120:
                break
            time.sleep(2)
        result["reset_back_s"] = round(time.time() - t0, 1)
        result["control_followup"] = {"growatt_permanent": perm["status"], "reset": reset["status"],
                                      "not_back_to_100": not_full}  # fmt: skip
        checks["growatt_permanent_verified"] = perm["status"] == "verified"
        checks["reset_all_back_to_100"] = not not_full

        # 3. vendor alarm
        asyncio.run(send_command({"op": "inject", "kind": "alarm", "gateway": "GES01-GW3", "slave": 2,
                                  "code": 2032}, port=CTL_PORT))  # fmt: skip
        alarm = None
        t0 = time.time()
        while time.time() - t0 < 60 and alarm is None:
            time.sleep(2)
            items = v.get("/alarms", params={"site_id": site_id}).json()["items"]
            alarm = next((x for x in items if "Şebeke kaybı" in (x.get("message") or "")), None)
        result["alarm"] = None if alarm is None else {"code": alarm.get("code"), "message": alarm.get("message"),
                                                      "after_s": round(time.time() - t0, 1)}  # fmt: skip
        checks["vendor_alarm_label"] = alarm is not None

        # 4. screens
        run([*uv, "rollup"], env)
        today = datetime.now(ZoneInfo("Europe/Istanbul")).date().isoformat()
        some = {kinds[f"{d['gateway']}/{d['slave_id']}"][0]: d["id"] for d in devs}
        now = datetime.now(ZoneInfo("UTC"))
        win = {"from": (now - timedelta(hours=1)).isoformat(), "to": now.isoformat()}
        series = {
            p: v.get(f"/devices/{i}/series", params={"point": "ac_power_w", **win}).status_code for p, i in some.items()
        }
        endpoints = {
            "summary": v.get(f"/sites/{site_id}/summary").status_code,
            "power": v.get(f"/sites/{site_id}/power", params=win).status_code,
            "gateways": v.get(f"/sites/{site_id}/gateways").status_code,
            "strings_huawei": v.get("/profiles/huawei_sun2000/strings").status_code,
            "enums_sungrow": v.get("/profiles/sungrow_sg_cx/enums").status_code,
            "analytics_sites": v.get("/analytics/sites", params={"start": today, "end": today}).status_code,
            "analytics_energy": v.get("/analytics/energy", params={"start": today, "end": today}).status_code,
            "report_pdf": v.get(
                f"/reports/site/{site_id}", params={"start": today, "end": today, "format": "pdf"}
            ).status_code,
            "curtailments": v.get("/curtailments").status_code,
        }
        sites_day = v.get("/analytics/sites", params={"start": today, "end": today}).json()
        result["screens"] = {"endpoints": endpoints, "series": series, "site_day": sites_day}
        checks["screens_ok"] = all(s == 200 for s in [*endpoints.values(), *series.values()])
        checks["site_day_has_meter"] = bool(sites_day) and sites_day[0]["export_kwh"] is not None
    finally:
        stop_all()
    result["checks"] = checks
    result["pass"] = all(checks.values())
    result["wall_s"] = round(time.time() - t_start)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if a.json:
        Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    sys.exit(0 if result["pass"] else 1)


if __name__ == "__main__":
    main()
