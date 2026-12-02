"""Automatic curtailment: rules (calendar / price) and the per-site auto switch. Writes are admin + audited."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user, require_role
from sunowl.api.deps import get_session
from sunowl.api.security import Role
from sunowl.curtail.price_rules import PriceRule
from sunowl.curtail.schedule import ScheduleRule
from sunowl.db.audit import audit
from sunowl.db.schema import CurtailRuleRow, SiteRow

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
