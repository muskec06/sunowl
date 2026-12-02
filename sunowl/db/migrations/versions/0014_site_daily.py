"""site daily totals (meter, irradiation, PR) and site DC peak power

Revision ID: 0014
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("sites", sa.Column("dc_kwp", sa.Float(), nullable=True))
    op.create_table(
        "site_daily",
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("sites.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("org_id", sa.String(32), nullable=False, index=True),
        sa.Column("inverter_wh", sa.Float(), nullable=False),
        sa.Column("export_wh", sa.Float(), nullable=True),
        sa.Column("import_wh", sa.Float(), nullable=True),
        sa.Column("irradiation_wh_m2", sa.Float(), nullable=True),
        sa.Column("pr", sa.Float(), nullable=True),
        sa.Column("computed_at", TS, nullable=False),
    )


def downgrade() -> None:
    op.drop_table("site_daily")
    op.drop_column("sites", "dc_kwp")
