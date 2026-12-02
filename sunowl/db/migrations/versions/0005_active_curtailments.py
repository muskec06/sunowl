"""active curtailments (dynamic keepalive, forgotten permanent limits)

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "active_curtailments",
        sa.Column("device_id", sa.Integer(), sa.ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("org_id", sa.String(length=32), nullable=False),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_id", sa.BigInteger(), sa.ForeignKey("commands.id", ondelete="SET NULL"), nullable=True),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("pct", sa.Float(), nullable=False),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("warned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_active_curtailments_org_id", "active_curtailments", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_active_curtailments_org_id", table_name="active_curtailments")
    op.drop_table("active_curtailments")
