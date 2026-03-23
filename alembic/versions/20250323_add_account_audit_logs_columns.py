"""add missing columns to account_audit_logs

Revision ID: 20250323_acct_audit_cols
Revises: 20250310_dept_audit_cols
Create Date: 2025-03-23

Adds columns required by AccountAuditLog ORM and BaseAuditLog/BaseEntity
that were not present in the original table: account_slug, account_name,
subscription_tier, changed_fields, reason, created_by, updated_by, updated_at.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250323_acct_audit_cols'
down_revision: Union[str, None] = '20250310_dept_audit_cols'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(conn, table: str, column: str) -> bool:
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
    ), {"t": table, "c": column})
    return result.fetchone() is not None


def _table_exists(conn, table: str) -> bool:
    return conn.dialect.has_table(conn, table)


def upgrade() -> None:
    conn = op.get_bind()
    if not _table_exists(conn, 'account_audit_logs'):
        return

    table = 'account_audit_logs'
    columns_to_add = [
        # AccountAuditLog-specific
        ("account_slug", sa.Column("account_slug", sa.String(100), nullable=True)),
        ("account_name", sa.Column("account_name", sa.String(255), nullable=True)),
        ("subscription_tier", sa.Column("subscription_tier", sa.String(50), nullable=True)),
        # BaseAuditLog / BaseEntity
        ("changed_fields", sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("reason", sa.Column("reason", sa.String(500), nullable=True)),
        ("created_by", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_by", sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True)),
    ]
    for col_name, col_def in columns_to_add:
        if not _column_exists(conn, table, col_name):
            op.add_column(table, col_def)


def downgrade() -> None:
    conn = op.get_bind()
    if not _table_exists(conn, 'account_audit_logs'):
        return

    table = 'account_audit_logs'
    columns_to_drop = [
        "account_slug", "account_name", "subscription_tier",
        "changed_fields", "reason", "created_by", "updated_by", "updated_at",
    ]
    for col_name in columns_to_drop:
        if _column_exists(conn, table, col_name):
            op.drop_column(table, col_name)
