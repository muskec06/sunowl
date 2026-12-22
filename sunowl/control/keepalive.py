"""Active curtailments: dynamic keepalive and forgotten permanent limits (D-007, Faz 4/03).

Dynamic limits are re-written at half the inverter timeout; if the collector stops, the inverter
returns to 100% by itself. Permanent limits never time out, so past their planned end (or after
``permanent_reminder_h`` without one) a warning event is raised once.

Keepalive refreshes continue an already approved, audited command (``command_id``); they are not
new commands. Only failures are written to the audit log and as events.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import Counter
from collections.abc import AsyncGenerator, Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sunowl.control.commands import CommandType
from sunowl.control.executor import DeviceRef, DeviceResult, Executor
from sunowl.control.service import load_policy
from sunowl.core.logs import log_loop_error
from sunowl.db.schema import (
    AuditRow,
    CommandRow,
    CurtailIntervalRow,
    CurtailmentRow,
    DeviceRow,
    EventRow,
    GatewayRow,
)

log = logging.getLogger(__name__)
FAIL_EVENT_AFTER = 2  # consecutive keepalive failures before a warning event


def _utcnow() -> datetime:
    return datetime.now(UTC)


class ControlGate:
    """Per-device ownership between command dispatch and keepalive, so their writes never interleave on a device.

    A command only waits for refreshes of its own devices, never for another device or site (D-098).
    """

    def __init__(self, busy: Counter[int] | None = None) -> None:
        self.busy: Counter[int] = busy if busy is not None else Counter()  # owned by queued/running commands
        self._claims: Counter[int] = Counter()  # commands seen per device: detects a command between query and write
        self._refreshing: set[int] = set()
        self._released = asyncio.Condition()

    @contextlib.asynccontextmanager
    async def claim(self, device_ids: Iterable[int]) -> AsyncGenerator[None]:
        ids = Counter(set(device_ids))
        self.busy += ids  # first, so that no new refresh starts on these devices
        self._claims += ids
        try:
            async with self._released:
                await self._released.wait_for(lambda: self._refreshing.isdisjoint(ids))
            yield
        finally:
            self.busy -= ids  # drops zero counts, so `id in busy` means "owned"

    def claims(self) -> Counter[int]:
        """Snapshot to pass to ``refresh``; take it before reading the limits from the database."""
        return self._claims.copy()

    @contextlib.asynccontextmanager
    async def refresh(self, device_id: int, seen: Counter[int]) -> AsyncGenerator[bool]:
        """Yields False when a command owns the device or has owned it since ``seen``: the limit may be outdated."""
        if device_id in self.busy or self._claims[device_id] != seen[device_id]:
            yield False
            return
        self._refreshing.add(device_id)
        try:
            yield True
        finally:
            self._refreshing.discard(device_id)
            async with self._released:
                self._released.notify_all()


async def track_intervals(
    session: AsyncSession, org_id: str, devices: list[int], pct: float | None, command_id: int | None, now: datetime
) -> None:
    """Keep the limit history: close open intervals that differ from ``pct`` (None = no limit), open new ones."""
    open_rows = {
        r.device_id: r
        for r in await session.scalars(
            select(CurtailIntervalRow).where(
                CurtailIntervalRow.device_id.in_(devices), CurtailIntervalRow.end.is_(None)
            )
        )
    }
    for dev in devices:
        row = open_rows.get(dev)
        if row is not None and pct is not None and row.pct == pct:
            row.command_id = command_id or row.command_id
            continue
        if row is not None:
            row.end = now
        if pct is not None and pct < 100:
            session.add(CurtailIntervalRow(org_id=org_id, device_id=dev, command_id=command_id, pct=pct, start=now))


async def record(session: AsyncSession, cmd: CommandRow, results: dict[int, DeviceResult], now: datetime) -> None:
    """Update active curtailments after a command finished."""
    ok = [i for i, r in results.items() if r.ok]
    if not ok:
        return
    cmd_type = CommandType(cmd.cmd_type)
    pct = float((cmd.params or {}).get("pct", 100))
    if cmd_type is CommandType.RESET_POWER or (cmd_type is CommandType.SET_POWER and pct >= 100):
        await session.execute(delete(CurtailmentRow).where(CurtailmentRow.device_id.in_(ok)))
        await track_intervals(session, cmd.org_id, ok, None, cmd.id, now)
        return
    if cmd_type is not CommandType.SET_POWER:
        return
    until_raw = (cmd.params or {}).get("until")
    until = datetime.fromisoformat(until_raw) if isinstance(until_raw, str) else None
    sites = dict(
        (
            await session.execute(
                select(DeviceRow.id, GatewayRow.site_id)
                .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
                .where(DeviceRow.id.in_(ok))
            )
        ).all()
    )
    await track_intervals(session, cmd.org_id, ok, pct, cmd.id, now)
    for dev in ok:
        values: dict[str, Any] = {
            "org_id": cmd.org_id,
            "site_id": sites[dev],
            "command_id": cmd.id,
            "mode": cmd.mode or "dynamic",
            "pct": pct,
            "set_at": now,
            "refreshed_at": now,
            "until": until,
            "failures": 0,
            "last_error": None,
            "warned_at": None,
        }
        stmt = insert(CurtailmentRow).values(device_id=dev, **values)
        await session.execute(stmt.on_conflict_do_update(index_elements=["device_id"], set_=values))


@dataclass
class TickResult:
    refreshed: int = 0
    failed: int = 0
    warned: int = 0
    lapsed: int = 0


@dataclass(frozen=True)
class _Due:
    """An active dynamic limit to re-write (detached from the database session)."""

    ref: DeviceRef
    name: str
    site_id: int
    command_id: int | None
    pct: float
    set_at: datetime
    until: datetime | None
    failures: int


class KeepAlive:
    """Refreshes run per gateway and in the background: a silent site never delays another one (D-098)."""

    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        org_id: str,
        executor: Executor,
        *,
        gate: ControlGate | None = None,
        tick_s: float = 5.0,
        now: Callable[[], datetime] = _utcnow,
    ) -> None:
        self.sessions = sessions
        self.org_id = org_id
        self.executor = executor
        self.gate = gate or ControlGate()
        self.tick_s = tick_s
        self.now = now
        self._inflight: set[int] = set()  # devices with a refresh queued or running
        self._tasks: set[asyncio.Task[None]] = set()
        self._retry_at: dict[int, datetime] = {}  # devices that keep failing: next attempt

    async def run(self) -> None:
        try:
            while True:
                try:
                    await self._start(TickResult())
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    log_loop_error(log, "keepalive", e)
                await asyncio.sleep(self.tick_s)
        finally:
            for task in self._tasks:
                task.cancel()
            await asyncio.gather(*self._tasks, return_exceptions=True)

    async def tick(self) -> TickResult:
        """One pass, waiting for every refresh it started (``run`` does not wait)."""
        out = TickResult()
        await asyncio.gather(*await self._start(out))
        return out

    async def _start(self, out: TickResult) -> list[asyncio.Task[None]]:
        """Start refreshing the due limits; returns the started tasks, which add their counts to ``out``."""
        seen = self.gate.claims()
        async with self.sessions() as s, s.begin():
            policy = await load_policy(s, self.org_id)
            t = self.now()
            half = timedelta(seconds=policy.dynamic_timeout_s / 2)
            out.lapsed = await self._lapse(s, t)
            due = await s.execute(
                select(CurtailmentRow, DeviceRow, GatewayRow.code)
                .join(DeviceRow, DeviceRow.id == CurtailmentRow.device_id)
                .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
                .where(
                    CurtailmentRow.org_id == self.org_id,
                    CurtailmentRow.mode == "dynamic",
                    CurtailmentRow.refreshed_at <= t - half,
                )
                .order_by(CurtailmentRow.device_id)
            )
            batches: dict[tuple[str, bool], list[_Due]] = {}  # failing devices apart from the healthy ones
            for c, d, code in due.all():
                if d.id in self._inflight or d.id in self.gate.busy:
                    continue
                if c.failures > FAIL_EVENT_AFTER and self._retry_at.get(d.id, t) > t:
                    continue
                ref = DeviceRef(d.id, code, d.slave_id, d.profile, d.nominal_kw * 1000)
                batches.setdefault((code, c.failures > 0), []).append(
                    _Due(ref, d.name, c.site_id, c.command_id, c.pct, c.set_at, c.until, c.failures)
                )
            out.warned = await self._forgotten(s, t, policy.permanent_reminder_h)
        tasks: list[asyncio.Task[None]] = []
        for (code, failing), batch in batches.items():
            ids = {x.ref.device_id for x in batch}
            self._inflight |= ids
            task = asyncio.create_task(self._refresh(batch, failing, seen, half, out), name=f"keepalive-{code}")
            self._tasks.add(task)
            task.add_done_callback(lambda done, ids=ids: self._done(done, ids))
            tasks.append(task)
        return tasks

    def _done(self, task: asyncio.Task[None], ids: set[int]) -> None:
        self._tasks.discard(task)
        self._inflight -= ids
        if not task.cancelled() and (e := task.exception()) is not None:
            log_loop_error(log, "keepalive", e)

    async def _refresh(
        self, batch: list[_Due], failing: bool, seen: Counter[int], half: timedelta, out: TickResult
    ) -> None:
        """Re-write the limits of one gateway. Failing devices go one by one and without retries, so they
        hold at most one place in the line queue."""
        if failing:
            results = [await self._write(x, seen, 0) for x in batch]
        else:
            results = await asyncio.gather(*(self._write(x, seen, None) for x in batch))
        async with self.sessions() as s, s.begin():
            for x, res in zip(batch, results, strict=True):
                if res is not None:
                    await self._store(s, x, *res, half, out)

    async def _write(self, x: _Due, seen: Counter[int], retries: int | None) -> tuple[DeviceResult, datetime] | None:
        async with self.gate.refresh(x.ref.device_id, seen) as current:
            if not current or (x.until is not None and x.until <= self.now()):
                return None
            started = self.now()
            try:
                results = await self.executor.execute(
                    CommandType.SET_POWER, {"pct": x.pct}, "dynamic", [x.ref], verify_ceiling=False, retries=retries
                )
                res = results[x.ref.device_id]
            except Exception as e:
                res = DeviceResult(error=f"{type(e).__name__}: {e}")
            return res, started  # before the write: the inverter's own timeout never runs out earlier than we think

    async def _store(
        self, s: AsyncSession, x: _Due, r: DeviceResult, at: datetime, half: timedelta, out: TickResult
    ) -> None:
        dev = x.ref.device_id
        c = await s.scalar(
            select(CurtailmentRow)
            .where(CurtailmentRow.device_id == dev, CurtailmentRow.set_at == x.set_at)
            .with_for_update()
        )
        if c is None or c.command_id != x.command_id:  # a command replaced or lifted the limit meanwhile
            return
        if r.ok:
            c.refreshed_at, c.failures, c.last_error = at, 0, None
            self._retry_at.pop(dev, None)
            out.refreshed += 1
            return
        t = self.now()
        self._retry_at[dev] = t + half
        c.failures += 1
        c.last_error = r.error or "bilinmeyen hata"
        out.failed += 1
        s.add(
            AuditRow(
                org_id=self.org_id,
                actor="system",
                action="keepalive.failed",
                target=f"device:{dev}",
                data={"command_id": c.command_id, "pct": c.pct, "failures": c.failures, "error": c.last_error},
            )
        )
        if c.failures == FAIL_EVENT_AFTER:
            s.add(
                EventRow(
                    org_id=self.org_id,
                    ts=t,
                    site_id=c.site_id,
                    device_id=dev,
                    kind="command",
                    severity="warning",
                    code="keepalive_failed",
                    message=f"{x.name}: %{c.pct:g} kısıtlaması yenilenemiyor; zaman aşımında %100'e döner",
                    data={"command_id": c.command_id, "error": c.last_error},
                )
            )

    async def _lapse(self, s: AsyncSession, t: datetime) -> int:
        """Dynamic limits past their ``until`` (e.g. a scheduler lease that was not extended) are no longer
        refreshed: the row is dropped and the inverter returns to 100 % by itself after its timeout (D-062)."""
        rows = list(
            await s.scalars(
                select(CurtailmentRow).where(
                    CurtailmentRow.org_id == self.org_id,
                    CurtailmentRow.mode == "dynamic",
                    CurtailmentRow.until.is_not(None),
                    CurtailmentRow.until <= t,
                )
            )
        )
        for c in rows:
            s.add(
                AuditRow(
                    org_id=self.org_id,
                    actor="system",
                    action="keepalive.lapsed",
                    target=f"device:{c.device_id}",
                    data={"command_id": c.command_id, "pct": c.pct, "until": c.until.isoformat() if c.until else None},
                )
            )
            await track_intervals(s, self.org_id, [c.device_id], None, None, t)
            await s.delete(c)
        if rows:
            await s.flush()
        return len(rows)

    async def _forgotten(self, s: AsyncSession, t: datetime, reminder_h: int) -> int:
        rows = await s.execute(
            select(CurtailmentRow, DeviceRow.name)
            .join(DeviceRow, DeviceRow.id == CurtailmentRow.device_id)
            .where(
                CurtailmentRow.org_id == self.org_id,
                CurtailmentRow.mode == "permanent",
                CurtailmentRow.warned_at.is_(None),
                or_(
                    CurtailmentRow.until <= t,
                    (CurtailmentRow.until.is_(None)) & (CurtailmentRow.set_at <= t - timedelta(hours=reminder_h)),
                ),
            )
        )
        n = 0
        for c, name in rows.all():
            c.warned_at = t
            why = "planlanan bitiş geçti" if c.until is not None else f"{reminder_h} saattir sürüyor"
            s.add(
                EventRow(
                    org_id=self.org_id,
                    ts=t,
                    site_id=c.site_id,
                    device_id=c.device_id,
                    kind="command",
                    severity="warning",
                    code="forgotten_curtailment",
                    message=f"{name}: kalıcı %{c.pct:g} kısıtlaması unutulmuş olabilir ({why})",
                    data={"command_id": c.command_id, "until": c.until.isoformat() if c.until else None},
                )
            )
            n += 1
        return n
