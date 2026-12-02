"""Command runner inside the collector: claims approved commands and executes them.

Wakes on ``NOTIFY commands`` (sent when a command becomes approved) and on a periodic poll.
Status flow per command: approved -> queued -> sent -> verified | partial | failed; every
transition is audited by the command service. Per-device results land in ``commands.result``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from sunowl.control.commands import CommandType, Status
from sunowl.control.executor import DeviceRef, DeviceResult, Executor
from sunowl.control.keepalive import ControlGate, record
from sunowl.control.service import advance, expire_due
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.notify import Listener
from sunowl.db.schema import CommandRow, DeviceRow, GatewayRow

log = logging.getLogger(__name__)
NOTIFY_CHANNEL = "commands"


async def target_devices(
    session: AsyncSession, org_id: str, target: dict[str, Any]
) -> tuple[list[DeviceRef], dict[str, set[int]]]:
    """Resolve a command target to enabled devices, plus every enabled slave per involved gateway."""
    t = target
    q = (
        select(DeviceRow, GatewayRow.code)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .where(DeviceRow.org_id == org_id, DeviceRow.enabled.is_(True))
    )
    if t.get("site_id") is not None:
        q = q.where(GatewayRow.site_id == int(t["site_id"]))
    elif t.get("tag") is not None:
        q = q.where(DeviceRow.tags.contains([str(t["tag"])]))
    else:
        q = q.where(DeviceRow.id.in_([int(x) for x in t.get("devices", [])]))
    refs = [
        DeviceRef(d.id, code, d.slave_id, d.profile, d.nominal_kw * 1000)
        for d, code in (await session.execute(q.order_by(DeviceRow.id))).all()
    ]
    codes = {r.gateway for r in refs}
    slaves: dict[str, set[int]] = {}
    if codes:
        rows = await session.execute(
            select(GatewayRow.code, DeviceRow.slave_id)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .where(GatewayRow.org_id == org_id, GatewayRow.code.in_(codes), DeviceRow.enabled.is_(True))
        )
        for code, slave in rows.all():
            slaves.setdefault(code, set()).add(slave)
    return refs, slaves


def final_status(results: dict[int, DeviceResult]) -> Status:
    ok = sum(r.ok for r in results.values())
    if results and ok == len(results):
        return Status.VERIFIED
    return Status.PARTIAL if ok else Status.FAILED


class CommandRunner:
    def __init__(
        self,
        url: str,
        org_id: str,
        executor: Executor,
        *,
        poll_s: float = 5.0,
        engine: AsyncEngine | None = None,
        gate: ControlGate | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.url = url
        self.org_id = org_id
        self.executor = executor
        self.poll_s = poll_s
        self._engine = engine or make_engine(url)
        self._sessions: async_sessionmaker[AsyncSession] = session_factory(self._engine)
        self._wake = asyncio.Event()
        self._listener = Listener(url, NOTIFY_CHANNEL, self._on_notify)
        self.executed = 0
        self.gate = gate or ControlGate()
        self.now = now  # clock for active curtailment times (keepalive uses the same one)

    @property
    def sessions(self) -> async_sessionmaker[AsyncSession]:
        return self._sessions

    def _on_notify(self, *_: object) -> None:
        self._wake.set()

    async def run(self) -> None:
        while True:
            try:
                await self._listener.ensure()
                await self.run_pending()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("command runner")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self.poll_s)
            self._wake.clear()

    async def close(self) -> None:
        await self._listener.close()
        await self._engine.dispose()

    async def run_pending(self) -> int:
        """Expire stale commands, then execute approved ones one by one (oldest first)."""
        async with self._sessions() as s, s.begin():
            await expire_due(s, org_id=self.org_id)
        n = 0
        while (cmd_id := await self._claim()) is not None:
            await self._execute(cmd_id)
            n += 1
        return n

    async def _claim(self) -> int | None:
        async with self._sessions() as s, s.begin():
            cmd = await s.scalar(
                select(CommandRow)
                .where(CommandRow.org_id == self.org_id, CommandRow.status == Status.APPROVED.value)
                .order_by(CommandRow.id)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if cmd is None:
                return None
            await advance(s, cmd, Status.QUEUED)
            return cmd.id

    async def _execute(self, cmd_id: int) -> None:
        async with self._sessions() as s, s.begin():
            cmd = await s.get(CommandRow, cmd_id)
            assert cmd is not None
            refs, slaves = await target_devices(s, cmd.org_id, cmd.target or {})
            if not refs:
                await advance(s, cmd, Status.FAILED, data={"error": "hedefte etkin cihaz yok"})
                return
            await advance(s, cmd, Status.SENT, data={"devices": len(refs)})
            cmd_type, params, mode = CommandType(cmd.cmd_type), dict(cmd.params or {}), cmd.mode
        async with self.gate.claim(r.device_id for r in refs):
            try:
                results = await self.executor.execute(cmd_type, params, mode, refs, gateway_slaves=slaves)
                error = None
            except Exception as e:  # never leave a command in 'sent'
                log.exception("command %s", cmd_id)
                results, error = {}, f"{type(e).__name__}: {e}"
            status = final_status(results)
            ok = sum(r.ok for r in results.values())
            async with self._sessions() as s, s.begin():
                cmd = await s.get(CommandRow, cmd_id)
                assert cmd is not None
                await record(s, cmd, results, self.now())
                await self._finish(s, cmd, results, status, error)
        self.executed += 1
        log.info("command %s: %s (%d/%d)", cmd_id, status.value, ok, len(results))

    @staticmethod
    async def _finish(
        s: AsyncSession, cmd: CommandRow, results: dict[int, DeviceResult], status: Status, error: str | None
    ) -> None:
        ok = sum(r.ok for r in results.values())
        cmd.attempts = max((r.attempts for r in results.values()), default=0)
        cmd.result = {
            "ok": ok,
            "failed": len(results) - ok,
            "devices": {str(k): v.to_json() for k, v in sorted(results.items())},
            **({"error": error} if error else {}),
        }
        await advance(s, cmd, status, data={"ok": ok, "failed": len(results) - ok})
