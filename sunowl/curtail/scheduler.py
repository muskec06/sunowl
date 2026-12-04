"""Scheduler (Faz 6/03b): turns the curtailment plan into commands.

Every tick it builds the plan for "now" from the stored rules (calendar + price) and the hourly prices,
for sites whose automatic mode is on, and compares it with the active curtailments:
  - a device that should be limited to another % gets a ``set_power`` command (dynamic + keepalive);
  - a device the scheduler limited earlier that should be free gets ``reset_power``;
  - a device whose scheduler limit is still right gets its lease (``until``) extended.
Commands go through the command table like any other (actor ``scheduler``, explicit device targets).
Manual limits win: devices limited by a person are left alone until that limit ends.
If the scheduler stops, leases run out, keepalive stops refreshing and inverters return to 100 % (D-062).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from sunowl.control.commands import FINAL, CommandRequest, CommandType, Target
from sunowl.control.service import create_command
from sunowl.core.models import CurtailMode, Fleet
from sunowl.curtail.price_rules import PriceRule, price_windows
from sunowl.curtail.schedule import ScheduleRule, build_plan, setpoint_at
from sunowl.db.license import license_status
from sunowl.db.schema import CommandRow, CurtailmentRow, CurtailRuleRow, DeviceRow, GatewayRow, OrgRow, SiteRow
from sunowl.prices.store import load_prices

log = logging.getLogger(__name__)
ACTOR = "scheduler"
PRICE_HISTORY = timedelta(hours=24)  # for hysteresis / minimum hold state


@dataclass
class Rules:
    schedule: list[ScheduleRule] = field(default_factory=lambda: [])
    price: list[PriceRule] = field(default_factory=lambda: [])
    invalid: list[str] = field(default_factory=lambda: [])


def parse_rules(rows: Sequence[CurtailRuleRow]) -> Rules:
    out = Rules()
    for r in rows:
        if not r.enabled:
            continue
        try:
            spec = {**r.spec, "name": r.name}
            if r.kind == "schedule":
                out.schedule.append(ScheduleRule.model_validate(spec))
            elif r.kind == "price":
                out.price.append(PriceRule.model_validate(spec))
            else:
                out.invalid.append(r.name)
        except ValidationError:
            out.invalid.append(r.name)
    return out


@dataclass
class TickResult:
    commands: int = 0
    devices_set: int = 0
    devices_reset: int = 0
    extended: int = 0
    manual_skipped: int = 0
    locked_skipped: int = 0  # auto devices behind a write-locked gateway (D-090)
    license_readonly: bool = False
    desired: dict[int, float | None] = field(default_factory=lambda: {})


class Scheduler:
    def __init__(
        self,
        fleet: Fleet,
        sessions: async_sessionmaker[AsyncSession],
        *,
        lease_s: float = 300,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.fleet, self.sessions, self.lease, self.now = fleet, sessions, timedelta(seconds=lease_s), now
        self.org_id = fleet.org.id

    async def plan_now(self, s: AsyncSession, t: datetime) -> tuple[dict[int, float | None], set[int]]:
        """Desired % per device id of auto sites (None = no limit), and the device ids of auto sites."""
        rules = parse_rules(list(await s.scalars(select(CurtailRuleRow).where(CurtailRuleRow.org_id == self.org_id))))
        for name in rules.invalid:
            log.warning("curtail rule %r is invalid; skipped", name)
        org = await s.get(OrgRow, self.org_id)
        holidays = [date.fromisoformat(d) for d in ((org.settings or {}) if org else {}).get("holidays", [])]
        prices = [(p.ts, p.price) for p in await load_prices(s, self.org_id, t - PRICE_HISTORY, t + timedelta(hours=1))]
        plan = build_plan(
            self.fleet,
            rules.schedule,
            t,
            t + timedelta(minutes=15),
            holidays,
            extra=price_windows(rules.price, prices),
        )
        devs = await s.execute(
            select(DeviceRow.id, DeviceRow.name, SiteRow.code, SiteRow.auto_curtail)
            .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
            .join(SiteRow, SiteRow.id == GatewayRow.site_id)
            .where(DeviceRow.org_id == self.org_id, DeviceRow.enabled.is_(True), SiteRow.active.is_(True))
        )
        desired: dict[int, float | None] = {}
        auto: set[int] = set()
        for dev_id, name, site, on in devs.all():
            if not on:
                continue
            auto.add(dev_id)
            segs = plan.get((site, name))
            pct = setpoint_at(segs, t) if segs else None
            desired[dev_id] = None if pct is None or pct >= 100 else pct
        return desired, auto

    async def tick(self) -> TickResult:
        t = self.now()
        out = TickResult()
        async with self.sessions() as s, s.begin():
            desired, auto = await self.plan_now(s, t)
            if not (await license_status(s, t)).writes_allowed:  # read-only licence: only lift own limits
                out.license_readonly = True
                desired = dict.fromkeys(auto)
            out.desired = desired
            current = {
                c.device_id: (c, by)
                for c, by in (
                    await s.execute(
                        select(CurtailmentRow, CommandRow.requested_by)
                        .outerjoin(CommandRow, CommandRow.id == CurtailmentRow.command_id)
                        .where(CurtailmentRow.org_id == self.org_id)
                    )
                ).all()
            }
            busy: set[int] = set()
            for cmd in await s.scalars(
                select(CommandRow).where(
                    CommandRow.org_id == self.org_id,
                    CommandRow.requested_by == ACTOR,
                    CommandRow.status.not_in([st.value for st in FINAL]),
                )
            ):
                busy.update(int(i) for i in (cmd.target or {}).get("devices", []))
            sites: dict[int, int] = {}
            for dev_id, site_id, writes in (
                await s.execute(
                    select(DeviceRow.id, GatewayRow.site_id, GatewayRow.writes)
                    .join(GatewayRow, GatewayRow.id == DeviceRow.gateway_id)
                    .where(DeviceRow.org_id == self.org_id)
                )
            ).all():
                if writes:
                    sites[dev_id] = site_id
                else:  # write-locked gateway (D-090): the plan never touches it
                    busy.add(dev_id)
                    out.locked_skipped += dev_id in auto
            to_set: dict[tuple[int, float], list[int]] = {}
            to_reset: dict[int, list[int]] = {}
            owned_ids = {d for d, (_, by) in current.items() if by == ACTOR}
            for dev in sorted(auto | owned_ids):
                if dev in busy:
                    continue
                want = desired.get(dev) if dev in auto else None
                cur = current.get(dev)
                if cur is not None and cur[1] != ACTOR:
                    out.manual_skipped += want is not None
                    continue  # a person's limit wins until it ends
                row = cur[0] if cur else None
                if want is None:
                    if row is not None:
                        to_reset.setdefault(sites[dev], []).append(dev)
                elif row is not None and row.pct == want and row.mode == CurtailMode.DYNAMIC.value:
                    row.until = t + self.lease
                    out.extended += 1
                else:
                    to_set.setdefault((sites[dev], want), []).append(dev)
            for (_, pct), ids in sorted(to_set.items()):
                await self._command(s, t, CommandType.SET_POWER, ids, pct)
                out.commands += 1
                out.devices_set += len(ids)
            for _, ids in sorted(to_reset.items()):
                await self._command(s, t, CommandType.RESET_POWER, ids, None)
                out.commands += 1
                out.devices_reset += len(ids)
        return out

    async def _command(
        self, s: AsyncSession, t: datetime, kind: CommandType, ids: list[int], pct: float | None
    ) -> CommandRow:
        params: dict[str, Any] = {"cmd_type": kind, "target": Target(devices=tuple(ids)), "reason": "otomatik plan"}
        if kind is CommandType.SET_POWER:
            params |= {"pct": pct, "mode": CurtailMode.DYNAMIC, "until": t + self.lease}
        return await create_command(
            s, org_id=self.org_id, actor=ACTOR, role="operator", req=CommandRequest(**params), now=t
        )

    async def run(self, stop: asyncio.Event, period_s: float = 60) -> None:
        while not stop.is_set():
            try:
                r = await self.tick()
                if r.commands:
                    log.info("scheduler: %d commands (%d set, %d reset)", r.commands, r.devices_set, r.devices_reset)
            except Exception:
                log.exception("scheduler tick")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), period_s)
