"""add missing columns to role_audit_logs for Version History

Revision ID: 20250310_role_audit_cols
Revises: 20250310_budget_audit
Create Date: 2025-03-10

Adds performed_by, performed_at (ORM uses these; table had changed_by, changed_at)
and other columns required by RoleAuditLog / BaseAuditLog / BaseEntity:
changed_fields, reason, created_by, updated_by, updated_at, role_id, role_name,
affected_user_id, permission_grant, permissions_affected, scope_type, scope_id.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250310_role_audit_cols'
down_revision: Union[str, None] = '20250310_budget_audit'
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
    if not _table_exists(conn, 'role_audit_logs'):
        return

    table = 'role_audit_logs'
    columns_to_add = [
        ("performed_by", sa.Column("performed_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("performed_at", sa.Column("performed_at", sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True)),
        ("changed_fields", sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("reason", sa.Column("reason", sa.String(500), nullable=True)),
        ("created_by", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_by", sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)),
        ("role_id", sa.Column("role_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("role_name", sa.Column("role_name", sa.String(64), nullable=True)),
        ("affected_user_id", sa.Column("affected_user_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("permission_grant", sa.Column("permission_grant", sa.Boolean(), nullable=True)),
        ("permissions_affected", sa.Column("permissions_affected", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("scope_type", sa.Column("scope_type", sa.String(20), nullable=True)),
        ("scope_id", sa.Column("scope_id", postgresql.UUID(as_uuid=True), nullable=True)),
    ]
    for col_name, col_def in columns_to_add:
        if not _column_exists(conn, table, col_name):
            op.add_column(table, col_def)

    # Backfill performed_by/performed_at from changed_by/changed_at so existing rows work
    if _column_exists(conn, table, 'changed_by') and _column_exists(conn, table, 'performed_by'):
        op.execute(sa.text(
            "UPDATE role_audit_logs SET performed_by = changed_by WHERE performed_by IS NULL AND changed_by IS NOT NULL"
        ))
    if _column_exists(conn, table, 'changed_at') and _column_exists(conn, table, 'performed_at'):
        op.execute(sa.text(
            "UPDATE role_audit_logs SET performed_at = changed_at WHERE performed_at IS NULL AND changed_at IS NOT NULL"
        ))
    # Backfill role_id from entity_id (query uses role_id for partition/group by)
    if _column_exists(conn, table, 'entity_id') and _column_exists(conn, table, 'role_id'):
        op.execute(sa.text(
            "UPDATE role_audit_logs SET role_id = entity_id WHERE role_id IS NULL AND entity_id IS NOT NULL"
        ))


def downgrade() -> None:
    conn = op.get_bind()
    if not _table_exists(conn, 'role_audit_logs'):
        return
    table = 'role_audit_logs'
    for col in [
        "performed_by", "performed_at", "changed_fields", "reason",
        "created_by", "updated_by", "updated_at",
        "role_id", "role_name", "affected_user_id", "permission_grant",
        "permissions_affected", "scope_type", "scope_id",
    ]:
        if _column_exists(conn, table, col):
            op.drop_column(table, col)
