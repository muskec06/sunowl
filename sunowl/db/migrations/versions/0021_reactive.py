"""reactive energy per day and site penalty limits (ek/04a1, D-092)

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("site_daily", sa.Column("reactive_ind_varh", sa.Float(), nullable=True))
    op.add_column("site_daily", sa.Column("reactive_cap_varh", sa.Float(), nullable=True))
    op.add_column("sites", sa.Column("reactive_ind_limit_pct", sa.Float(), nullable=False, server_default="20"))
    op.add_column("sites", sa.Column("reactive_cap_limit_pct", sa.Float(), nullable=False, server_default="15"))


def downgrade() -> None:
    op.drop_column("sites", "reactive_cap_limit_pct")
    op.drop_column("sites", "reactive_ind_limit_pct")
    op.drop_column("site_daily", "reactive_cap_varh")
    op.drop_column("site_daily", "reactive_ind_varh")
