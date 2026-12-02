"""Measurement writer: batched COPY, device_status upsert, NOTIFY 'live', lossless buffering.

Readings are buffered in memory; every ``flush_interval_s`` (or ``batch_rows`` rows) they are
COPY'd into a temp table and inserted with ON CONFLICT DO NOTHING (idempotent replays). While
the database is unreachable rows stay buffered; beyond ``mem_limit_rows`` the oldest rows are
spooled to disk (JSON lines) and replayed first when the database is back.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import asyncpg

from sunowl.collector.poller import Reading
from sunowl.db.schema import MEASUREMENT_COLUMNS, MEASUREMENT_INT_COLUMNS
from sunowl.drivers.profile import Group

log = logging.getLogger(__name__)

COLUMNS = ("ts", "device_id", "org_id", *MEASUREMENT_COLUMNS, *MEASUREMENT_INT_COLUMNS, "extra")
_COLSET = set(MEASUREMENT_COLUMNS) | set(MEASUREMENT_INT_COLUMNS)
NOTIFY_CHANNEL = "live"

STATUS_UPSERT = """
INSERT INTO device_status AS s
  (device_id, org_id, status, last_seen, consecutive_failures, last_values, static_info, updated_at)
VALUES ($1, $2, $3::text, CASE WHEN $3::text = 'online' THEN $4::timestamptz END, $5, $6::jsonb, $7::jsonb, now())
ON CONFLICT (device_id) DO UPDATE SET
  status = CASE WHEN EXCLUDED.status = 'online' THEN 'online' ELSE s.status END,
  last_seen = GREATEST(s.last_seen, EXCLUDED.last_seen),
  consecutive_failures = CASE WHEN EXCLUDED.status = 'online' THEN 0 ELSE s.consecutive_failures END,
  last_values = COALESCE(s.last_values, '{}'::jsonb) || COALESCE(EXCLUDED.last_values, '{}'::jsonb),
  static_info = COALESCE(s.static_info, '{}'::jsonb) || COALESCE(EXCLUDED.static_info, '{}'::jsonb),
  updated_at = now()
