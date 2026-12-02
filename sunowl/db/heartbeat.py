"""Process heartbeats (D-084): every long-running process upserts one row every ``interval`` seconds from a daemon
thread, so it works the same for asyncio services and plain loops. A process is "down" when its row is older than
3 intervals. ``info`` carries a small status dict (e.g. the backup service's last result).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import asyncpg

from sunowl import __version__
from sunowl.db.writer import plain_dsn

log = logging.getLogger("sunowl.heartbeat")
STALE_INTERVALS = 3

UPSERT = """INSERT INTO service_heartbeats (service, instance, org_id, version, started_at, last_seen, interval_s, info)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb)
ON CONFLICT (service, instance) DO UPDATE SET last_seen = EXCLUDED.last_seen, info = EXCLUDED.info,
  version = EXCLUDED.version, interval_s = EXCLUDED.interval_s, org_id = EXCLUDED.org_id"""
# rows of processes that stopped long ago (e.g. old containers) are dropped
CLEAN = "DELETE FROM service_heartbeats WHERE service = $1 AND last_seen < now() - interval '1 day'"


def instance_id() -> str:
    return f"{socket.gethostname()}:{os.getpid()}"


async def beat(url: str, service: str, info: dict[str, Any], *, org_id: str | None = None, interval: float = 30.0,
               started_at: datetime | None = None, instance: str | None = None) -> None:  # fmt: skip
    """Write one heartbeat now."""
    now = datetime.now(UTC)
    conn = await asyncpg.connect(plain_dsn(url), timeout=5)
    try:
        await conn.execute(UPSERT, service, instance or instance_id(), org_id, __version__, started_at or now, now,
                           interval, json.dumps(info, default=str))  # fmt: skip
        await conn.execute(CLEAN, service)
    finally:
        await conn.close()


class Heartbeat:
    """Daemon thread: ``beat`` now and every ``interval`` s until ``stop()``. ``info()`` is called on each beat."""

    def __init__(self, url: str, service: str, *, org_id: str | None = None, interval: float = 30.0,
                 info: Callable[[], dict[str, Any]] | None = None) -> None:  # fmt: skip
        self.url, self.service, self.org_id, self.interval = url, service, org_id, interval
        self.info = info or dict
        self.started_at = datetime.now(UTC)
        self.instance = instance_id()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name=f"heartbeat-{service}", daemon=True)

    def start(self) -> Heartbeat:
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stop.set()

    def beat_now(self) -> None:
        try:
            asyncio.run(beat(self.url, self.service, self.info(), org_id=self.org_id, interval=self.interval,
                             started_at=self.started_at, instance=self.instance))  # fmt: skip
        except Exception as e:  # never take the process down
            log.warning("heartbeat %s failed: %s", self.service, e)

    def _run(self) -> None:
        while not self._stop.is_set():
            self.beat_now()
            self._stop.wait(self.interval)
