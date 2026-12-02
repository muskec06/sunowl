#!/usr/bin/env python3
"""Phase 2 gate: API against live simulator data.

Starts the simulator fleet + collector + writer in-process, serves the API with uvicorn on a free
local port and checks:
  1. every endpoint x role (anon, viewer, operator, admin, other-org admin) returns the expected status;
  2. live stream latency over /ws for all devices: from the writer's NOTIFY (observed by a separate
     LISTEN connection in this process) to the WebSocket client receiving the delta. p95 must be <= 2 s.
     End-to-end (poll timestamp -> client) is reported for information.

Usage: uv run python scripts/gate_faz2.py [--sites 10] [--inverters 35] [--duration 60] [--json out.json]
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import socket
import time
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Any

import asyncpg
import httpx
import uvicorn
from websockets.asyncio.client import connect

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.auth import ACCESS_COOKIE
from sunowl.api.settings import Settings
from sunowl.bench import _local_fleet  # pyright: ignore[reportPrivateUsage]
from sunowl.collector.health import percentile
from sunowl.collector.poller import Reading
from sunowl.collector.service import Collector
from sunowl.core.fleet import sim_fleet
from sunowl.core.models import Org
from sunowl.db.engine import database_url, make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.sync import sync_fleet
from sunowl.db.writer import NOTIFY_CHANNEL, MeasurementWriter, plain_dsn
from sunowl.drivers.profile import load_profiles
from sunowl.sim.clock import SimClock
from sunowl.sim.fleet import SimFleet

PW = "gate-password-1"
START = datetime(2026, 6, 21, 7, 0, tzinfo=UTC)  # 10:00 Istanbul: power is rising
ROLES = ("anon", "viewer", "operator", "admin", "other")
OK, NA, FB, NF = 200, 401, 403, 404
ALL_OK = dict.fromkeys(ROLES, OK)
READ = {"anon": NA, "viewer": OK, "operator": OK, "admin": OK, "other": OK}
OWN_ORG = {"anon": NA, "viewer": OK, "operator": OK, "admin": OK, "other": NF}

# (method, path, json body, expected status per role)
MATRIX: list[tuple[str, str, dict[str, Any] | None, dict[str, int]]] = [
    ("GET", "/health", None, ALL_OK),
    ("GET", "/version", None, ALL_OK),
    ("GET", "/auth/me", None, READ),
    ("GET", "/sites", None, READ),
    ("GET", "/sites/{site}/summary", None, OWN_ORG),
    ("GET", "/sites/{site}/devices", None, OWN_ORG),
    ("GET", "/sites/{site}/gateways", None, OWN_ORG),
    ("GET", "/sites/{site}/power?from={t0}&to={t1}", None, OWN_ORG),
    ("GET", "/devices/{dev}", None, OWN_ORG),
    ("GET", "/devices/{dev}/setpoint", None, OWN_ORG),
    ("GET", "/devices/{dev}/series?point=ac_power_w&from={t0}&to={t1}", None, OWN_ORG),
    ("GET", "/devices/{dev}/series?point=x_pt100_c&from={t0}&to={t1}", None, OWN_ORG),
    ("GET", "/events?limit=10", None, READ),
    ("GET", "/profiles/abb_trio_gt05/enums", None, READ),
    ("GET", "/users", None, {"anon": NA, "viewer": FB, "operator": FB, "admin": OK, "other": OK}),
    ("GET", "/users/{viewer}", None, {"anon": NA, "viewer": OK, "operator": FB, "admin": OK, "other": NF}),
    (
        "PUT",
        "/users/{viewer}/role",
        {"role": "viewer"},
        {"anon": NA, "viewer": FB, "operator": FB, "admin": OK, "other": NF},
    ),
    ("GET", "/sites/999999/summary", None, {"anon": NA, "viewer": NF, "operator": NF, "admin": NF, "other": NF}),
]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def _fresh_db(url: str) -> str:
    base, name = url.rsplit("/", 1)
    db = f"{name}_gate2"
    admin = await asyncpg.connect(plain_dsn(f"{base}/postgres"))
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)")
        await admin.execute(f"CREATE DATABASE {db}")
    finally:
        await admin.close()
    return f"{base}/{db}"


async def check_matrix(http: httpx.AsyncClient, ids: dict[str, Any], tokens: dict[str, str | None]) -> list[str]:
    """Run every MATRIX row for every role (Bearer tokens, no cookies); return mismatches."""
    fails: list[str] = []
    for method, tmpl, body, expect in MATRIX:
        path = tmpl.format(**ids)
        for role in ROLES:
            tok = tokens[role]
            headers = {"Authorization": f"Bearer {tok}"} if tok else {}
            http.cookies.clear()
            r = await http.request(method, path, json=body, headers=headers)
            if r.status_code != expect[role]:
                fails.append(f"{method} {tmpl} [{role}] -> {r.status_code}, beklenen {expect[role]}")
            elif r.status_code >= 400 and "error" not in r.json():
                fails.append(f"{method} {tmpl} [{role}] hata gövdesi tek tip değil")
    return fails


async def login_tokens(http: httpx.AsyncClient, users: dict[str, str]) -> dict[str, str | None]:
    tokens: dict[str, str | None] = {"anon": None}
    for role, email in users.items():
        r = await http.post("/auth/login", json={"email": email, "password": PW})
        r.raise_for_status()
        tokens[role] = r.cookies[ACCESS_COOKIE]
    http.cookies.clear()
    return tokens


async def seed_users(s: Any, org_id: str) -> tuple[dict[str, str], dict[str, Any]]:
    """admin/operator/viewer in org_id + an admin in another org 'zz' (which must already have a fleet)."""
    users: dict[str, str] = {}
    ids: dict[str, Any] = {}
    for role in ("admin", "operator", "viewer"):
        u = await add_user(s, email=f"{role}@{org_id}.io", password=PW, org_id=org_id, role=role)
        users[role] = u.email
        ids[role] = u.id
    await add_user(s, email="admin@zz.io", password=PW, org_id="zz", role="admin")
    users["other"] = "admin@zz.io"
    return users, ids


class LiveProbe:
    """Correlates NOTIFY times with WebSocket deltas."""

    def __init__(self) -> None:
        self.notified: dict[int, list[float]] = defaultdict(list)
        self.api_lat: list[float] = []
        self.e2e_lat: list[float] = []
        self.deltas = 0
        self.devices_seen: set[int] = set()

    def on_notify(self, _c: Any, _p: int, _ch: str, payload: str) -> None:
        now = time.perf_counter()
        devs = json.loads(payload).get("devices")
        if isinstance(devs, list):
            for d in devs:
                self.notified[int(d)].append(now)

    async def client(self, url: str, cookie: str, sites: list[int], stop: asyncio.Event) -> None:
        consumed: dict[int, float] = {}
        async with connect(url, additional_headers={"Cookie": f"{ACCESS_COOKIE}={cookie}"}) as ws:
            await ws.send(json.dumps({"subscribe": sites}))
            snap = json.loads(await ws.recv())
            assert snap["type"] == "snapshot", snap
            while not stop.is_set():
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=0.5)
                except TimeoutError:
                    continue
                recv, wall = time.perf_counter(), datetime.now(UTC)
                msg = json.loads(raw)
                if msg.get("type") != "delta":
                    continue
                for key, fields in msg["devices"].items():
                    dev = int(key)
                    self.deltas += 1
                    self.devices_seen.add(dev)
                    pending = [t for t in self.notified.get(dev, []) if consumed.get(dev, 0.0) < t <= recv]
                    if pending:
                        self.api_lat.append(recv - min(pending))
                    consumed[dev] = recv
                    if fields.get("last_seen"):
                        self.e2e_lat.append((wall - datetime.fromisoformat(fields["last_seen"])).total_seconds())


async def run_gate(
    *, sites: int = 10, inverters: int = 35, duration_s: float = 60, warmup_s: float = 15, url: str | None = None
) -> dict[str, Any]:
    db = await _fresh_db(database_url(url))
    await asyncio.to_thread(upgrade, db)
    fleet = sim_fleet(sites, inverters)
    sim = SimFleet(fleet, SimClock(START, speed=60), seed=2, delay_ms=40)
    ports = await sim.start(port_override=0)
    fleet = _local_fleet(fleet, ports, fast_s=10)
    eng = make_engine(db)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, fleet)
        await sync_fleet(s, sim_fleet(1, 1).model_copy(update={"org": Org(id="zz", name="Other")}))
        users, ids = await seed_users(s, fleet.org.id)
    await eng.dispose()

    col = Collector(fleet, load_profiles())
    writer = MeasurementWriter(db, fleet.org.id)
    wq: asyncio.Queue[Reading] = asyncio.Queue()
    wtask = asyncio.create_task(writer.run(wq))

    async def pump() -> None:
        while True:
            wq.put_nowait(await col.readings.get())

    ptask = asyncio.create_task(pump())
    port = _free_port()
    settings = Settings(database_url=db, host="127.0.0.1", port=port, jwt_secret="gate-secret-" + "x" * 32)
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning"))
    stask = asyncio.create_task(server.serve())
    probe = LiveProbe()
    listener = await asyncpg.connect(plain_dsn(db))
    await listener.add_listener(NOTIFY_CHANNEL, probe.on_notify)
    result: dict[str, Any] = {"sites": sites, "inverters": inverters, "duration_s": duration_s}
    stop = asyncio.Event()
    try:
        while not server.started:  # noqa: ASYNC110 - uvicorn exposes only a flag
            await asyncio.sleep(0.05)
        base = f"http://127.0.0.1:{port}"
        col.start()
        async with httpx.AsyncClient(base_url=base) as http:
            tokens = await login_tokens(http, users)
            site_list = (await http.get("/sites", headers={"Authorization": f"Bearer {tokens['admin']}"})).json()
        site_ids = [int(x["id"]) for x in site_list]
        ids["site"] = site_ids[0]

        # live clients: one for the whole fleet, one per site
        ws_url = f"ws://127.0.0.1:{port}/ws"
        cookie = str(tokens["viewer"])
        clients = [asyncio.create_task(probe.client(ws_url, cookie, site_ids, stop))]
        clients += [asyncio.create_task(probe.client(ws_url, cookie, [sid], stop)) for sid in site_ids]
        async with connect(ws_url) as anon:  # no token -> 4401
            try:
                await anon.recv()
                anon_code = None
            except Exception:
                anon_code = anon.close_code
        await asyncio.sleep(warmup_s)
        probe.api_lat.clear()
        probe.e2e_lat.clear()
        t_meas = time.perf_counter()
        await asyncio.sleep(duration_s)
        stop.set()
        await asyncio.gather(*clients)

        conn = await asyncpg.connect(plain_dsn(db))
        try:
            ids["dev"] = await conn.fetchval("SELECT device_id FROM measurements ORDER BY ts DESC LIMIT 1")
            n_meas = int(await conn.fetchval("SELECT count(*) FROM measurements"))
        finally:
            await conn.close()
        now = datetime.now(UTC)
        ids["t0"] = (now - timedelta(hours=1)).isoformat().replace("+00:00", "Z")
        ids["t1"] = (now + timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
        async with httpx.AsyncClient(base_url=base, timeout=10) as http:
            fails = await check_matrix(http, ids, tokens)
        if anon_code != 4401:
            fails.append(f"/ws [anon] kapanış kodu {anon_code}, beklenen 4401")

        p95 = percentile(probe.api_lat, 95)
        result.update(
            measured_s=round(time.perf_counter() - t_meas, 1),
            measurements=n_meas,
            matrix_checks=len(MATRIX) * len(ROLES) + 1,
            matrix_failures=fails,
            ws_clients=len(clients),
            ws_devices_seen=len(probe.devices_seen),
            ws_deltas=probe.deltas,
            live_latency_p50_s=round(percentile(probe.api_lat, 50) or 0, 3),
            live_latency_p95_s=round(p95 or 0, 3),
            live_latency_max_s=round(max(probe.api_lat, default=0), 3),
            e2e_latency_p50_s=round(percentile(probe.e2e_lat, 50) or 0, 3),
            e2e_latency_p95_s=round(percentile(probe.e2e_lat, 95) or 0, 3),
        )
        result["passed"] = not fails and p95 is not None and p95 <= 2.0 and len(probe.devices_seen) == sites * inverters
    finally:
        stop.set()
        await listener.close()
        await col.stop()
        ptask.cancel()
        wtask.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await ptask
        with contextlib.suppress(asyncio.CancelledError):
            await wtask
        await writer.close()
        server.should_exit = True
        await stask
        await sim.stop()
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sites", type=int, default=10)
    ap.add_argument("--inverters", type=int, default=35)
    ap.add_argument("--duration", type=float, default=60)
    ap.add_argument("--json")
    a = ap.parse_args()
    res = asyncio.run(run_gate(sites=a.sites, inverters=a.inverters, duration_s=a.duration))
    out = json.dumps(res, indent=2, ensure_ascii=False)
    print(out)
    if a.json:
        with open(a.json, "w") as f:
            f.write(out + "\n")
    raise SystemExit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
