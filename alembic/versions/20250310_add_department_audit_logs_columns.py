"""add missing columns to department_audit_logs for Version History

Revision ID: 20250310_dept_audit_cols
Revises: 20250310_role_audit_cols
Create Date: 2025-03-10

Adds columns required by DepartmentAuditLog ORM and BaseAuditLog/BaseEntity
that were not in migration 001: department_name, department_code, workspace_id,
account_id, parent_department_id, manager_user_id, manager_change, cost_center,
budget_allocated, headcount, is_active, hierarchy_change, metadata_changes,
reorganization_id, changed_fields, reason, created_by, updated_by, updated_at.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250310_dept_audit_cols'
down_revision: Union[str, None] = '20250310_role_audit_cols'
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
    if not _table_exists(conn, 'department_audit_logs'):
        return

    table = 'department_audit_logs'
    columns_to_add = [
        # BaseAuditLog / BaseEntity
        ("changed_fields", sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("reason", sa.Column("reason", sa.String(500), nullable=True)),
        ("created_by", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_by", sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)),
        # Department-specific
        ("department_name", sa.Column("department_name", sa.String(255), nullable=True)),
        ("department_code", sa.Column("department_code", sa.String(50), nullable=True)),
        ("workspace_id", sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("account_id", sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("parent_department_id", sa.Column("parent_department_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("manager_user_id", sa.Column("manager_user_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("manager_change", sa.Column("manager_change", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("cost_center", sa.Column("cost_center", sa.String(50), nullable=True)),
        ("budget_allocated", sa.Column("budget_allocated", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("headcount", sa.Column("headcount", sa.Integer(), nullable=True)),
        ("is_active", sa.Column("is_active", sa.Boolean(), nullable=True)),
        ("hierarchy_change", sa.Column("hierarchy_change", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("metadata_changes", sa.Column("metadata_changes", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("reorganization_id", sa.Column("reorganization_id", sa.String(100), nullable=True)),
    ]
    for col_name, col_def in columns_to_add:
        if not _column_exists(conn, table, col_name):
            op.add_column(table, col_def)


def downgrade() -> None:
    conn = op.get_bind()
    if not _table_exists(conn, 'department_audit_logs'):
        return

    table = 'department_audit_logs'
    columns_to_drop = [
        "changed_fields", "reason", "created_by", "updated_by", "updated_at",
        "department_name", "department_code", "workspace_id", "account_id",
        "parent_department_id", "manager_user_id", "manager_change", "cost_center",
        "budget_allocated", "headcount", "is_active", "hierarchy_change",
        "metadata_changes", "reorganization_id",
    ]
    for col_name in columns_to_drop:
        if _column_exists(conn, table, col_name):
            op.drop_column(table, col_name)
