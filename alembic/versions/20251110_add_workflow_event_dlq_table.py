"""Add workflow_event_dlq table.

Revision ID: 20251110_add_workflow_event_dlq_table
Revises: 20251110_workflow_events_table
Create Date: 2025-11-10 12:00:00.000000
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "20251110_add_workflow_event_dlq_table"
down_revision: Union[str, None] = "20251110_workflow_events_table"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "workflow_event_dlq",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("event_name", sa.String(length=150), nullable=False),
        sa.Column("handler_name", sa.String(length=128), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=True),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=False),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=64), nullable=True),
        sa.Column("metadata_snapshot", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["workflow_events.id"],
            ondelete="CASCADE",
            name="fk_workflow_event_dlq_workflow_events",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_workflow_event_dlq")),
    )
    op.create_index(
        op.f("ix_workflow_event_dlq_created_by"),
        "workflow_event_dlq",
        ["created_by"],
        unique=False,
    )
    op.create_index(
        op.f("ix_workflow_event_dlq_updated_by"),
        "workflow_event_dlq",
        ["updated_by"],
        unique=False,
    )
    op.create_index(
        "ix_workflow_event_dlq_next_attempt",
        "workflow_event_dlq",
        ["next_attempt_at"],
        unique=False,
    )
    op.create_index(
        "ix_workflow_event_dlq_event_id",
        "workflow_event_dlq",
        ["event_id"],
        unique=False,
    )
    op.create_unique_constraint(
        "uq_workflow_event_dlq_event_handler",
        "workflow_event_dlq",
        ["event_id", "handler_name"],
    )


def downgrade() -> None:
    op.drop_constraint("uq_workflow_event_dlq_event_handler", "workflow_event_dlq", type_="unique")
    op.drop_index("ix_workflow_event_dlq_event_id", table_name="workflow_event_dlq")
    op.drop_index("ix_workflow_event_dlq_next_attempt", table_name="workflow_event_dlq")
    op.drop_index(op.f("ix_workflow_event_dlq_updated_by"), table_name="workflow_event_dlq")
    op.drop_index(op.f("ix_workflow_event_dlq_created_by"), table_name="workflow_event_dlq")
    op.drop_table("workflow_event_dlq")


