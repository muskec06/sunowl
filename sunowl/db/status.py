"""Read-side summary for `sunowl collect status`."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import asyncpg

from sunowl.db.writer import plain_dsn

QUERY = """
SELECT g.code, h.connected, h.p50_ms, h.p95_ms, h.error_rate, h.fast_round_s, h.last_ok_at, h.ts,
       count(d.id) FILTER (WHERE d.enabled) AS devices,
       count(ds.device_id) FILTER (WHERE ds.status = 'online' AND d.enabled) AS online,
       count(ds.device_id) FILTER (WHERE ds.status = 'offline' AND d.enabled) AS offline,
       min(ds.last_seen) FILTER (WHERE d.enabled) AS oldest_seen
FROM gateways g
LEFT JOIN gateway_health h ON h.gateway_id = g.id
LEFT JOIN devices d ON d.gateway_id = g.id
LEFT JOIN device_status ds ON ds.device_id = d.id
WHERE g.active AND ($1::text IS NULL OR g.org_id = $1)
GROUP BY g.code, h.connected, h.p50_ms, h.p95_ms, h.error_rate, h.fast_round_s, h.last_ok_at, h.ts
ORDER BY g.code
"""
EVENTS = """
SELECT ts, severity, message FROM events WHERE kind = 'comm' AND ($1::text IS NULL OR org_id = $1)
ORDER BY ts DESC, id DESC LIMIT 5
"""


async def load_status(url: str, org: str | None = None) -> dict[str, Any]:
    conn = await asyncpg.connect(plain_dsn(url), timeout=5)
    try:
        rows = [dict(r) for r in await conn.fetch(QUERY, org)]
        events = [dict(r) for r in await conn.fetch(EVENTS, org)]
    finally:
        await conn.close()
    return {"gateways": rows, "events": events, "now": datetime.now(UTC)}


def _age(now: datetime, t: datetime | None) -> str:
    if t is None:
        return "-"
    s = (now - t).total_seconds()
    return f"{s:.0f}s" if s < 120 else f"{s / 60:.0f}dk" if s < 7200 else f"{s / 3600:.0f}sa"


def _f(v: float | None, fmt: str) -> str:
    return "-" if v is None else format(v, fmt)


def format_status(data: dict[str, Any]) -> str:
    now: datetime = data["now"]
    lines = [
        f"{'Gateway':<12} {'Durum':<6} {'p50ms':>6} {'p95ms':>6} {'Hata%':>6} {'Tur s':>6} {'Son OK':>7} {'Online':>9}"
    ]
    for g in data["gateways"]:
        state = "-" if g["connected"] is None else ("UP" if g["connected"] else "DOWN")
        err = None if g["error_rate"] is None else g["error_rate"] * 100
        lines.append(
            f"{g['code']:<12} {state:<6} {_f(g['p50_ms'], '.0f'):>6} {_f(g['p95_ms'], '.0f'):>6} {_f(err, '.1f'):>6} "
            f"{_f(g['fast_round_s'], '.1f'):>6} {_age(now, g['last_ok_at']):>7} {g['online']:>4}/{g['devices']:<4}"
            + (f" offline {g['offline']}" if g["offline"] else "")
        )
    if data["events"]:
        lines.append("Son olaylar:")
        lines += [
            f"  {e['ts'].astimezone().strftime('%H:%M:%S')} {e['severity']:<7} {e['message']}" for e in data["events"]
        ]
    return "\n".join(lines)
