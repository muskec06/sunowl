"""fleet.yaml -> database synchronisation (upsert; removed items are deactivated, never deleted)."""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.core.models import Fleet
from sunowl.db.audit import audit
from sunowl.db.license import license_status, usage_mwp
from sunowl.db.notify_policy import publish_file_policy
from sunowl.db.orgs import OrgLimitError, check_limits
from sunowl.db.schema import DeviceRow, GatewayRow, OrgRow, SiteRow


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=lambda: list[str]())
    updated: list[str] = field(default_factory=lambda: list[str]())
    deactivated: list[str] = field(default_factory=lambda: list[str]())

    def summary(self) -> str:
        return f"eklenen {len(self.added)}, güncellenen {len(self.updated)}, pasif {len(self.deactivated)}"


def _apply(row: object, values: dict[str, object]) -> bool:
    changed = False
    for k, v in values.items():
        if getattr(row, k) != v:
            setattr(row, k, v)
            changed = True
    return changed


async def sync_fleet(session: AsyncSession, fleet: Fleet, actor: str = "config") -> SyncReport:
    rep = SyncReport()
    org_id = fleet.org.id
    mwp_before = await usage_mwp(session)
    # locked: the web also changes settings (holidays, notification rules)
    org = await session.get(OrgRow, org_id, with_for_update=True, populate_existing=True)
    settings = {"control": fleet.control.model_dump(mode="json"), "alarms": fleet.alarms.model_dump(mode="json")}
    if org is None:
        org = OrgRow(id=org_id, name=fleet.org.name, settings=settings)
        session.add(org)
        rep.added.append(f"org {org_id}")
    elif _apply(org, {"name": fleet.org.name, "settings": {**(org.settings or {}), **settings}}):
        rep.updated.append(f"org {org_id}")
    publish_file_policy(org, fleet.notify)
    await session.flush()

    sites = {s.code: s for s in (await session.scalars(select(SiteRow).where(SiteRow.org_id == org_id))).all()}
    gws = {g.code: g for g in (await session.scalars(select(GatewayRow).where(GatewayRow.org_id == org_id))).all()}
    devs = {
        (d.gateway_id, d.slave_id): d
        for d in (await session.scalars(select(DeviceRow).where(DeviceRow.org_id == org_id))).all()
    }
    seen_sites: set[str] = set()
    seen_gws: set[str] = set()
    seen_devs: set[tuple[int, int]] = set()

    for s in fleet.sites:
        seen_sites.add(s.code)
        vals: dict[str, object] = {
            "name": s.name,
            "tz": s.tz,
            "installed_kw": s.installed_kw,
            "dc_kwp": s.dc_kwp,
            "curtail_mode": str(s.curtail_mode),
            "reactive_ind_limit_pct": s.reactive_ind_limit_pct,
            "reactive_cap_limit_pct": s.reactive_cap_limit_pct,
            "active": True,
        }
        srow = sites.get(s.code)
        if srow is None:
            srow = SiteRow(org_id=org_id, code=s.code, **vals)
            session.add(srow)
            rep.added.append(f"site {s.code}")
        elif _apply(srow, vals):
            rep.updated.append(f"site {s.code}")
        await session.flush()
        for g in s.gateways:
            seen_gws.add(g.code)
            gvals: dict[str, object] = {
                "site_id": srow.id,
                "host": g.host,
                "port": g.port,
                "protocol": str(g.protocol),
                "timeout_s": g.timeout_s,
                "inter_request_delay_ms": g.inter_request_delay_ms,
                "active": True,
                "writes": g.writes is True,
            }
            grow = gws.get(g.code)
            if grow is not None and grow.writes != (g.writes is True):
                audit(session, org_id, actor, "gateway.writes", g.code, writes=g.writes is True)
            if grow is None:
                grow = GatewayRow(org_id=org_id, code=g.code, **gvals)
                session.add(grow)
                rep.added.append(f"gateway {g.code}")
            elif _apply(grow, gvals):
                rep.updated.append(f"gateway {g.code}")
            await session.flush()
            for d in g.devices:
                key = (grow.id, d.slave_id)
                seen_devs.add(key)
                dvals: dict[str, object] = {
                    "name": d.name,
                    "profile": d.profile,
                    "kind": d.kind,
                    "tags": list(d.tags),
                    "presets": d.presets.model_dump(),
                    "enabled": d.enabled,
                    "nominal_kw": d.nominal_kw,
                }
                drow = devs.get(key)
                if drow is None:
                    session.add(DeviceRow(org_id=org_id, gateway_id=grow.id, slave_id=d.slave_id, **dvals))
                    rep.added.append(f"device {g.code}/{d.slave_id}")
                elif _apply(drow, dvals):
                    rep.updated.append(f"device {g.code}/{d.slave_id}")

    for code, srow in sites.items():
        if code not in seen_sites and srow.active:
            srow.active = False
            rep.deactivated.append(f"site {code}")
    for code, grow in gws.items():
        if code not in seen_gws and grow.active:
            grow.active = False
            rep.deactivated.append(f"gateway {code}")
    for key, drow in devs.items():
        if key not in seen_devs and drow.enabled:
            drow.enabled = False
            rep.deactivated.append(f"device {drow.name}")
    await session.flush()
    await check_limits(session, org_id)  # OrgLimitError -> the caller's transaction rolls back
    if await usage_mwp(session) > mwp_before + 1e-9 and not (await license_status(session)).writes_allowed:
        raise OrgLimitError("lisans salt okuma modunda: kurulu güç artırılamaz")
    return rep
