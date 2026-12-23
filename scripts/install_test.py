#!/usr/bin/env python3
"""Install test on a clean copy (Faz 9/02): the repository's tracked files only (no data/, no .env, no venv),
installed with scripts/install.sh --demo into Docker, then checked over HTTPS through Caddy, upgraded with
scripts/upgrade.sh, restored from the newest backup (scripts/restore.sh), re-installed (idempotent) and
torn down. Simulator only.

Needs Docker with network access to pull postgres/python/node/caddy images. Takes a few minutes (image builds).
Usage: uv run python scripts/install_test.py [--json evals/install_test.json] [--keep]
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx
import websockets

ROOT = Path(__file__).resolve().parent.parent
PROJECT = "sunowl_it"
HTTPS, HTTP = 18443, 18080
BASE = f"https://localhost:{HTTPS}"
ADMIN, PW = "admin@example.com", "install-test-pw-1"


def run(cmd: list[str], cwd: Path, env: dict[str, str], log: Path, timeout: float = 1800) -> tuple[int, float]:
    t0 = time.monotonic()
    with log.open("a") as f:
        f.write(f"\n$ {' '.join(cmd)}\n")
        f.flush()
        rc = subprocess.run(cmd, cwd=cwd, env=env, stdout=f, stderr=subprocess.STDOUT, timeout=timeout).returncode
    return rc, round(time.monotonic() - t0, 1)


def clean_copy(dst: Path) -> None:
    files = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.split(b"\0")
    for raw in files:
        if not raw:
            continue
        rel = raw.decode()
        src = ROOT / rel
        if not src.is_file():
            continue
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst / rel)
    subprocess.run(["git", "init", "-q"], cwd=dst, check=True)  # version string for the image tag
    subprocess.run(["git", "add", "-A"], cwd=dst, check=True)
    subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "install test"], cwd=dst, check=True
    )


async def checks(c: httpx.AsyncClient) -> dict[str, Any]:
    out: dict[str, Any] = {}
    out["health"] = (await c.get("/api/health")).status_code
    out["version"] = (await c.get("/api/version")).json()
    index = await c.get("/")
    spa = await c.get("/sites/1")
    out["web_index"] = index.status_code == 200 and "<div id=" in index.text
    out["spa_fallback"] = spa.status_code == 200 and spa.text == index.text
    out["security_headers"] = all(h in index.headers for h in ("strict-transport-security", "x-content-type-options"))
    # a client-supplied X-Forwarded-For must not reach the audit log or the attempt limit (D-102)
    r = await c.post(
        "/api/auth/login", json={"email": ADMIN, "password": PW}, headers={"x-forwarded-for": "203.0.113.9"}
    )
    out["login"] = r.status_code
    out["secure_cookie"] = "secure" in r.headers.get("set-cookie", "").lower()
    c.cookies.delete("sunowl_access")  # as after 15 minutes: only the refresh cookie is left
    out["refresh"] = (await c.post("/api/auth/refresh")).status_code
    items = (await c.get("/api/audit", params={"action": "auth.login"})).json()["items"]
    out["audit_ip"] = items[0]["data"]["ip"]
    sites = (await c.get("/api/sites")).json()
    out["sites"] = len(sites)
    online, t0 = 0, time.monotonic()
    while time.monotonic() - t0 < 120:  # collector reads the simulator in the same network namespace
        summ = [(await c.get(f"/api/sites/{s['id']}/summary")).json() for s in sites]
        online = sum(x["online"] for x in summ)
        if online == sum(x["devices"] for x in summ) and online > 0:
            break
        await asyncio.sleep(3)
    out["devices_online"] = online
    out["online_after_s"] = round(time.monotonic() - t0, 1)
    token = c.cookies.get("sunowl_access")
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    async with websockets.connect(f"wss://localhost:{HTTPS}/api/ws?token={token}", ssl=ctx) as ws:
        await ws.send(json.dumps({"subscribe": [s["id"] for s in sites]}))
        snap = json.loads(await asyncio.wait_for(ws.recv(), 10))
    out["ws_snapshot_devices"] = len(snap.get("devices", {}))
    return out


def https_ok(out: dict[str, Any]) -> bool:
    return (
        out.get("health") == 200
        and out.get("login") == 200
        and out.get("refresh") == 200
        and out.get("audit_ip") not in (None, "203.0.113.9", out.get("proxy_ip"))
        and out.get("crashed") == []
        and out.get("sites") == 2
        and out.get("devices_online") == 10
        and out.get("ws_snapshot_devices") == 10
        and bool(out.get("web_index"))
        and bool(out.get("spa_fallback"))
        and bool(out.get("secure_cookie"))
    )


def proxy_ip() -> str:
    """Address of the Caddy container: what the audit log would show if forwarded headers were ignored."""
    fmt = "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}"
    return subprocess.run(
        ["docker", "inspect", "-f", fmt, f"{PROJECT}-web-1"], capture_output=True, text=True, check=True
    ).stdout.strip()


def crashed() -> list[str]:
    """Services that restarted or are not running (only the API is probed over HTTPS)."""
    names = subprocess.run(
        ["docker", "ps", "-aq", "--filter", f"label=com.docker.compose.project={PROJECT}"],
        capture_output=True, text=True, check=True,
    ).stdout.split()  # fmt: skip
    fmt = '{{index .Config.Labels "com.docker.compose.service"}} {{.RestartCount}} {{.State.Status}}'
    lines = subprocess.run(["docker", "inspect", "-f", fmt, *names], capture_output=True, text=True, check=True).stdout
    out: list[str] = []
    for line in lines.splitlines():
        service, restarts, state = line.split()
        if service != "migrate" and (restarts != "0" or state != "running"):  # migrate: one-shot
            out.append(line)
    return out


async def probe() -> dict[str, Any]:
    async with httpx.AsyncClient(base_url=BASE, verify=False, timeout=15) as c:
        out = await checks(c)
    return {**out, "proxy_ip": proxy_ip(), "crashed": crashed()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    ap.add_argument("--keep", action="store_true", help="leave the stack running")
    ap.add_argument("--ca", type=Path, help="extra CA bundle for image builds (TLS-inspecting proxy)")
    args = ap.parse_args()
    work = Path(tempfile.mkdtemp(prefix="sunowl-install-"))
    app = work / "sunowl"
    app.mkdir()
    clean_copy(app)
    if args.ca:
        shutil.copy(args.ca, app / "deploy/certs/build-ca.crt")
    log = work / "install.log"
    env = {**os.environ, "COMPOSE_PROJECT_NAME": PROJECT, "SUNOWL_ADMIN_PASSWORD": PW}
    for k in [k for k in env if k.startswith("SUNOWL_") and k != "SUNOWL_ADMIN_PASSWORD"]:
        env.pop(k)  # a clean server has none of the developer's settings
    dc = ["docker", "compose", "--project-directory", "deploy", "-f", "deploy/docker-compose.yml"]
    res: dict[str, Any] = {"work": str(work), "log": str(log)}
    try:
        rc, s = run(
            [
                "bash",
                "scripts/install.sh",
                "--demo",
                "--yes",
                "--domain",
                "localhost",
                "--admin-email",
                ADMIN,
                "--https-port",
                str(HTTPS),
                "--http-port",
                str(HTTP),
            ],
            app,
            env,
            log,
        )
        res["install"] = {"rc": rc, "seconds": s}
        res["env_mode"] = oct((app / "deploy/.env").stat().st_mode & 0o777) if (app / "deploy/.env").exists() else None
        if rc == 0:
            res["after_install"] = asyncio.run(probe())
            rc, s = run(["bash", "scripts/upgrade.sh"], app, env, log)
            dumps = sorted((app / "backups").glob("*.dump"))
            res["upgrade"] = {"rc": rc, "seconds": s, "backup_bytes": dumps[-1].stat().st_size if dumps else 0}
            res["after_upgrade"] = asyncio.run(probe())
            rc, s = run([*dc, "run", "--rm", "-T", "migrate", "backup", "run"], app, env, log)
            res["backup_verify"] = {"rc": rc, "seconds": s, "files": len(list((app / "backups").glob("sunowl-*.dump")))}
            # disaster recovery: a change after the newest backup is gone after the restore, the stack is back
            run([*dc, "run", "--rm", "-T", "migrate", "org", "add", "afterbackup"], app, env, log)
            newest = sorted((app / "backups").glob("sunowl-*.dump"))[-1]
            rc, s = run(["bash", "scripts/restore.sh", f"backups/{newest.name}", "--yes"], app, env, log)
            orgs = subprocess.run(
                [*dc, "run", "--rm", "-T", "migrate", "org", "list"], cwd=app, env=env, capture_output=True, text=True
            ).stdout
            res["restore"] = {"rc": rc, "seconds": s, "change_rolled_back": "afterbackup" not in orgs}
            res["after_restore"] = asyncio.run(probe())
            rc, s = run(["bash", "scripts/install.sh", "--demo", "--yes"], app, env, log)
            res["reinstall"] = {"rc": rc, "seconds": s}
            out = subprocess.run(
                [*dc, "run", "--rm", "-T", "migrate", "org", "list"], cwd=app, env=env, capture_output=True, text=True
            ).stdout
            res["org_list"] = [x for x in out.strip().splitlines() if x and not x.startswith("#")]  # no build output
            res["services"] = subprocess.run(
                [*dc, "--profile", "sim", "ps", "--format", "{{.Service}} {{.State}}"],
                cwd=app,
                env=env,
                capture_output=True,
                text=True,
            ).stdout.split("\n")
    finally:
        if not args.keep:
            run([*dc, "--profile", "sim", "down", "-v", "--remove-orphans"], app, env, log, timeout=300)
    users_line = next((x for x in res.get("org_list", []) if x.startswith("demo")), "")
    res["pass"] = (
        res.get("install", {}).get("rc") == 0
        and https_ok(res.get("after_install", {}))
        and res.get("upgrade", {}).get("rc") == 0
        and res.get("upgrade", {}).get("backup_bytes", 0) > 0
        and https_ok(res.get("after_upgrade", {}))
        and res.get("reinstall", {}).get("rc") == 0
        and res.get("backup_verify", {}).get("rc") == 0
        and res.get("restore", {}).get("rc") == 0
        and res.get("restore", {}).get("change_rolled_back") is True
        and https_ok(res.get("after_restore", {}))
        and " 1/∞ " in users_line  # still exactly one admin after the re-run
        and res.get("env_mode") == "0o600"
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if args.json:
        keep = {k: v for k, v in res.items() if k not in ("work", "log")}
        args.json.write_text(json.dumps(keep, ensure_ascii=False, indent=2) + "\n")
    sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()
