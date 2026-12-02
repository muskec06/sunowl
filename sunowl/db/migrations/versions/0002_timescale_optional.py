"""optional TimescaleDB: hypertable, continuous aggregates, compression, retention (D-018)

Skipped entirely when the timescaledb extension is not available or not preloaded; the
rollup layer (sunowl/db/rollup.py) then falls back to date_bin queries on the plain table.

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BUCKETS = {"5m": "5 minutes", "1h": "1 hour", "1d": "1 day"}
RAW_RETENTION = "400 days"
COMPRESS_AFTER = "7 days"


def _timescale_usable() -> bool:
    bind = op.get_bind()
    avail = bind.execute(sa.text("select 1 from pg_available_extensions where name = 'timescaledb'")).scalar()
    if not avail:
        return False
    preload = bind.execute(sa.text("select current_setting('shared_preload_libraries', true)")).scalar() or ""
    return "timescaledb" in preload


def upgrade() -> None:
    if not _timescale_usable():
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
    op.execute("SELECT create_hypertable('measurements', 'ts', migrate_data => true, if_not_exists => true)")
    op.execute(
        "ALTER TABLE measurements SET (timescaledb.compress, timescaledb.compress_segmentby = 'device_id, org_id')"
    )
    op.execute(f"SELECT add_compression_policy('measurements', INTERVAL '{COMPRESS_AFTER}', if_not_exists => true)")
    op.execute(f"SELECT add_retention_policy('measurements', INTERVAL '{RAW_RETENTION}', if_not_exists => true)")
    with op.get_context().autocommit_block():
        for name, width in BUCKETS.items():
            op.execute(
                f"""CREATE MATERIALIZED VIEW IF NOT EXISTS measurements_{name}
                WITH (timescaledb.continuous) AS
                SELECT time_bucket(INTERVAL '{width}', ts) AS bucket, device_id, org_id,
                       avg(ac_power_w) AS ac_power_w_avg, max(ac_power_w) AS ac_power_w_max,
                       min(energy_total_wh) AS energy_total_wh_min, max(energy_total_wh) AS energy_total_wh_max,
                       avg(temp_inverter_c) AS temp_inverter_c_avg, count(*) AS samples
                FROM measurements GROUP BY 1, 2, 3 WITH NO DATA"""
            )
            op.execute(
                f"""SELECT add_continuous_aggregate_policy('measurements_{name}',
                    start_offset => INTERVAL '{width}' * 3, end_offset => INTERVAL '{width}',
                    schedule_interval => INTERVAL '{width}', if_not_exists => true)"""
            )


def downgrade() -> None:
    bind = op.get_bind()
    has = bind.execute(sa.text("select 1 from pg_extension where extname = 'timescaledb'")).scalar()
    if not has:
        return
    with op.get_context().autocommit_block():
        for name in BUCKETS:
            op.execute(f"DROP MATERIALIZED VIEW IF EXISTS measurements_{name}")
    # The hypertable itself stays; 0001 downgrade drops the table.