"""

STAGE_SQL = "CREATE TEMP TABLE IF NOT EXISTS _m_stage (LIKE measurements INCLUDING DEFAULTS) ON COMMIT DELETE ROWS"

Row = dict[str, Any]  # {"ts", "device_id", "org_id", "group", "values", "errors"} (JSON-friendly)


def plain_dsn(url: str) -> str:
    return url.replace("postgresql+asyncpg://", "postgresql://")


def _clean(v: Any) -> Any:
    if isinstance(v, float) and not math.isfinite(v):
        return None
    return v


@dataclass
class WriterStats:
    received: int = 0
    written: int = 0
    status_updates: int = 0
    flush_failures: int = 0
    spooled: int = 0
    unknown_device: int = 0
    rejected: int = 0
    db_up: bool = False


class MeasurementWriter:
    def __init__(
        self,
        url: str,
        org_id: str,
        *,
        flush_interval_s: float = 2.0,
        batch_rows: int = 500,
        mem_limit_rows: int = 100_000,
        spool_dir: Path | None = None,
        retry_max_s: float = 30.0,
        spool_every_s: float = 10.0,
    ) -> None:
        self.dsn = plain_dsn(url)
        self.org_id = org_id
        self.flush_interval_s = flush_interval_s
        self.batch_rows = batch_rows
        self.mem_limit_rows = mem_limit_rows
        self.spool_dir = spool_dir
        self.retry_max_s = retry_max_s
        self.spool_every_s = spool_every_s
        self._last_spill = 0.0
        self.stats = WriterStats()
        self._buf: deque[Row] = deque()
        self._inflight: list[Row] = []
        self._conn: asyncpg.Connection | None = None
        self._devices: dict[str, int] = {}
        self._kick = asyncio.Event()
        self._retry_s = flush_interval_s
        self._next_try = 0.0
        self._spool_seq = 0

    # ---- intake ----------------------------------------------------------
    def add(self, r: Reading) -> None:
        self.stats.received += 1
        self._buf.append(
            {
                "ts": r.ts.isoformat(),
                "device_id": r.device_id,
                "group": str(r.group),
                "values": {k: _clean(v) for k, v in r.values.items()},
                "errors": list(r.errors),
            }
        )
        if len(self._buf) >= self.batch_rows:
            self._kick.set()
        if len(self._buf) > self.mem_limit_rows:
            self._spill()

    def buffered(self) -> int:
        return len(self._buf) + len(self._inflight) + self._spooled_rows()

    async def run(self, readings: asyncio.Queue[Reading]) -> None:
        """Consume readings forever, flushing periodically."""
        flusher = asyncio.create_task(self._flush_loop())
        try:
            while True:
                self.add(await readings.get())
        finally:
            flusher.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await flusher

    async def close(self) -> None:
        if self._inflight:  # cancelled mid-write: keep the rows (replay is idempotent)
            self._buf.extendleft(reversed(self._inflight))
            self._inflight = []
        with contextlib.suppress(Exception):
            await self.flush()
        if self._buf and self.spool_dir is not None:
            self._spill(all_rows=True)  # nothing lost on shutdown
        if self._conn is not None:
            with contextlib.suppress(Exception):
                await self._conn.close()
            self._conn = None

    # ---- flushing --------------------------------------------------------
    async def _flush_loop(self) -> None:
        while True:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._kick.wait(), self.flush_interval_s)
            self._kick.clear()
            await self.flush()

    async def flush(self) -> bool:
        """Write spooled then buffered rows. Returns False if the database is unavailable."""
        loop = asyncio.get_running_loop()
        if not self.buffered():
            return True
        if loop.time() < self._next_try:
            self._spill_while_down(loop.time())
            return False
        try:
            conn = await self._connection()
            for path in self._spool_files():
                rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
                await self._write_or_reject(conn, rows)
                path.unlink()
            while self._buf:
                # Take the batch out first: add() may spill the buffer to disk while we await.
                self._inflight = [self._buf.popleft() for _ in range(min(self.batch_rows, len(self._buf)))]
                await self._write_or_reject(conn, self._inflight)
                self._inflight = []
        except (OSError, asyncpg.PostgresError, asyncpg.InterfaceError, TimeoutError) as e:
            self._buf.extendleft(reversed(self._inflight))  # not written: back to the front
            self._inflight = []
            self.stats.flush_failures += 1
            self.stats.db_up = False
            if self._conn is not None:
                with contextlib.suppress(Exception):
                    self._conn.terminate()
                self._conn = None
            self._next_try = loop.time() + self._retry_s
            log.warning(
                "writer: db unavailable (%s); %d rows buffered, retry in %.1fs", e, self.buffered(), self._retry_s
            )
            self._retry_s = min(self._retry_s * 2, self.retry_max_s)
            self._spill_while_down(loop.time())
            return False
        self._retry_s = self.flush_interval_s
        return True

    async def _write_or_reject(self, conn: asyncpg.Connection, rows: list[Row]) -> None:
        """Write a batch; a permanent SQL error quarantines the batch instead of blocking the buffer."""
        try:
            await self._write(conn, rows)
        except (asyncpg.PostgresError, OverflowError, ValueError, TypeError) as e:
            state = str(getattr(e, "sqlstate", "") or type(e).__name__)
            if isinstance(e, asyncpg.PostgresError) and state.startswith(("08", "57", "53")):
                raise  # connection / shutdown / resources: transient
            self.stats.rejected += len(rows)
            log.error("writer: batch rejected (%s %s); %d rows quarantined", state, e, len(rows))
            if self.spool_dir is not None:
                self.spool_dir.mkdir(parents=True, exist_ok=True)
                path = self.spool_dir / f"rejected-{datetime.now().strftime('%Y%m%dT%H%M%S%f')}.jsonl"
                path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")

    async def _connection(self) -> asyncpg.Connection:
        if self._conn is None or self._conn.is_closed():
            conn: asyncpg.Connection = await asyncpg.connect(self.dsn, timeout=5, command_timeout=60)  # pyright: ignore[reportAssignmentType]
            self._conn = conn
            await self._load_devices(conn)
            self.stats.db_up = True
        return self._conn

    async def _load_devices(self, conn: asyncpg.Connection) -> None:
        rows = await conn.fetch(
            "SELECT d.id, g.code, d.slave_id FROM devices d JOIN gateways g ON g.id = d.gateway_id WHERE d.org_id = $1",
            self.org_id,
        )
        self._devices = {f"{r['code']}/{r['slave_id']}": r["id"] for r in rows}

    async def _write(self, conn: asyncpg.Connection, rows: list[Row]) -> None:
        if any(r["device_id"] not in self._devices for r in rows):
            await self._load_devices(conn)
        records: list[tuple[Any, ...]] = []
        status: dict[int, Row] = {}
        for r in rows:
            dev = self._devices.get(r["device_id"])
            if dev is None:
                self.stats.unknown_device += 1
                continue
            ts = datetime.fromisoformat(r["ts"])
            vals: dict[str, Any] = r["values"]
            st = status.setdefault(dev, {"ts": ts, "values": {}, "static": {}, "ok": False})
            st["ts"] = max(st["ts"], ts)
            if vals:  # device answered; offline/online transitions come from worker health (HealthStore)
                st["ok"] = True
            if r["group"] == str(Group.STATIC):
                st["static"].update(vals)
                continue
            st["values"].update(vals)
            if not vals:
                continue
            extra = {k: v for k, v in vals.items() if k not in _COLSET and v is not None}
            records.append(
                (
                    ts,
                    dev,
                    self.org_id,
                    *(None if vals.get(c) is None else float(vals[c]) for c in MEASUREMENT_COLUMNS),
                    *(None if vals.get(c) is None else int(vals[c]) for c in MEASUREMENT_INT_COLUMNS),
                    json.dumps(extra) if extra else None,
                )
            )
        async with conn.transaction():
            if records:
                await conn.execute(STAGE_SQL)
                await conn.copy_records_to_table("_m_stage", records=records, columns=list(COLUMNS))
                cols = ", ".join(COLUMNS)
                await conn.execute(
                    f"INSERT INTO measurements ({cols}) SELECT {cols} FROM _m_stage ON CONFLICT DO NOTHING"
                )
            if status:
                await conn.executemany(
                    STATUS_UPSERT,
                    [
                        (
                            dev,
                            self.org_id,
                            "online" if st["ok"] else "unknown",
                            st["ts"],
                            0,
                            json.dumps(st["values"]) if st["values"] else None,
                            json.dumps(st["static"]) if st["static"] else None,
                        )
                        for dev, st in status.items()
                    ],
                )
            payload = json.dumps({"org": self.org_id, "rows": len(records), "devices": sorted(status)})
            if len(payload) > 7000:
                payload = json.dumps({"org": self.org_id, "rows": len(records), "devices": "many"})
            await conn.execute("SELECT pg_notify($1, $2)", NOTIFY_CHANNEL, payload)
        self.stats.written += len(records)
        self.stats.status_updates += len(status)

    # ---- disk spool --------------------------------------------------------
    def _spill_while_down(self, now: float) -> None:
        """During an outage keep at most ~spool_every_s of readings only in memory: a crash or power cut of an
        edge PC then loses seconds, not the whole buffer (D-086)."""
        if self.spool_dir is not None and self._buf and now - self._last_spill >= self.spool_every_s:
            self._last_spill = now
            self._spill(all_rows=True)

    def _spool_files(self) -> list[Path]:
        if self.spool_dir is None or not self.spool_dir.exists():
            return []
        return sorted(self.spool_dir.glob("spool-*.jsonl"))

    def _spooled_rows(self) -> int:
        return sum(sum(1 for _ in p.open(encoding="utf-8")) for p in self._spool_files())

    def _spill(self, all_rows: bool = False) -> None:
        if self.spool_dir is None:
            dropped = len(self._buf) - self.mem_limit_rows
            for _ in range(dropped):
                self._buf.popleft()
            log.error("writer: memory buffer full, dropped %d oldest rows (no spool dir)", dropped)
            return
        self.spool_dir.mkdir(parents=True, exist_ok=True)
        n = len(self._buf) if all_rows else max(len(self._buf) - self.mem_limit_rows // 2, 0)
        self._spool_seq += 1
        path = self.spool_dir / f"spool-{datetime.now().strftime('%Y%m%dT%H%M%S%f')}-{self._spool_seq:06d}.jsonl"
        with path.open("w", encoding="utf-8") as f:
            for _ in range(n):
                f.write(json.dumps(self._buf.popleft()) + "\n")
        self.stats.spooled += n
