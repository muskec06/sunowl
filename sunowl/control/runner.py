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
from sunowl.core.logs import log_loop_error
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.license import READONLY_MSG, is_release, license_status
from sunowl.db.notify import Listener
from sunowl.db.schema import CommandRow, DeviceRow, EventRow, GatewayRow

log = logging.getLogger(__name__)
NOTIFY_CHANNEL = "commands"
INTERRUPTED_MSG = "yürütme yarıda kaldı (toplayıcı durdu); sonuç doğrulanmadı"


async def target_devices(
    session: AsyncSession, org_id: str, target: dict[str, Any]
) -> tuple[list[DeviceRef], dict[str, set[int]]]:
    """Resolve a command target to enabled devices, plus every known slave per involved gateway.

    Disabled devices count too: they may still be on the line and would obey a broadcast (D-098)."""
    t = target
    q = (
        select(DeviceRow, GatewayRow.code)
        .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
        .where(DeviceRow.org_id == org_id, DeviceRow.enabled.is_(True), DeviceRow.kind == "inverter")
    )
    if t.get("site_id") is not None or t.get("tag") is not None:  # both given: narrow to the tag within the site
        if t.get("site_id") is not None:
            q = q.where(GatewayRow.site_id == int(t["site_id"]))
        if t.get("tag") is not None:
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
            .where(GatewayRow.org_id == org_id, GatewayRow.code.in_(codes))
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
        self._inflight: dict[asyncio.Task[None], set[int]] = {}
        self._running: set[int] = set()  # command ids of the tasks above
        self.gate = gate or ControlGate()
        self.now = now  # clock for status times, expiry and curtailments (keepalive uses the same one)

    @property
    def sessions(self) -> async_sessionmaker[AsyncSession]:
        return self._sessions

    def _on_notify(self, *_: object) -> None:
        self._wake.set()

    async def run(self) -> None:
        while True:
            try:
                await self._listener.ensure()
                await self.dispatch_pending()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log_loop_error(log, "command runner", e)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), self.poll_s)
            self._wake.clear()

    async def close(self, drain_s: float = 30.0) -> None:
        """Let running commands finish (they are on the wire), then disconnect."""
        if self._inflight:
            _, late = await asyncio.wait(list(self._inflight), timeout=drain_s)
            for t in late:
                t.cancel()
        await self._listener.close()
        await self._engine.dispose()

    async def run_pending(self) -> int:
        """Dispatch approved commands and wait until all of them finished (tests, one-shot runs)."""
        n = await self.dispatch_pending()
        while self._inflight:
            await asyncio.gather(*list(self._inflight), return_exceptions=True)
        return n

    async def dispatch_pending(self) -> int:
        """Expire stale commands, then start approved ones (oldest first).

        Commands on disjoint devices run in parallel; a command that shares a device with an
        earlier one waits for it, so writes to one device keep their order.
        """
        async with self._sessions() as s, s.begin():
            await self._fail_interrupted(s)
            await expire_due(s, org_id=self.org_id, now=self.now())
        n = 0
        while (claimed := await self._claim()) is not None:
            n += 1
            cmd_id, refs, slaves = claimed
            if not refs:
                continue
            ids = {r.device_id for r in refs}
            deps = [t for t, d in self._inflight.items() if d & ids]
            task = asyncio.create_task(self._execute(cmd_id, refs, slaves, deps), name=f"command-{cmd_id}")
            self._inflight[task] = ids
            self._running.add(cmd_id)
            task.add_done_callback(lambda t, cmd_id=cmd_id: self._finished(t, cmd_id))
        return n

    def _finished(self, task: asyncio.Task[None], cmd_id: int) -> None:
        self._inflight.pop(task, None)
        self._running.discard(cmd_id)
        if not task.cancelled() and (e := task.exception()) is not None:
            log_loop_error(log, f"command {cmd_id}", e)

    async def _fail_interrupted(self, s: AsyncSession) -> None:
        """Close commands left in 'sent' by a stopped collector or a lost database write (D-098).

        One collector executes an org's commands, so a sent command that is not running here has no owner.
        Left open it would block the scheduler on its devices forever.
        """
        rows = await s.scalars(
            select(CommandRow)
            .where(
                CommandRow.org_id == self.org_id,
                CommandRow.status == Status.SENT.value,
                CommandRow.id.not_in(self._running),
            )
            .with_for_update(skip_locked=True)
        )
        for cmd in rows.all():
            cmd.result = {"ok": 0, "failed": 0, "devices": {}, "error": INTERRUPTED_MSG}
            await advance(s, cmd, Status.FAILED, data={"error": INTERRUPTED_MSG}, now=self.now())
            s.add(
                EventRow(
                    org_id=cmd.org_id,
                    ts=self.now(),
                    site_id=cmd.site_id,
                    device_id=cmd.device_id,
                    kind="command",
                    severity="warning",
                    code="command_interrupted",
                    message=f"Komut #{cmd.id} yarıda kaldı; cihazlara yazılmış olabilir, durumlarını kontrol edin",
                    data={"command_id": cmd.id},
                )
            )
            log.warning("command %s: interrupted, marked failed", cmd.id)

    async def _claim(self) -> tuple[int, list[DeviceRef], dict[str, set[int]]] | None:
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
            await advance(s, cmd, Status.QUEUED, now=self.now())
            if not is_release(cmd.cmd_type, cmd.params) and not (await license_status(s)).writes_allowed:
                await advance(s, cmd, Status.FAILED, data={"error": READONLY_MSG}, now=self.now())
                return cmd.id, [], {}
            refs, slaves = await target_devices(s, cmd.org_id, cmd.target or {})
            if not refs:
                await advance(s, cmd, Status.FAILED, data={"error": "hedefte etkin cihaz yok"}, now=self.now())
            return cmd.id, refs, slaves

    async def _execute(
        self, cmd_id: int, refs: list[DeviceRef], slaves: dict[str, set[int]], deps: list[asyncio.Task[None]]
    ) -> None:
        async with self.gate.claim(r.device_id for r in refs):
            if deps:
                await asyncio.gather(*deps, return_exceptions=True)
            async with self._sessions() as s, s.begin():
                cmd = await s.get(CommandRow, cmd_id)
                assert cmd is not None
                await advance(s, cmd, Status.SENT, data={"devices": len(refs)}, now=self.now())
                cmd_type, params, mode = CommandType(cmd.cmd_type), dict(cmd.params or {}), cmd.mode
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

    async def _finish(
        self, s: AsyncSession, cmd: CommandRow, results: dict[int, DeviceResult], status: Status, error: str | None
    ) -> None:
        ok = sum(r.ok for r in results.values())
        cmd.attempts = max((r.attempts for r in results.values()), default=0)
        cmd.result = {
            "ok": ok,
            "failed": len(results) - ok,
            "devices": {str(k): v.to_json() for k, v in sorted(results.items())},
            **({"error": error} if error else {}),
        }
        await advance(s, cmd, status, data={"ok": ok, "failed": len(results) - ok}, now=self.now())
