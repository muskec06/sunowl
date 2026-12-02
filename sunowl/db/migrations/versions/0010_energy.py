"""curtailment interval history and daily energy rollup

Revision ID: 0010
Revises: 0009
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "curtail_intervals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(length=32), nullable=False),
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_id", sa.Integer(), sa.ForeignKey("commands.id", ondelete="SET NULL")),
        sa.Column("pct", sa.Float(), nullable=False),
        sa.Column("start", TS, nullable=False),
        sa.Column("end", TS),
    )
    op.create_index("ix_curtail_intervals_org_start", "curtail_intervals", ["org_id", "start"])
    op.create_index("ix_curtail_intervals_device_open", "curtail_intervals", ["device_id", "end"])
    op.create_table(
        "energy_daily",
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("org_id", sa.String(length=32), nullable=False),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("energy_wh", sa.Float(), nullable=False),
        sa.Column("curtail_loss_wh", sa.Float(), nullable=False),
        sa.Column("curtailed_slots", sa.Integer(), nullable=False),
        sa.Column("production_slots", sa.Integer(), nullable=False),
        sa.Column("available_slots", sa.Integer(), nullable=False),
        sa.Column("counter_breaks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("computed_at", TS, nullable=False),
    )
    op.create_index("ix_energy_daily_org_id", "energy_daily", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_energy_daily_org_id", table_name="energy_daily")
    op.drop_table("energy_daily")
    op.drop_index("ix_curtail_intervals_device_open", table_name="curtail_intervals")
    op.drop_index("ix_curtail_intervals_org_start", table_name="curtail_intervals")
    op.drop_table("curtail_intervals")
