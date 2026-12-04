"""Maintenance windows and alarm mutes (ek/03, D-091).

A window covers a site, optionally narrowed to one gateway or one device:
- ``code`` NULL: maintenance. Alarms in scope are still recorded (flagged ``data.maintenance``) but not notified;
  down production slots count as planned outage, not against availability. When the window ends, alarms still
  open in scope are reported once in a single summary notification.
- ``code`` set: mute of that alarm code only (e.g. a known bad string for a week); no summary.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.db.audit import audit
from sunowl.db.schema import DeviceRow, EventRow, GatewayRow, MaintenanceRow, NotificationRow, SiteRow

MAX_DURATION = timedelta(days=31)
SUMMARY_CODE = "MAINT_END"
RANK = {"info": 0, "warning": 1, "critical": 2}
SEV_TR = {"critical": "Kritik", "warning": "Uyarı", "info": "Bilgi"}


class MaintenanceError(ValueError):
    pass


@dataclass(frozen=True)
class Window:
    id: int
    site_id: int
    gateway_id: int | None
    device_id: int | None
    code: str | None
    start: datetime
    end: datetime  # effective: ended_at or ends_at

    def covers(self, site_id: int | None, gateway_id: int | None, device_id: int | None, code: str | None) -> bool:
        if site_id != self.site_id:
            return False
        if self.gateway_id is not None and gateway_id != self.gateway_id:
            return False
        if self.device_id is not None and device_id != self.device_id:
            return False
        return self.code is None or self.code == code

    def active(self, ts: datetime) -> bool:
        return self.start <= ts < self.end


def effective_end(row: MaintenanceRow) -> datetime:
    return row.ended_at if row.ended_at is not None and row.ended_at < row.ends_at else row.ends_at


def _window(row: MaintenanceRow) -> Window:
    return Window(row.id, row.site_id, row.gateway_id, row.device_id, row.code, row.starts_at, effective_end(row))


async def windows(
    s: AsyncSession, org_id: str, a: datetime, b: datetime, *, maintenance_only: bool = False
) -> list[Window]:
    """Windows overlapping [a, b)."""
    q = select(MaintenanceRow).where(
        MaintenanceRow.org_id == org_id,
        MaintenanceRow.starts_at < b,
        MaintenanceRow.ends_at > a,
        or_(MaintenanceRow.ended_at.is_(None), MaintenanceRow.ended_at > a),
    )
    if maintenance_only:
        q = q.where(MaintenanceRow.code.is_(None))
    return [w for w in map(_window, await s.scalars(q)) if w.start < w.end]


def matching(
    ws: Iterable[Window],
    ts: datetime,
    site_id: int | None,
    gateway_id: int | None,
    device_id: int | None,
    code: str | None,
) -> Window | None:
    for w in ws:
        if w.active(ts) and w.covers(site_id, gateway_id, device_id, code):
            return w
    return None


async def create_window(
    s: AsyncSession,
    *,
    org_id: str,
    actor: str,
    site_id: int,
    starts_at: datetime,
    ends_at: datetime,
    reason: str,
    now: datetime,
    gateway_id: int | None = None,
    device_id: int | None = None,
    code: str | None = None,
) -> MaintenanceRow:
    reason = reason.strip()
    if not reason:
        raise MaintenanceError("neden zorunlu")
    if ends_at <= starts_at or ends_at <= now:
        raise MaintenanceError("bitiş, başlangıçtan ve şimdiden sonra olmalı")
    if ends_at - starts_at > MAX_DURATION:
        raise MaintenanceError("en fazla 31 gün")
    site = await s.get(SiteRow, site_id)
    if site is None or site.org_id != org_id:
        raise LookupError("saha bulunamadı")
    if device_id is not None:
        dev = await s.get(DeviceRow, device_id)
        gw = await s.get(GatewayRow, dev.gateway_id) if dev is not None else None
        if dev is None or gw is None or gw.site_id != site_id or (gateway_id is not None and gw.id != gateway_id):
            raise LookupError("cihaz bu sahada değil")
        gateway_id = None  # the device is the narrower scope
    elif gateway_id is not None:
        gw = await s.get(GatewayRow, gateway_id)
        if gw is None or gw.site_id != site_id:
            raise LookupError("gateway bu sahada değil")
    row = MaintenanceRow(
        org_id=org_id,
        site_id=site_id,
        gateway_id=gateway_id,
        device_id=device_id,
        code=(code or "").strip() or None,
        starts_at=starts_at,
        ends_at=ends_at,
        reason=reason[:500],
        created_by=actor,
        created_at=now,
    )
    s.add(row)
    await s.flush()
    audit(
        s,
        org_id,
        actor,
        "maintenance.mute" if row.code else "maintenance.create",
        f"maintenance:{row.id}",
        site=site.code,
        gateway_id=gateway_id,
        device_id=device_id,
        code=row.code,
        starts_at=starts_at.isoformat(),
        ends_at=ends_at.isoformat(),
        reason=row.reason,
    )
    return row


async def end_window(s: AsyncSession, *, org_id: str, actor: str, window_id: int, now: datetime) -> MaintenanceRow:
    row = await s.get(MaintenanceRow, window_id)
    if row is None or row.org_id != org_id:
        raise LookupError("bakım kaydı bulunamadı")
    if effective_end(row) <= now:
        raise MaintenanceError("zaten bitmiş")
    ended = max(now, row.starts_at)
    row.ended_at = ended
    audit(s, org_id, actor, "maintenance.end", f"maintenance:{row.id}", ended_at=ended.isoformat())
    return row


async def scope_label(s: AsyncSession, row: MaintenanceRow) -> str:
    site = await s.get(SiteRow, row.site_id)
    parts = [site.code if site else str(row.site_id)]
    if row.gateway_id is not None:
        gw = await s.get(GatewayRow, row.gateway_id)
        parts.append(gw.code if gw else str(row.gateway_id))
    if row.device_id is not None:
        dev = await s.get(DeviceRow, row.device_id)
        parts.append(dev.name if dev else str(row.device_id))
    return " / ".join(parts)


async def open_alarms_in(s: AsyncSession, row: MaintenanceRow) -> Sequence[tuple[str, int]]:
    """(severity, count) of alarms still open in the window's scope."""
    q = (
        select(EventRow.severity, func.count())
        .outerjoin(DeviceRow, DeviceRow.id == EventRow.device_id)
        .where(
            EventRow.org_id == row.org_id,
            EventRow.kind == "alarm",
            EventRow.cleared_at.is_(None),
            EventRow.site_id == row.site_id,
        )
        .group_by(EventRow.severity)
    )
    if row.device_id is not None:
        q = q.where(EventRow.device_id == row.device_id)
    elif row.gateway_id is not None:
        q = q.where(DeviceRow.gateway_id == row.gateway_id)
    return [(str(sev), int(n)) for sev, n in (await s.execute(q)).all()]


