"""Org holiday list for calendar rules (D-060, D-103): ``orgs.settings``.

``holidays`` stays a plain list of ISO dates (what the scheduler reads); names are kept next to it.
"""

from __future__ import annotations

import contextlib
from collections.abc import Mapping
from datetime import date
from typing import Any

from sunowl.db.schema import OrgRow


def holiday_dates(org: OrgRow | None) -> list[date]:
    """Sorted; a malformed entry is ignored instead of stopping the scheduler."""
    raw: Any = (org.settings or {}).get("holidays") if org is not None else None
    out: set[date] = set()
    for x in raw or []:
        with contextlib.suppress(ValueError):
            out.add(date.fromisoformat(str(x)))
    return sorted(out)


def holiday_names(org: OrgRow | None) -> dict[date, str]:
    raw: Any = (org.settings or {}).get("holiday_names") if org is not None else None
    names: dict[str, str] = raw or {}
    return {d: names.get(d.isoformat(), "") for d in holiday_dates(org)}


def store_holidays(org: OrgRow, names: Mapping[date, str]) -> None:
    days = sorted(names)
    org.settings = {  # a new dict: JSONB changes in place are not tracked
        **(org.settings or {}),
        "holidays": [d.isoformat() for d in days],
        "holiday_names": {d.isoformat(): names[d] for d in days if names[d]},
    }
