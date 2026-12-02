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
from dataclasses import dataclass, field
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


@dataclass
class ControlGate:
    """Serialises command dispatch and keepalive so their writes never interleave on a device."""

    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    busy: Counter[int] = field(default_factory=Counter[int])  # devices owned by queued/running commands

    @contextlib.asynccontextmanager
    async def claim(self, device_ids: Iterable[int]) -> AsyncGenerator[None]:
        ids = Counter(set(device_ids))
        async with self.lock:
            self.busy += ids
        try:
            yield
        finally:
            self.busy -= ids  # drops zero counts, so `id in busy` means "owned"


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


class KeepAlive:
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

    async def run(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log_loop_error(log, "keepalive", e)
            await asyncio.sleep(self.tick_s)

    async def tick(self) -> TickResult:
        out = TickResult()
        async with self.sessions() as s, s.begin():
            policy = await load_policy(s, self.org_id)
            t = self.now()
            out.lapsed = await self._lapse(s, t)
            due = await s.execute(
                select(CurtailmentRow, DeviceRow, GatewayRow.code)
                .join(DeviceRow, DeviceRow.id == CurtailmentRow.device_id)
                .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
                .where(
                    CurtailmentRow.org_id == self.org_id,
                    CurtailmentRow.mode == "dynamic",
                    CurtailmentRow.refreshed_at <= t - timedelta(seconds=policy.dynamic_timeout_s / 2),
                )
                .order_by(CurtailmentRow.device_id)
            )
            rows = list(due.all())
            async with self.gate.lock:
                rows = [r for r in rows if r[0].device_id not in self.gate.busy]
                by_pct: dict[float, list[DeviceRef]] = {}
                for c, d, code in rows:
                    by_pct.setdefault(c.pct, []).append(
                        DeviceRef(d.id, code, d.slave_id, d.profile, d.nominal_kw * 1000)
                    )
                results: dict[int, DeviceResult] = {}
                for pct, refs in by_pct.items():
                    results |= await self.executor.execute(
                        CommandType.SET_POWER, {"pct": pct}, "dynamic", refs, verify_ceiling=False
                    )
            t = self.now()
            for c, d, _ in rows:
                r = results.get(d.id)
                if r is not None and r.ok:
                    c.refreshed_at, c.failures, c.last_error = t, 0, None
                    out.refreshed += 1
                    continue
                c.failures += 1
                c.last_error = (r.error if r else None) or "bilinmeyen hata"
                out.failed += 1
                s.add(
                    AuditRow(
                        org_id=self.org_id,
                        actor="system",
                        action="keepalive.failed",
                        target=f"device:{d.id}",
                        data={"command_id": c.command_id, "pct": c.pct, "failures": c.failures, "error": c.last_error},
                    )
                )
                if c.failures == FAIL_EVENT_AFTER:
                    s.add(
                        EventRow(
                            org_id=self.org_id,
                            ts=t,
                            site_id=c.site_id,
                            device_id=d.id,
                            kind="command",
                            severity="warning",
                            code="keepalive_failed",
                            message=f"{d.name}: %{c.pct:g} kısıtlaması yenilenemiyor; zaman aşımında %100'e döner",
                            data={"command_id": c.command_id, "error": c.last_error},
                        )
                    )
            out.warned = await self._forgotten(s, t, policy.permanent_reminder_h)
        return out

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
