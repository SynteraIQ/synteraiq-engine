"""add missing columns to user_audit_logs

Revision ID: 20250310_user_audit_cols
Revises: 20250310_capex_audit_cols
Create Date: 2025-03-10

Adds columns required by UserAuditLog ORM that were not in migration 001.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250310_user_audit_cols'
down_revision: Union[str, None] = '20250310_capex_audit_cols'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(conn, table: str, column: str) -> bool:
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
    ), {"t": table, "c": column})
    return result.fetchone() is not None


def upgrade() -> None:
    conn = op.get_bind()
    if not conn.dialect.has_table(conn, 'user_audit_logs'):
        return
    table = 'user_audit_logs'

    columns_to_add = [
        ("affected_user_id", sa.Column("affected_user_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("affected_email", sa.Column("affected_email", sa.String(255), nullable=True)),
        ("security_action", sa.Column("security_action", sa.Boolean(), nullable=True)),
        ("permission_changes", sa.Column("permission_changes", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("changed_fields", sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("reason", sa.Column("reason", sa.String(500), nullable=True)),
        ("created_by", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_by", sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for col_name, col_def in columns_to_add:
        if not _column_exists(conn, table, col_name):
            op.add_column(table, col_def)


def downgrade() -> None:
    conn = op.get_bind()
    if not conn.dialect.has_table(conn, 'user_audit_logs'):
        return
    table = 'user_audit_logs'
    for col in ["affected_user_id", "affected_email", "security_action", "permission_changes",
                 "changed_fields", "reason", "created_by", "updated_by", "updated_at"]:
        if _column_exists(conn, table, col):
            op.drop_column(table, col)
