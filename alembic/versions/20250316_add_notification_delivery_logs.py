"""Add notification_delivery_logs for dispatch audit

Revision ID: 20250316_ndl
Revises: 20250323_sync_audit_all
Create Date: 2025-03-16

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "20250316_ndl"
down_revision: Union[str, None] = "20250323_sync_audit_all"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "notification_delivery_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("recipient_user_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notification_type", sa.String(length=80), nullable=False),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("detail_message", sa.Text(), nullable=True),
        sa.Column("context_snapshot", postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(
            ["recipient_user_id"],
            ["users.id"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_notification_delivery_logs_recipient_user_id",
        "notification_delivery_logs",
        ["recipient_user_id"],
        unique=False,
    )
    op.create_index(
        "ix_notification_delivery_logs_notification_type",
        "notification_delivery_logs",
        ["notification_type"],
        unique=False,
    )
    op.create_index(
        "ix_notification_delivery_logs_status",
        "notification_delivery_logs",
        ["status"],
        unique=False,
    )
    op.create_index(
        "ix_notification_delivery_logs_created_at",
        "notification_delivery_logs",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_notification_delivery_logs_created_at", table_name="notification_delivery_logs")
    op.drop_index("ix_notification_delivery_logs_status", table_name="notification_delivery_logs")
    op.drop_index("ix_notification_delivery_logs_notification_type", table_name="notification_delivery_logs")
    op.drop_index("ix_notification_delivery_logs_recipient_user_id", table_name="notification_delivery_logs")
    op.drop_table("notification_delivery_logs")
