"""Small LISTEN helper (asyncpg is untyped; keeps strict-typed packages free of it)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import asyncpg

from sunowl.db.writer import plain_dsn


class Listener:
    def __init__(self, url: str, channel: str, callback: Callable[..., None]) -> None:
        self.dsn = plain_dsn(url)
        self.channel = channel
        self.callback = callback
        self._conn: Any = None

    async def ensure(self) -> None:
        """(Re)connect and LISTEN if the connection is missing or closed."""
        if self._conn is None or self._conn.is_closed():
            self._conn = await asyncpg.connect(self.dsn, timeout=5)
            await self._conn.add_listener(self.channel, self.callback)

    async def close(self) -> None:
        if self._conn is not None and not self._conn.is_closed():
            await self._conn.close()
