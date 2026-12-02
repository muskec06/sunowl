"""automatic curtailment rules and per-site auto switch

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("sites", sa.Column("auto_curtail", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table(
        "curtail_rules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.String(length=32), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("spec", JSONB(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by", sa.String(length=254), nullable=False),
    )
    op.create_index("ix_curtail_rules_org_id", "curtail_rules", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_curtail_rules_org_id", table_name="curtail_rules")
    op.drop_table("curtail_rules")
    op.drop_column("sites", "auto_curtail")
