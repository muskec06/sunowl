"""Periodic block reading per gateway (fast/slow/static/optional groups) with round metrics."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sunowl.collector.worker import DeviceOffline, GatewayUnavailable, GatewayWorker, Priority
from sunowl.core.models import Device, Gateway, Polling
from sunowl.drivers.codec import Value, decode_block
from sunowl.drivers.profile import Block, Group, Profile
from sunowl.drivers.transport import ModbusException, TransportError

log = logging.getLogger(__name__)

PRIORITY = {Group.FAST: Priority.FAST, Group.SLOW: Priority.SLOW, Group.STATIC: Priority.STATIC}


def device_key(gateway_code: str, slave_id: int) -> str:
    return f"{gateway_code}/{slave_id}"


@dataclass(frozen=True)
class Reading:
    device_id: str  # "<gateway code>/<slave id>" until DB ids exist (faz-1/03)
    ts: datetime  # UTC, timezone-aware
    group: Group
    values: dict[str, Value]
    errors: tuple[str, ...] = ()


@dataclass
class RoundStats:
    gateway: str
    group: Group
    started: datetime
    duration_s: float = 0.0
    requests: int = 0
    errors: int = 0
    skipped: int = 0  # devices not sent (offline / gateway down)

    @property
    def error_rate(self) -> float:
        return self.errors / self.requests if self.requests else 0.0


@dataclass
class PollerMetrics:
    rounds: list[RoundStats] = field(default_factory=lambda: list[RoundStats]())
    keep: int = 200

    def add(self, r: RoundStats) -> None:
        self.rounds.append(r)
        if len(self.rounds) > self.keep:
            del self.rounds[: len(self.rounds) - self.keep]

    def last(self, group: Group) -> RoundStats | None:
        return next((r for r in reversed(self.rounds) if r.group is group), None)


class GatewayPoller:
    def __init__(
        self,
        gateway: Gateway,
        worker: GatewayWorker,
        profiles: dict[str, Profile],
        out: asyncio.Queue[Reading],
        polling: Polling,
        *,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.gateway = gateway
        self.worker = worker
        self.profiles = profiles
        self.out = out
        self.polling = gateway.polling or polling
        self.metrics = PollerMetrics()
        self._now = now
        self._tasks: list[asyncio.Task[None]] = []
        self.known: dict[int, dict[str, Value]] = {}  # last value of points that gate blocks, per slave

    def periods(self) -> dict[Group, float]:
        p = self.polling
        out = {Group.FAST: p.fast_s, Group.SLOW: p.slow_s, Group.STATIC: p.static_s}
        if p.optional_s is not None:
            out[Group.OPTIONAL] = p.optional_s
        return out

    def start(self) -> None:
        for group, period in self.periods().items():
            self._tasks.append(asyncio.create_task(self._loop(group, period), name=f"poll-{self.gateway.code}-{group}"))

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        for t in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await t
        self._tasks.clear()

    async def _loop(self, group: Group, period: float) -> None:
        loop = asyncio.get_running_loop()
        next_at = loop.time()
        while True:
            await self.run_round(group)
            next_at += period
            now = loop.time()
            if next_at < now:  # overrun: skip missed rounds, keep phase
                next_at += period * ((now - next_at) // period + 1)
            await asyncio.sleep(next_at - now)

    async def run_round(self, group: Group) -> RoundStats:
        stats = RoundStats(self.gateway.code, group, self._now())
        t0 = time.perf_counter()
        for dev in self.gateway.devices:
            if not dev.enabled:
                continue
            prof = self.profiles[dev.profile]
            known = self.known.get(dev.slave_id, {})
            blocks = [
                b for b in prof.blocks if b.group is group and all(known.get(k) == v for k, v in b.requires.items())
            ]
            if blocks:
                await self._read_device(dev, prof, blocks, group, stats)
        stats.duration_s = time.perf_counter() - t0
        self.metrics.add(stats)
        log.debug(
            "%s %s round: %.2fs, %d req, %d err",
            self.gateway.code,
            group,
            stats.duration_s,
            stats.requests,
            stats.errors,
        )
        return stats

    async def _read_device(self, dev: Device, prof: Profile, blocks: list[Block], group: Group, st: RoundStats) -> None:
        values: dict[str, Value] = {}
        errors: list[str] = []
        prio = PRIORITY.get(group, Priority.STATIC)
        for b in blocks:
            fc = prof.fc_of(b)
            try:
                regs = await self.worker.read(dev.slave_id, fc, prof.protocol_address(b.start), b.count, prio)
            except (DeviceOffline, GatewayUnavailable) as e:
                st.skipped += 1
                errors.append(f"{b.name}: {e}")
                break  # do not spend line time on the remaining blocks
            except (ModbusException, TransportError) as e:
                st.requests += 1
                st.errors += 1
                errors.append(f"{b.name}: {e}")
                continue
            st.requests += 1
            values.update(decode_block(prof, b.start, fc, regs, {**self.known.get(dev.slave_id, {}), **values}))
        gates = {k for b in prof.blocks for k in b.requires} | {p.scale_sf for p in prof.points if p.scale_sf}
        if gates & values.keys():
            self.known.setdefault(dev.slave_id, {}).update({k: values[k] for k in gates & values.keys()})
        if values or errors:
            await self.out.put(
                Reading(device_key(self.gateway.code, dev.slave_id), self._now(), group, values, tuple(errors))
            )
