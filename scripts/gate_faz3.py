#!/usr/bin/env python3
"""Phase 3 gate: web UI against the simulator, end to end through the real processes.

Starts `sunowl sim` (examples/fleet.example.yaml, 127.0.0.1 only), `sunowl collect`, `sunowl api` and
`vite preview` on a fresh database, then:
  1. Playwright smoke: login -> fleet -> site -> inverter -> charts (+ screenshots in docs/screens/);
  2. first contentful paint of login and fleet pages (<= 2 s);
  3. Lighthouse performance on the fleet page, mobile (default) and desktop presets (>= 80 on mobile).

Usage: uv run python scripts/gate_faz3.py [--json evals/faz3_gate.json] [--warmup 40]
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
from pathlib import Path
from typing import Any

import asyncpg
import httpx

from sunowl.db.engine import database_url
from sunowl.db.writer import plain_dsn

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "apps" / "web"
FLEET = ROOT / "examples" / "fleet.example.yaml"
SCREENS = ROOT / "docs" / "screens"
EMAIL, PW = "gate@demo.io", "gate-password-1"
API_PORT, WEB_PORT = 18000, 14173
CHROME = "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome"


async def fresh_db(url: str) -> str:
    base, name = url.rsplit("/", 1)
    db = f"{name}_gate3"
    admin = await asyncpg.connect(plain_dsn(f"{base}/postgres"))
    try:
        await admin.execute(f"DROP DATABASE IF EXISTS {db} WITH (FORCE)")
        await admin.execute(f"CREATE DATABASE {db}")
    finally:
        await admin.close()
    return f"{base}/{db}"


def run(cmd: list[str], env: dict[str, str], cwd: Path = ROOT, timeout: float = 300) -> str:
    r = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} failed: {r.stderr[-800:]}")
    return r.stdout


def lighthouse(url: str, cookie: str, preset: str | None, env: dict[str, str], out: Path) -> dict[str, Any]:
    cmd = [
        "pnpm", "exec", "lighthouse", url, "--quiet", "--output=json", f"--output-path={out}",
        "--only-categories=performance", "--chrome-flags=--headless=new --no-sandbox",
        f"--extra-headers={json.dumps({'Cookie': f'sunowl_access={cookie}'})}",
    ]  # fmt: skip
    if preset:
        cmd.append(f"--preset={preset}")
    run(cmd, {**env, "CHROME_PATH": CHROME}, cwd=WEB, timeout=240)
    rep = json.loads(out.read_text())
    audits = rep["audits"]
    return {
        "score": round(rep["categories"]["performance"]["score"] * 100),
        "fcp_ms": round(audits["first-contentful-paint"]["numericValue"]),
        "lcp_ms": round(audits["largest-contentful-paint"]["numericValue"]),
        "tbt_ms": round(audits["total-blocking-time"]["numericValue"]),
        "cls": round(audits["cumulative-layout-shift"]["numericValue"], 3),
        "final_url": rep.get("finalDisplayedUrl") or rep.get("finalUrl"),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    ap.add_argument("--warmup", type=float, default=40)
    a = ap.parse_args()

    db = asyncio.run(fresh_db(database_url(None)))
    env = {**os.environ, "SUNOWL_DATABASE_URL": db, "SUNOWL_API": f"http://127.0.0.1:{API_PORT}"}
    env["SUNOWL_JWT_SECRET"] = "gate3-" + "x" * 32
    uv = ["uv", "run", "sunowl"]
    run([*uv, "db", "upgrade"], env)
    run([*uv, "config", "sync", "--config", str(FLEET)], env)
    run([*uv, "user", "add", "--email", EMAIL, "--org", "demo", "--password", PW], env)
    run(["pnpm", "build"], env, cwd=WEB)
    SCREENS.mkdir(parents=True, exist_ok=True)

    procs: list[subprocess.Popen[bytes]] = []
    logs = ROOT / "data" / "gate3"
    logs.mkdir(parents=True, exist_ok=True)

    def start(cmd: list[str], name: str, cwd: Path = ROOT) -> None:
        f = (logs / f"{name}.log").open("wb")
        procs.append(
            subprocess.Popen(cmd, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        )

    result: dict[str, Any] = {}
    try:
        start([*uv, "sim", "--config", str(FLEET), "--start", "2026-06-21T11:00:00+03:00", "--speed", "60"], "sim")
        time.sleep(3)
        start([*uv, "collect", "--config", str(FLEET)], "collect")
        start([*uv, "api", "--port", str(API_PORT)], "api")
        start(["pnpm", "exec", "vite", "preview", "--port", str(WEB_PORT), "--strictPort"], "web", cwd=WEB)
        time.sleep(a.warmup)
        base = f"http://127.0.0.1:{WEB_PORT}"
        smoke = json.loads(
            run(["node", "e2e/smoke.cjs", base, str(SCREENS), EMAIL, PW], env, cwd=WEB).strip().splitlines()[-1]
        )
        r = httpx.post(f"http://127.0.0.1:{API_PORT}/auth/login", json={"email": EMAIL, "password": PW})
        r.raise_for_status()
        cookie = r.cookies["sunowl_access"]
        tmp = logs / "lh.json"
        mobile = lighthouse(f"{base}/", cookie, None, env, tmp)
        desktop = lighthouse(f"{base}/", cookie, "desktop", env, tmp)
        paints = [p.get("fcp_ms") for p in (smoke.get("login_paint") or {}, smoke.get("overview_paint") or {})]
        result = {
            "smoke_ok": smoke["ok"],
            "smoke_errors": smoke["errors"],
            "steps_ms": smoke["steps"],
            "login_paint": smoke.get("login_paint"),
            "overview_paint": smoke.get("overview_paint"),
            "overview_power": smoke.get("overview_power"),
            "lighthouse_mobile": mobile,
            "lighthouse_desktop": desktop,
        }
        result["passed"] = bool(
            smoke["ok"]
            and mobile["score"] >= 80
            and mobile["fcp_ms"] <= 2000  # simulated slow-4G mobile first paint
            and mobile["final_url"].rstrip("/") == base  # stayed on the fleet page (cookie accepted)
            and all(p is not None and p <= 2000 for p in paints)
        )
    finally:
        for p in procs:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(p.pid, signal.SIGTERM)
        for p in procs:
            with contextlib.suppress(subprocess.TimeoutExpired):
                p.wait(timeout=10)

    text = json.dumps(result, indent=2, ensure_ascii=False)
    print(text)
    if a.json:
        Path(a.json).write_text(text + "\n")
    sys.exit(0 if result.get("passed") else 1)


if __name__ == "__main__":
    main()
