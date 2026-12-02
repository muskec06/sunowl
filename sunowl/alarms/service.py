"""Alarm engine + store as used inside the collector."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sunowl.alarms.engine import AlarmEngine, Change
from sunowl.alarms.store import AlarmStore
from sunowl.collector.health import CommEvent
from sunowl.collector.poller import Reading
from sunowl.core.logs import log_loop_error
from sunowl.core.models import Fleet
from sunowl.drivers.profile import Profile

log = logging.getLogger(__name__)


class AlarmService:
    def __init__(
        self, fleet: Fleet, profiles: Mapping[str, Profile], sessions: async_sessionmaker[AsyncSession] | None
    ) -> None:
        self.engine = AlarmEngine(fleet, profiles)
        self.store = AlarmStore(fleet.org.id, fleet.alarms.merge_s)
        self.sessions = sessions
        self._pending: list[Change] = []  # kept while the database is down

    async def start(self) -> None:
        if self.sessions is None:
            return
        try:
            async with self.sessions() as s:
                self.engine.restore(await self.store.load_active(s))
        except Exception as e:
            log_loop_error(log, "alarm restore", e)

    def observe(self, reading: Reading) -> None:
        self.engine.observe(reading)

    async def tick(self, events: Iterable[CommEvent], now: datetime | None = None) -> list[Change]:
        for e in events:
            self.engine.comm_event(e)
        changes = self.engine.evaluate(now or datetime.now(UTC))
        for c in changes:
            log.warning("alarm %s %s: %s", c.kind, c.key.code, c.message or c.key.source)
        if self.sessions is not None and (changes or self._pending):
            batch = [*self._pending, *changes]
            try:
                async with self.sessions() as s, s.begin():
                    await self.store.apply(s, batch)
                self._pending = []
            except Exception:
                log.exception("alarm store")
                self._pending = batch[-10_000:]
        return changes
