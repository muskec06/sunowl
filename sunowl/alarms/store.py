"""Persist alarm changes as ``events`` rows (kind="alarm").

Lifecycle on the row: open (cleared_at NULL) -> acknowledged (ack_at, Faz 5/02) -> closed (cleared_at).
An alarm that returns within ``merge_s`` of closing reopens the same row (``data.repeats`` += 1)
instead of creating a new one.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.alarms.engine import AlarmKey, Change
from sunowl.db.schema import DeviceRow, EventRow, GatewayRow, NotificationRow, SiteRow

KIND = "alarm"


class AlarmStore:
    def __init__(self, org_id: str, merge_s: float = 600) -> None:
        self.org_id = org_id
        self.merge = timedelta(seconds=merge_s)
        self._sites: dict[str, int] = {}
        self._devs: dict[str, int] = {}

    async def _maps(self, s: AsyncSession) -> None:
        if self._sites:
            return
        for sid, code in (await s.execute(select(SiteRow.id, SiteRow.code).where(SiteRow.org_id == self.org_id))).all():
            self._sites[code] = sid
        rows = await s.execute(
            select(DeviceRow.id, GatewayRow.code, DeviceRow.slave_id)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .where(DeviceRow.org_id == self.org_id)
        )
        for did, gw, slave in rows.all():
            self._devs[f"{gw}/{slave}"] = did

    def _latest(self, key: AlarmKey) -> Any:
        return (
            select(EventRow)
            .where(
                EventRow.org_id == self.org_id,
                EventRow.kind == KIND,
                EventRow.code == key.code,
                EventRow.data["source"].astext == key.source,
            )
            .order_by(EventRow.id.desc())
            .limit(1)
        )

    async def apply(self, s: AsyncSession, changes: Iterable[Change]) -> dict[str, int]:
        """Write changes in the caller's transaction; returns counts (opened, reopened, cleared).

        Each change also queues a ``notifications`` outbox row in the same transaction (Faz 5/03).
        """
        await self._maps(s)
        n = {"opened": 0, "reopened": 0, "cleared": 0}
        for ch in changes:
            row: EventRow | None = await s.scalar(self._latest(ch.key))
            if ch.kind == "clear":
                if row is not None and row.cleared_at is None:
                    row.cleared_at = ch.ts
                    self._queue(s, row, "clear", ch)
                    n["cleared"] += 1
                continue
            if row is not None and row.cleared_at is None:
                continue  # already open (restored after a restart)
            data: dict[str, Any] = {**dict(ch.data), "source": ch.key.source}
            if row is not None and row.cleared_at is not None and ch.ts - row.cleared_at <= self.merge:
                prev: dict[str, Any] = dict(row.data or {})
                row.data = {**prev, **data, "repeats": int(prev.get("repeats", 0)) + 1, "last_open": ch.ts.isoformat()}
                row.cleared_at, row.ack_at, row.ack_by = None, None, None
                row.severity, row.message = ch.severity, ch.message
                self._queue(s, row, "reopen", ch)
                n["reopened"] += 1
                continue
            new = EventRow(
                org_id=self.org_id,
                ts=ch.ts,
                site_id=self._sites.get(ch.key.site),
                device_id=self._devs.get(ch.key.source),
                kind=KIND,
                severity=ch.severity,
                code=ch.key.code,
                message=ch.message,
                data={**data, "repeats": 0},
            )
            s.add(new)
            await s.flush()
            self._queue(s, new, "open", ch)
            n["opened"] += 1
        await s.flush()
        return n

    def _queue(self, s: AsyncSession, row: EventRow, change: str, ch: Change) -> None:
        s.add(NotificationRow(org_id=self.org_id, event_id=row.id, change=change, ts=ch.ts, attempts=0))

    async def load_active(self, s: AsyncSession) -> list[AlarmKey]:
        rows = await s.execute(
            select(SiteRow.code, EventRow.data, EventRow.code)
            .join(SiteRow, SiteRow.id == EventRow.site_id)
            .where(EventRow.org_id == self.org_id, EventRow.kind == KIND, EventRow.cleared_at.is_(None))
        )
        out: list[AlarmKey] = []
        for site, data, code in rows.all():
            src = (data or {}).get("source")
            if isinstance(src, str) and code:
                out.append(AlarmKey(site, src, code))
        return out
