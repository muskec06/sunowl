"""command model: target, mode, approval fields; org settings

Revision ID: 0004
Revises: 0003
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("orgs", sa.Column("settings", postgresql.JSONB(), server_default="{}", nullable=False))
    op.alter_column("commands", "capability", new_column_name="cmd_type")
    op.alter_column("commands", "created_by", new_column_name="requested_by")
    op.add_column("commands", sa.Column("target", postgresql.JSONB(), server_default="{}", nullable=False))
    op.add_column("commands", sa.Column("mode", sa.String(length=16), nullable=True))
    op.add_column("commands", sa.Column("approval_required", sa.Boolean(), server_default=sa.false(), nullable=False))
    op.add_column("commands", sa.Column("approved_by", sa.String(length=254), nullable=True))
    op.add_column("commands", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("commands", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE commands SET status = 'requested' WHERE status = 'pending'")
    op.create_index("ix_commands_org_status", "commands", ["org_id", "status"])
    op.create_index("ix_audit_log_target", "audit_log", ["target"])


def downgrade() -> None:
    op.drop_index("ix_audit_log_target", table_name="audit_log")
    op.drop_index("ix_commands_org_status", table_name="commands")
    for col in ("expires_at", "approved_at", "approved_by", "approval_required", "mode", "target"):
        op.drop_column("commands", col)
    op.alter_column("commands", "requested_by", new_column_name="created_by")
    op.alter_column("commands", "cmd_type", new_column_name="capability")
    op.drop_column("orgs", "settings")
