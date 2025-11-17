"""create workflow_events table

Revision ID: 20251110_workflow_events
Revises: 20251106_rename_step_id
Create Date: 2025-11-10 09:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "20251110_workflow_events"
down_revision = "20251106_rename_step_id"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workflow_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_name", sa.String(length=150), nullable=False),
        sa.Column("event_version", sa.String(length=32), nullable=False, server_default=sa.text("'1.0.0'")),
        sa.Column("event_type", sa.String(length=32), nullable=True),
        sa.Column("category", sa.String(length=32), nullable=False, server_default=sa.text("'custom'")),
        sa.Column("signal_name", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("priority", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("source", sa.String(length=128), nullable=True),
        sa.Column("tenant_id", sa.String(length=64), nullable=True),
        sa.Column("workspace_id", sa.String(length=64), nullable=True),
        sa.Column("correlation_id", sa.String(length=128), nullable=True),
        sa.Column("causation_id", sa.String(length=128), nullable=True),
        sa.Column("trace_id", sa.String(length=128), nullable=True),
        sa.Column("triggered_by", sa.String(length=128), nullable=True),
        sa.Column("target_workflow_id", sa.String(length=255), nullable=True),
        sa.Column("target_workflow_type", sa.String(length=128), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=64), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default=sa.text("5")),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("context", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metadata_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_index(
        "ix_workflow_events_status_available",
        "workflow_events",
        ["status", "available_at"],
    )
    op.create_index(
        "ix_workflow_events_event_name_status",
        "workflow_events",
        ["event_name", "status"],
    )
    op.create_index(
        "ix_workflow_events_correlation_id",
        "workflow_events",
        ["correlation_id"],
    )
    op.create_index(
        "ix_workflow_events_tenant_status",
        "workflow_events",
        ["tenant_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_workflow_events_tenant_status", table_name="workflow_events")
    op.drop_index("ix_workflow_events_correlation_id", table_name="workflow_events")
    op.drop_index("ix_workflow_events_event_name_status", table_name="workflow_events")
    op.drop_index("ix_workflow_events_status_available", table_name="workflow_events")
    op.drop_table("workflow_events")

