"""peer performance sums in the daily rollup

Revision ID: 0011
Revises: 0010
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("energy_daily", sa.Column("perf_yield", sa.Float(), nullable=False, server_default="0"))
    op.add_column("energy_daily", sa.Column("perf_ref", sa.Float(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("energy_daily", "perf_ref")
    op.drop_column("energy_daily", "perf_yield")
