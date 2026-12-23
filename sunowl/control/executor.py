"""Command executor: profile capability -> write steps -> read-back -> power ceiling check.

Device I/O goes only through the gateway worker queue at COMMAND priority (one request at a time
per RS-485 line). Nothing here knows registers: everything comes from the profile capability.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

from sunowl.collector.worker import Priority, WritesLocked
from sunowl.control.commands import CommandType
from sunowl.drivers.codec import (
    apply_sf,
    decode_point,
    decode_step,
    encode_step,
    resolve_step_number,
    step_size,
)
from sunowl.drivers.profile import CapabilityName, Profile, Variant
from sunowl.drivers.transport import BROADCAST

POWER_POINT = "ac_power_w"


class Worker(Protocol):
    async def read(self, slave: int, fc: int, address: int, count: int, priority: Priority = ...) -> list[int]: ...
    async def write(self, slave: int, address: int, values: list[int], fc: int = 6) -> None: ...


@dataclass(frozen=True)
class DeviceRef:
    device_id: int
    gateway: str
    slave: int
    profile: str
    nominal_w: float


@dataclass
class DeviceResult:
    ok: bool = False
    error: str | None = None
    attempts: int = 0
    broadcast: bool = False
    readback: dict[str, float] = field(default_factory=dict[str, float])
    power_w: float | None = None
    ceiling_w: float | None = None
    duration_s: float = 0.0
    readback_s: float | None = None  # written and read back (before any ceiling wait)

    def to_json(self) -> dict[str, Any]:
        d: dict[str, Any] = {"ok": self.ok, "attempts": self.attempts, "duration_s": round(self.duration_s, 2)}
        if self.error:
            d["error"] = self.error
        if self.broadcast:
            d["broadcast"] = True
        if self.readback:
            d["readback"] = self.readback
        if self.power_w is not None:
            d["power_w"] = round(self.power_w, 1)
        if self.ceiling_w is not None:
            d["ceiling_w"] = round(self.ceiling_w, 1)
        if self.readback_s is not None:
            d["readback_s"] = round(self.readback_s, 2)
        return d


@dataclass(frozen=True)
class Plan:
    """What to do on one profile: the capability variant, its parameters and the power ceiling (%)."""

    variant: Variant
    params: dict[str, float | int]
    ceiling_pct: float | None


class PlanError(ValueError):
    pass


def plan_for(profile: Profile, cmd_type: CommandType, params: Mapping[str, Any], mode: str | None) -> Plan:
    caps = profile.capabilities
    try:
        if cmd_type is CommandType.SET_POWER:
            pct = float(params["pct"])
            v = caps[CapabilityName.SET_ACTIVE_POWER].select(mode or "dynamic")
            return Plan(v, {"percent": pct}, pct)
        if cmd_type is CommandType.RESET_POWER:
            return Plan(caps[CapabilityName.RESET_ACTIVE_POWER].select(), {}, None)
        if cmd_type in (CommandType.REMOTE_ON, CommandType.REMOTE_OFF):
            cap = caps[CapabilityName.REMOTE_ON_OFF]
            key = "on" if cmd_type is CommandType.REMOTE_ON else "off"
            values = cap.params["state"].values or {}
            return Plan(cap.select(), {"state": values[key]}, 0.0 if key == "off" else None)
        if cmd_type is CommandType.SET_REACTIVE:
            return Plan(
                caps[CapabilityName.SET_REACTIVE_POWER].select("permanent"), {"q_pct": float(params["q_pct"])}, None
            )
        if cmd_type is CommandType.SET_POWER_FACTOR:
            return Plan(caps[CapabilityName.SET_POWER_FACTOR].select("permanent"), {"pf": float(params["pf"])}, None)
        if cmd_type is CommandType.RESET_REACTIVE:
            return Plan(caps[CapabilityName.RESET_REACTIVE_POWER].select(), {}, None)
        return Plan(caps[CapabilityName.RESET_ALARMS].select(), {}, None)
    except KeyError as e:
        raise PlanError(f"{profile.meta.id}: {cmd_type.value} desteklenmiyor ({e})") from None


@dataclass
class ExecConfig:
    retries: int = 2  # extra attempts per device after the first
    settle_s: float = 0.2  # wait between writes and read-back
    verify_timeout_s: float = 90.0  # ramp (ABB default 60 s full scale) + margin
    poll_s: float = 2.0
    ceiling_tolerance: float = 0.02  # of nominal power
    broadcast: bool = True  # use broadcast when a whole gateway is targeted and the profile allows it


class Executor:
    def __init__(
        self,
        workers: Mapping[str, Worker],
        profiles: Mapping[str, Profile],
        config: ExecConfig | None = None,
        *,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self.workers = workers
        self.profiles = profiles
        self.cfg = config or ExecConfig()
        self._sleep = sleep
        self._now = monotonic

    async def execute(
        self,
        cmd_type: CommandType,
        params: Mapping[str, Any],
        mode: str | None,
        devices: Iterable[DeviceRef],
        *,
        gateway_slaves: Mapping[str, set[int]] | None = None,
        verify_ceiling: bool = True,
        retries: int | None = None,
    ) -> dict[int, DeviceResult]:
        """Run one command on ``devices``; gateways in parallel, per-device result.

        ``gateway_slaves`` lists every known slave per gateway, disabled ones too; a gateway whose slaves are all
        targeted (and share one broadcast-capable profile) gets a single broadcast write.
        ``retries`` overrides the configured extra attempts per device.;

        """
        results: dict[int, DeviceResult] = {}
        by_gw: dict[str, list[DeviceRef]] = {}
        for d in devices:
            if d.gateway not in self.workers:
                results[d.device_id] = DeviceResult(error=f"gateway çalışmıyor: {d.gateway}")
            elif d.profile not in self.profiles:
                results[d.device_id] = DeviceResult(error=f"profil yok: {d.profile}")
            else:
                by_gw.setdefault(d.gateway, []).append(d)
        jobs = [
            self._gateway(gw, devs, cmd_type, params, mode, (gateway_slaves or {}).get(gw), verify_ceiling, retries)
            for gw, devs in by_gw.items()
        ]
        for part in await asyncio.gather(*jobs):
            results.update(part)
        return results

    async def _gateway(
        self,
        gw: str,
        devs: list[DeviceRef],
        cmd_type: CommandType,
        params: Mapping[str, Any],
        mode: str | None,
        all_slaves: set[int] | None,
        verify_ceiling: bool = True,
        retries: int | None = None,
    ) -> dict[int, DeviceResult]:
        worker = self.workers[gw]
        plans: dict[int, Plan] = {}
        results: dict[int, DeviceResult] = {}
        for d in devs:
            try:
                plan = plan_for(self.profiles[d.profile], cmd_type, params, mode)
                plans[d.device_id] = plan if verify_ceiling else Plan(plan.variant, plan.params, None)
            except PlanError as e:
                results[d.device_id] = DeviceResult(error=str(e))
        todo = [d for d in devs if d.device_id in plans]
        broadcast_done = False
        if self._can_broadcast(todo, all_slaves):
            profile = self.profiles[todo[0].profile]
            try:
                await self._write_steps(worker, BROADCAST, profile, plans[todo[0].device_id])
                broadcast_done = True
                await self._sleep(self.cfg.settle_s)
            except Exception:  # fall back to unicast writes
                broadcast_done = False
        outs = await asyncio.gather(
            *(
                self._device(worker, d, plans[d.device_id], skip_first_write=broadcast_done, retries=retries)
                for d in todo
            )
        )
        results.update({d.device_id: r for d, r in zip(todo, outs, strict=True)})
        return results

    def _can_broadcast(self, devs: list[DeviceRef], all_slaves: set[int] | None) -> bool:
        if not self.cfg.broadcast or len(devs) < 2 or not all_slaves:
            return False
        profiles = {d.profile for d in devs}
        if len(profiles) != 1 or not self.profiles[next(iter(profiles))].transport.broadcast_write:
            return False
        return {d.slave for d in devs} == all_slaves

    async def _write_steps(self, worker: Worker, slave: int, profile: Profile, plan: Plan) -> None:
        order = profile.transport.default_word_order
        for step in plan.variant.steps:
            address = profile.protocol_address(step.address)
            regs = encode_step(resolve_step_number(step.value, plan.params), step.type, order)
            check = step.if_differs and slave != BROADCAST
            if check and await worker.read(slave, 3, address, len(regs), Priority.COMMAND) == regs:
                continue
            await worker.write(slave, address, regs, step.fc)

    async def _readback(
        self, worker: Worker, d: DeviceRef, profile: Profile, plan: Plan
    ) -> tuple[bool, dict[str, float]]:
        seen: dict[str, float] = {}
        ok = True
        order = profile.transport.default_word_order
        for rb in plan.variant.readback:
            regs = await worker.read(
                d.slave, rb.fc, profile.protocol_address(rb.address), step_size(rb.type), Priority.COMMAND
            )
            v = decode_step(regs, rb.type, order)
            seen[str(rb.address)] = round(v, 4) if rb.type == "f32" else v
            if not abs(v - resolve_step_number(rb.expect, plan.params)) <= rb.tolerance + (
                1e-4 if rb.type == "f32" else 0
            ):
                ok = False
        return ok, seen

    async def _power(self, worker: Worker, d: DeviceRef, profile: Profile) -> float | None:
        p = profile.point(POWER_POINT)
        regs = await worker.read(
            d.slave, profile.fc_of(p), profile.protocol_address(p.address), p.size, Priority.COMMAND
        )
        v = decode_point(p, regs, profile.word_order_of(p))
        if p.scale_sf is not None:  # SunSpec: separate power-of-ten exponent register
            sp = profile.point(p.scale_sf)
            sregs = await worker.read(
                d.slave, profile.fc_of(sp), profile.protocol_address(sp.address), 1, Priority.COMMAND
            )
            v = apply_sf(v, decode_point(sp, sregs, profile.word_order_of(sp)), p.sf_step)
        return float(v) if isinstance(v, int | float) else None

    async def _device(
        self, worker: Worker, d: DeviceRef, plan: Plan, *, skip_first_write: bool, retries: int | None = None
    ) -> DeviceResult:
        profile = self.profiles[d.profile]
        res = DeviceResult(broadcast=skip_first_write)
        t0 = self._now()
        for attempt in range(1 + (self.cfg.retries if retries is None else retries)):
            res.attempts = attempt + 1
            try:
                if attempt > 0 or not skip_first_write:
                    await self._write_steps(worker, d.slave, profile, plan)
                    await self._sleep(self.cfg.settle_s)
                ok, res.readback = await self._readback(worker, d, profile, plan)
            except WritesLocked as e:  # D-090: never retried, never ok
                res.error = str(e)
                res.duration_s = self._now() - t0
                return res
            except Exception as e:  # transport/modbus errors -> retry
                res.error = f"{type(e).__name__}: {e}"
                continue
            if ok:
                res.error = None
                res.readback_s = self._now() - t0
                break
            res.error = "geri okuma uyuşmuyor"
        else:
            res.duration_s = self._now() - t0
            return res
        if plan.ceiling_pct is not None:
            await self._check_ceiling(worker, d, profile, plan.ceiling_pct, res)
        else:
            res.ok = True
        res.duration_s = self._now() - t0
        return res

    async def _check_ceiling(
        self, worker: Worker, d: DeviceRef, profile: Profile, pct: float, res: DeviceResult
    ) -> None:
        """After the ramp, measured AC power must be at or below the new ceiling."""
        res.ceiling_w = d.nominal_w * (pct / 100 + self.cfg.ceiling_tolerance)
        deadline = self._now() + self.cfg.verify_timeout_s
        while True:
            try:
                res.power_w = await self._power(worker, d, profile)
            except Exception as e:
                res.error = f"güç okunamadı: {type(e).__name__}"
            else:
                if res.power_w is not None and res.power_w <= res.ceiling_w:
                    res.ok, res.error = True, None
                    return
                res.error = "güç tavanın üstünde"
            if self._now() >= deadline:
                return
            await self._sleep(self.cfg.poll_s)
