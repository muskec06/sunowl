"""org status and plan limits (multi-tenancy)

Revision ID: 0015
Revises: 0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orgs", sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()))
    for col in ("max_sites", "max_devices", "max_users"):
        op.add_column("orgs", sa.Column(col, sa.Integer(), nullable=True))


def downgrade() -> None:
    for col in ("max_users", "max_devices", "max_sites", "active"):
        op.drop_column("orgs", col)
