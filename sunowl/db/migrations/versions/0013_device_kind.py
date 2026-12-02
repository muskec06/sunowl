"""device kind (inverter / meter / weather)

Revision ID: 0013
Revises: 0012
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("kind", sa.String(16), nullable=False, server_default="inverter"))


def downgrade() -> None:
    op.drop_column("devices", "kind")
