"""service heartbeats (process liveness for metrics and the health screen)

Revision ID: 0017
Revises: 0016
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "service_heartbeats",
        sa.Column("service", sa.String(32), primary_key=True),
        sa.Column("instance", sa.String(128), primary_key=True),
        sa.Column("org_id", sa.String(32), nullable=True),  # platform process: null; per-fleet process: its org
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("started_at", TS, nullable=False),
        sa.Column("last_seen", TS, nullable=False),
        sa.Column("interval_s", sa.Float(), nullable=False),
        sa.Column("info", JSONB(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_table("service_heartbeats")
