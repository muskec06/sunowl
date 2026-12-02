"""Build the core Fleet model from the database (API side has no fleet.yaml)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.core.models import Device, Fleet, Gateway, Org, Presets, Site
from sunowl.db.schema import DeviceRow, GatewayRow, OrgRow, SiteRow


async def fleet_from_db(s: AsyncSession, org_id: str) -> Fleet:
    org = await s.get(OrgRow, org_id)
    sites = list(
        await s.scalars(
            select(SiteRow).where(SiteRow.org_id == org_id, SiteRow.active.is_(True)).order_by(SiteRow.code)
        )
    )
    gws = list(await s.scalars(select(GatewayRow).where(GatewayRow.org_id == org_id, GatewayRow.active.is_(True))))
    devs = list(await s.scalars(select(DeviceRow).where(DeviceRow.org_id == org_id).order_by(DeviceRow.slave_id)))
    by_gw: dict[int, list[Device]] = {}
    for d in devs:
        by_gw.setdefault(d.gateway_id, []).append(
            Device(
                name=d.name,
                slave_id=d.slave_id,
                profile=d.profile,
                tags=tuple(d.tags or ()),
                presets=Presets.model_validate(d.presets or {}),
                enabled=d.enabled,
                kind=d.kind,  # type: ignore[arg-type]
                nominal_kw=d.nominal_kw,
            )
        )
    by_site: dict[int, list[Gateway]] = {}
    for g in gws:
        by_site.setdefault(g.site_id, []).append(
            Gateway(code=g.code, host=g.host, port=g.port, devices=tuple(by_gw.get(g.id, [])))
        )
    return Fleet(
        org=Org(id=org_id, name=org.name if org else org_id),
        sites=tuple(
            Site(
                code=x.code,
                name=x.name,
                tz=x.tz,
                installed_kw=x.installed_kw,
                dc_kwp=x.dc_kwp,
                gateways=tuple(by_site.get(x.id, [])),
            )
            for x in sites
        ),
    )
