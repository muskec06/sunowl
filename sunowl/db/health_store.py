"""Persist communication health snapshots (gateway_health) and comm events (events)."""

from __future__ import annotations

import contextlib
import json
import logging
from collections import deque
from dataclasses import asdict
from typing import Any

import asyncpg

from sunowl.collector.health import CommEvent, DeviceComm, GatewayHealth
from sunowl.db.writer import plain_dsn

log = logging.getLogger(__name__)

HEALTH_UPSERT = """
INSERT INTO gateway_health (gateway_id, org_id, ts, connected, p50_ms, p95_ms, error_rate, fast_round_s,
                            last_ok_at, devices_online, devices_offline, devices_unknown, requests)
VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
ON CONFLICT (gateway_id) DO UPDATE SET ts = EXCLUDED.ts, connected = EXCLUDED.connected, p50_ms = EXCLUDED.p50_ms,
  p95_ms = EXCLUDED.p95_ms, error_rate = EXCLUDED.error_rate, fast_round_s = EXCLUDED.fast_round_s,
  last_ok_at = EXCLUDED.last_ok_at, devices_online = EXCLUDED.devices_online,
  devices_offline = EXCLUDED.devices_offline, devices_unknown = EXCLUDED.devices_unknown, requests = EXCLUDED.requests
"""


DEVICE_UPSERT = """
INSERT INTO device_status AS s (device_id, org_id, status, consecutive_failures, updated_at)
VALUES ($1, $2, $3, $4, now())
ON CONFLICT (device_id) DO UPDATE SET status = EXCLUDED.status,
  consecutive_failures = EXCLUDED.consecutive_failures, updated_at = now()
WHERE EXCLUDED.status <> 'unknown'
"""


class HealthStore:
    def __init__(self, url: str, org_id: str, *, max_pending_events: int = 10_000) -> None:
        self.dsn = plain_dsn(url)
        self.org_id = org_id
        self._pending: deque[CommEvent] = deque(maxlen=max_pending_events)
        self._conn: Any = None
        self._gw: dict[str, tuple[int, int]] = {}  # code -> (gateway_id, site_id)
        self._dev: dict[tuple[str, int], int] = {}

    async def _connection(self) -> Any:
        if self._conn is None or self._conn.is_closed():
            self._conn = await asyncpg.connect(self.dsn, timeout=5)
            rows = await self._conn.fetch(
                "SELECT g.id, g.code, g.site_id FROM gateways g WHERE g.org_id = $1", self.org_id
            )
            self._gw = {r["code"]: (r["id"], r["site_id"]) for r in rows}
            rows = await self._conn.fetch(
                "SELECT d.id, g.code, d.slave_id FROM devices d JOIN gateways g ON g.id = d.gateway_id "
                "WHERE d.org_id = $1",
                self.org_id,
            )
            self._dev = {(r["code"], r["slave_id"]): r["id"] for r in rows}
        return self._conn

    async def save(
        self, snapshot: dict[str, GatewayHealth], events: list[CommEvent], devices: list[DeviceComm] | None = None
    ) -> bool:
        """Best effort; events are kept (bounded) until the database accepts them."""
        self._pending.extend(events)
        try:
            conn = await self._connection()
            async with conn.transaction():
                ev = list(self._pending)
                if ev:
                    await conn.executemany(
                        "INSERT INTO events (org_id, ts, site_id, device_id, kind, severity, code, message, data) "
                        "VALUES ($1, $2, $3, $4, 'comm', $5, $6, $7, $8::jsonb)",
                        [
                            (
                                self.org_id,
                                e.ts,
                                self._gw.get(e.gateway, (None, None))[1],
                                self._dev.get((e.gateway, e.slave)) if e.slave is not None else None,
                                e.severity,
                                e.code,
                                e.message,
                                json.dumps({"gateway": e.gateway, "slave": e.slave}),
                            )
                            for e in ev
                        ],
                    )
                rows = [
                    (self._gw[h.gateway][0], self.org_id, *list(asdict(h).values())[1:])
                    for h in snapshot.values()
                    if h.gateway in self._gw
                ]
                if rows:
                    await conn.executemany(HEALTH_UPSERT, rows)
                drows = [
                    (self._dev[(d.gateway, d.slave)], self.org_id, d.status, d.consecutive_failures)
                    for d in devices or []
                    if (d.gateway, d.slave) in self._dev and d.status != "unknown"
                ]
                if drows:
                    await conn.executemany(DEVICE_UPSERT, drows)
                    payload = json.dumps({"org": self.org_id, "devices": sorted({r[0] for r in drows})})
                    await conn.execute("SELECT pg_notify('live', $1)", payload)
            self._pending.clear()
            return True
        except (OSError, asyncpg.PostgresError, asyncpg.InterfaceError, TimeoutError) as e:
            log.warning("health store: db unavailable (%s); %d events pending", e, len(self._pending))
            if self._conn is not None:
                with contextlib.suppress(Exception):
                    self._conn.terminate()
            self._conn = None
            return False

    async def close(self) -> None:
        if self._conn is not None:
            with contextlib.suppress(Exception):
                await self._conn.close()
            self._conn = None
