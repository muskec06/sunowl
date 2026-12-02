"""Site report download (Faz 7/04a): PDF, Excel or HTML for one site and a range of local days."""

from __future__ import annotations

import asyncio
from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from sunowl.api.auth import CurrentUser, current_user
from sunowl.api.deps import get_session
from sunowl.reports.data import build_site_report
from sunowl.reports.render import to_html, to_pdf, to_xlsx

router = APIRouter(tags=["reports"])
MAX_DAYS = 62
MEDIA = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "html": "text/html; charset=utf-8",
}


@router.get("/reports/site/{site_id}")
async def site_report(
    site_id: int,
    start: date,
    end: date,
    format: Literal["pdf", "xlsx", "html"] = "pdf",
    lang: Literal["tr", "en"] = "tr",
    user: CurrentUser = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Response:
    if not timedelta(0) <= end - start < timedelta(days=MAX_DAYS):
        raise HTTPException(422, f"aralık 1–{MAX_DAYS} gün olmalı")
    try:
        rep = await build_site_report(session, user.org_id, site_id, start, end)
    except LookupError:
        raise HTTPException(404, "saha bulunamadı") from None
    if format == "html":
        body = to_html(rep, lang).encode()
    else:  # CPU-bound rendering off the event loop
        body = await asyncio.to_thread(to_pdf if format == "pdf" else to_xlsx, rep, lang)
    name = f"sunowl-{rep.site_code}-{rep.period}.{format}"
    disposition = "inline" if format == "html" else "attachment"
    return Response(
        body, media_type=MEDIA[format], headers={"Content-Disposition": f'{disposition}; filename="{name}"'}
    )
