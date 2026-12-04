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
from sunowl.alarms.maintenance import Window, matching, windows
from sunowl.db.schema import DeviceRow, EventRow, GatewayRow, NotificationRow, SiteRow

KIND = "alarm"


class AlarmStore:
    def __init__(self, org_id: str, merge_s: float = 600) -> None:
        self.org_id = org_id
        self.merge = timedelta(seconds=merge_s)
        self._sites: dict[str, int] = {}
        self._devs: dict[str, int] = {}
        self._dev_gw: dict[int, int] = {}

    async def _maps(self, s: AsyncSession) -> None:
        if self._sites:
            return
        for sid, code in (await s.execute(select(SiteRow.id, SiteRow.code).where(SiteRow.org_id == self.org_id))).all():
            self._sites[code] = sid
        rows = await s.execute(
            select(DeviceRow.id, GatewayRow.code, DeviceRow.slave_id, GatewayRow.id)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .where(DeviceRow.org_id == self.org_id)
        )
        for did, gw, slave, gw_id in rows.all():
            self._devs[f"{gw}/{slave}"] = did
            self._dev_gw[did] = gw_id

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

        Each change also queues a ``notifications`` outbox row in the same transaction (Faz 5/03), except inside a
        maintenance window / mute (ek/03): the alarm is recorded with ``data.maintenance`` and nobody is notified;
        its later clear is not notified either.
        """
        await self._maps(s)
        changes = list(changes)
        n = {"opened": 0, "reopened": 0, "cleared": 0, "silenced": 0}
        ws: list[Window] = []
        if changes:
            ws = await windows(
                s, self.org_id, min(c.ts for c in changes), max(c.ts for c in changes) + timedelta(seconds=1)
            )
        for ch in changes:
            row: EventRow | None = await s.scalar(self._latest(ch.key))
            site_id = self._sites.get(ch.key.site)
            dev_id = self._devs.get(ch.key.source)
            win = matching(ws, ch.ts, site_id, self._dev_gw.get(dev_id) if dev_id else None, dev_id, ch.key.code)
            if ch.kind == "clear":
                if row is not None and row.cleared_at is None:
                    row.cleared_at = ch.ts
                    if win is None and "maintenance" not in (row.data or {}):
                        self._queue(s, row, "clear", ch)
                    else:
                        n["silenced"] += 1
                    n["cleared"] += 1
                continue
            if row is not None and row.cleared_at is None:
                continue  # already open (restored after a restart)
            data: dict[str, Any] = {**dict(ch.data), "source": ch.key.source}
            if win is not None:
                data["maintenance"] = win.id
            if row is not None and row.cleared_at is not None and ch.ts - row.cleared_at <= self.merge:
                prev: dict[str, Any] = dict(row.data or {})
                prev.pop("maintenance", None)  # only the current opening decides
                row.data = {**prev, **data, "repeats": int(prev.get("repeats", 0)) + 1, "last_open": ch.ts.isoformat()}
                row.cleared_at, row.ack_at, row.ack_by = None, None, None
                row.severity, row.message = ch.severity, ch.message
                if win is None:
                    self._queue(s, row, "reopen", ch)
                else:
                    n["silenced"] += 1
                n["reopened"] += 1
                continue
            new = EventRow(
                org_id=self.org_id,
                ts=ch.ts,
                site_id=site_id,
                device_id=dev_id,
                kind=KIND,
                severity=ch.severity,
                code=ch.key.code,
                message=ch.message,
                data={**data, "repeats": 0},
            )
            s.add(new)
            await s.flush()
            if win is None:
                self._queue(s, new, "open", ch)
            else:
                n["silenced"] += 1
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
