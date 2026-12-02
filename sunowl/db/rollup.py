"""Time-bucketed aggregates with one interface for TimescaleDB and plain PostgreSQL (D-018).

With Timescale the continuous aggregates ``measurements_<bucket>`` are queried; otherwise the
raw table is aggregated with ``date_bin``. Buckets are aligned to UTC.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

Bucket = Literal["5m", "1h", "1d"]
WIDTH: dict[str, str] = {"5m": "5 minutes", "1h": "1 hour", "1d": "1 day"}


@dataclass(frozen=True)
class RollupRow:
    bucket: datetime
    device_id: int
    ac_power_w_avg: float | None
    ac_power_w_max: float | None
    energy_wh: float | None  # max - min of energy_total within the bucket
    temp_inverter_c_avg: float | None
    samples: int


async def has_timescale(conn: AsyncConnection) -> bool:
    r = await conn.execute(text("select 1 from pg_extension where extname = 'timescaledb'"))
    return r.scalar() is not None


def _sql(bucket: Bucket, timescale: bool) -> str:
    width = WIDTH[bucket]
    if timescale:
        src = f"""SELECT bucket, device_id, ac_power_w_avg, ac_power_w_max,
                  energy_total_wh_max - energy_total_wh_min AS energy_wh, temp_inverter_c_avg, samples
                  FROM measurements_{bucket}
                  WHERE org_id = :org AND device_id = ANY(:ids) AND bucket >= :start AND bucket < :end"""
    else:
        src = f"""SELECT date_bin(INTERVAL '{width}', ts, TIMESTAMPTZ '2000-01-01 00:00:00+00') AS bucket, device_id,
                  avg(ac_power_w) AS ac_power_w_avg, max(ac_power_w) AS ac_power_w_max,
                  max(energy_total_wh) - min(energy_total_wh) AS energy_wh,
                  avg(temp_inverter_c) AS temp_inverter_c_avg, count(*) AS samples
                  FROM measurements
                  WHERE org_id = :org AND device_id = ANY(:ids) AND ts >= :start AND ts < :end
                  GROUP BY 1, 2"""
    return src + " ORDER BY bucket, device_id" if timescale else f"SELECT * FROM ({src}) q ORDER BY bucket, device_id"


async def rollup(
    conn: AsyncConnection,
    *,
    org_id: str,
    device_ids: Sequence[int],
    start: datetime,
    end: datetime,
    bucket: Bucket,
    use_timescale: bool | None = None,
) -> list[RollupRow]:
    if start.tzinfo is None or end.tzinfo is None:
        raise ValueError("start/end must be timezone-aware")
    ts = await has_timescale(conn) if use_timescale is None else use_timescale
    res = await conn.execute(
        text(_sql(bucket, ts)), {"org": org_id, "ids": list(device_ids), "start": start, "end": end}
    )
    return [RollupRow(r[0], r[1], r[2], r[3], r[4], r[5], int(r[6])) for r in res.all()]
