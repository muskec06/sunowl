"""installation licence (signed text) and its grace-period state

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "license",
        sa.Column("id", sa.Integer(), primary_key=True),  # always 1: one licence per installation
        sa.Column("raw", sa.Text(), nullable=True),
        sa.Column("installed_at", TS, nullable=True),
        sa.Column("installed_by", sa.String(254), nullable=True),
        sa.Column("first_seen", TS, nullable=False),
        sa.Column("over_since", TS, nullable=True),
    )


def downgrade() -> None:
    op.drop_table("license")
