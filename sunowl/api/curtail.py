"""Automatic curtailment: rules (calendar / price) and the per-site auto switch. Writes are admin + audited."""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.curtail.fleet_db import fleet_from_db
from sunowl.curtail.price_rules import PriceRule, price_windows
from sunowl.curtail.schedule import ScheduleRule, build_plan, site_bands
from sunowl.curtail.scheduler import PRICE_HISTORY, parse_rules
from sunowl.db.audit import audit
from sunowl.db.schema import CurtailRuleRow, OrgRow, SiteRow
from sunowl.prices.provider import MARKET_TZ
from sunowl.prices.store import load_prices

router = APIRouter(tags=["curtail"])
admin_only = require_role(Role.ADMIN)
Kind = Literal["schedule", "price"]


class RuleIn(BaseModel):
    kind: Kind
    name: str = Field(min_length=1, max_length=64)
    enabled: bool = True
    spec: dict[str, Any]  # ScheduleRule / PriceRule fields except name/enabled


class RuleOut(RuleIn):
    id: int
    updated_at: datetime
    updated_by: str


class AutoIn(BaseModel):
    enabled: bool


def _validate(body: RuleIn) -> dict[str, Any]:
    spec = {k: v for k, v in body.spec.items() if k not in ("name", "enabled")}
    try:
        model = ScheduleRule if body.kind == "schedule" else PriceRule
        model.model_validate({**spec, "name": body.name})
    except ValidationError as e:
        raise HTTPException(422, [{"loc": err["loc"], "msg": err["msg"]} for err in e.errors()]) from None
    return spec


def _out(r: CurtailRuleRow) -> RuleOut:
    return RuleOut(
        id=r.id,
        kind=r.kind,  # type: ignore[arg-type]
        name=r.name,
        enabled=r.enabled,
        spec=r.spec,
        updated_at=r.updated_at,
        updated_by=r.updated_by,
    )


async def _get(session: AsyncSession, org_id: str, rule_id: int) -> CurtailRuleRow:
    r = await session.get(CurtailRuleRow, rule_id)
    if r is None or r.org_id != org_id:
        raise HTTPException(404, "kural bulunamadı")
    return r


@router.get("/curtail/rules", response_model=list[RuleOut])
async def list_rules(
    user: CurrentUser = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[RuleOut]:
    rows = await session.scalars(
        select(CurtailRuleRow).where(CurtailRuleRow.org_id == user.org_id).order_by(CurtailRuleRow.id)
    )
    return [_out(r) for r in rows]


@router.post("/curtail/rules", response_model=RuleOut, status_code=201)
async def create_rule(
    body: RuleIn, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> RuleOut:
    spec = _validate(body)
    r = CurtailRuleRow(
        org_id=user.org_id,
        kind=body.kind,
        name=body.name,
        enabled=body.enabled,
        spec=spec,
        updated_at=datetime.now(UTC),
        updated_by=user.email,
    )
    session.add(r)
    await session.flush()
    audit(session, user.org_id, user.email, "curtail.rule_created", f"rule:{r.id}", kind=body.kind, spec=spec)
    await session.commit()
    return _out(r)


@router.put("/curtail/rules/{rule_id}", response_model=RuleOut)
async def update_rule(
    rule_id: int, body: RuleIn, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> RuleOut:
    r = await _get(session, user.org_id, rule_id)
    spec = _validate(body)
    before = {"kind": r.kind, "name": r.name, "enabled": r.enabled, "spec": r.spec}
    r.kind, r.name, r.enabled, r.spec = body.kind, body.name, body.enabled, spec
    r.updated_at, r.updated_by = datetime.now(UTC), user.email
    audit(session, user.org_id, user.email, "curtail.rule_updated", f"rule:{r.id}", before=before, spec=spec)
    await session.commit()
    return _out(r)


@router.delete("/curtail/rules/{rule_id}", status_code=204)
async def delete_rule(
    rule_id: int, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> None:
    r = await _get(session, user.org_id, rule_id)
    audit(session, user.org_id, user.email, "curtail.rule_deleted", f"rule:{r.id}", name=r.name, spec=r.spec)
    await session.delete(r)
    await session.commit()


@router.put("/sites/{site_id}/auto-curtail")
async def set_auto(
    site_id: int, body: AutoIn, user: CurrentUser = Depends(admin_only), session: AsyncSession = Depends(get_session)
) -> dict[str, Any]:
    site = await session.get(SiteRow, site_id)
    if site is None or site.org_id != user.org_id:
        raise HTTPException(404, "saha bulunamadı")
    if site.auto_curtail != body.enabled:
        site.auto_curtail = body.enabled
        audit(session, user.org_id, user.email, "site.auto_curtail", f"site:{site.id}", enabled=body.enabled)
        await session.commit()
    return {"site_id": site.id, "auto_curtail": site.auto_curtail}


class BandOut(BaseModel):
    start: datetime
    end: datetime
    min_pct: float
    max_pct: float
    devices: int
    rules: list[str]


class SitePlan(BaseModel):
    site_id: int
    code: str
    auto_curtail: bool
    devices: int
    bands: list[BandOut]


class PlanOut(BaseModel):
    start: datetime
    end: datetime
    prices: list[dict[str, Any]]
    sites: list[SitePlan]
    invalid_rules: list[str]


@router.get("/curtail/plan", response_model=PlanOut)
async def plan(
    start: datetime | None = None,
    hours: int = Query(48, ge=1, le=168),
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> PlanOut:
    """Plan preview for every site (also those with auto off): what the scheduler would apply."""
    if start is None:
        start = datetime.combine(datetime.now(MARKET_TZ).date(), time(0), MARKET_TZ)
    if start.tzinfo is None:
        raise HTTPException(422, "zaman dilimi gerekli")
    t0, t1 = start.astimezone(UTC), start.astimezone(UTC) + timedelta(hours=hours)
    rules = parse_rules(list(await session.scalars(select(CurtailRuleRow).where(CurtailRuleRow.org_id == user.org_id))))
    org = await session.get(OrgRow, user.org_id)
    holidays = [date.fromisoformat(d) for d in ((org.settings or {}) if org else {}).get("holidays", [])]
    price_rows = await load_prices(session, user.org_id, t0 - PRICE_HISTORY, t1)
    prices = [(p.ts, p.price) for p in price_rows]
    fleet = await fleet_from_db(session, user.org_id)
    p = build_plan(fleet, rules.schedule, t0, t1, holidays, extra=price_windows(rules.price, prices))
    site_rows = {r.code: r for r in await session.scalars(select(SiteRow).where(SiteRow.org_id == user.org_id))}
    sites = [
        SitePlan(
            site_id=site_rows[x.code].id,
            code=x.code,
            auto_curtail=site_rows[x.code].auto_curtail,
            devices=sum(1 for g in x.gateways for d in g.devices if d.enabled),
            bands=[BandOut(**{**b.__dict__, "rules": list(b.rules)}) for b in site_bands(p, x.code)],
        )
        for x in fleet.sites
    ]
    return PlanOut(
        start=t0,
        end=t1,
        prices=[{"ts": r.ts, "price": r.price, "source": r.source} for r in price_rows if r.ts >= t0],
        sites=sites,
        invalid_rules=rules.invalid,
    )