async def queue_end_summaries(s: AsyncSession, org_id: str, now: datetime) -> int:
    """For ended maintenance windows: one notification listing alarms still open in scope (none open: nothing
    sent). Idempotent through ``summary_done``. Returns summaries queued."""
    rows = await s.scalars(
        select(MaintenanceRow)
        .where(
            MaintenanceRow.org_id == org_id,
            MaintenanceRow.code.is_(None),
            MaintenanceRow.summary_done.is_(False),
            or_(MaintenanceRow.ends_at <= now, MaintenanceRow.ended_at <= now),
        )
        .with_for_update(skip_locked=True)
    )
    n = 0
    for row in rows:
        row.summary_done = True
        counts = await open_alarms_in(s, row)
        total = sum(c for _, c in counts)
        if not total:
            continue
        worst = max((sev for sev, _ in counts), key=lambda v: RANK.get(v, 0))
        detail = ", ".join(f"{SEV_TR.get(v, v)} {c}" for v, c in sorted(counts, key=lambda x: -RANK.get(x[0], 0)))
        ev = EventRow(
            org_id=org_id,
            ts=effective_end(row),
            site_id=row.site_id,
            device_id=row.device_id,
            kind="system",
            severity=worst,
            code=SUMMARY_CODE,
            message=f"Bakım bitti ({await scope_label(s, row)}): hâlâ açık {total} alarm — {detail}",
            data={"maintenance": row.id},
            cleared_at=effective_end(row),  # an information event, not an alarm to close
        )
        s.add(ev)
        await s.flush()
        s.add(NotificationRow(org_id=org_id, event_id=ev.id, change="open", ts=now, attempts=0))
        n += 1
    return n
