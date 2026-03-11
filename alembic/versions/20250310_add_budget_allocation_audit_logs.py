"""add aop_project_audit_logs columns + budget_allocation_audit_logs table for Version History

Revision ID: 20250310_budget_audit
Revises: 20250310_aop_audit_cols
Create Date: 2025-03-10

1) Ensures aop_project_audit_logs exists (rename from aop_project_audit if needed)
   and adds columns required by AOPProjectAudit ORM (account_id, project_no, etc.).
2) Creates budget_allocation_audit_logs for Budget Allocation entity version history.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250310_budget_audit'
down_revision: Union[str, None] = '20250310_aop_audit_cols'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(conn, table: str, column: str) -> bool:
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
    ), {"t": table, "c": column})
    return result.fetchone() is not None


def _table_exists(conn, table: str) -> bool:
    return conn.dialect.has_table(conn, table)


def _upgrade_aop_project_audit_logs(conn) -> None:
    """Rename aop_project_audit -> aop_project_audit_logs if needed and add missing columns."""
    if _table_exists(conn, 'aop_project_audit') and not _table_exists(conn, 'aop_project_audit_logs'):
        op.rename_table('aop_project_audit', 'aop_project_audit_logs')

    if not _table_exists(conn, 'aop_project_audit_logs'):
        return

    table = 'aop_project_audit_logs'
    columns_to_add = [
        ("account_id", sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("project_no", sa.Column("project_no", sa.String(50), nullable=True)),
        ("project_name", sa.Column("project_name", sa.String(255), nullable=True)),
        ("department_id", sa.Column("department_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("workspace_id", sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("playbook_id", sa.Column("playbook_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("status_change", sa.Column("status_change", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("priority_change", sa.Column("priority_change", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("fiscal_year", sa.Column("fiscal_year", sa.Integer(), nullable=True)),
        ("affected_proposals_count", sa.Column("affected_proposals_count", sa.Integer(), nullable=True)),
        ("total_budget_impact", sa.Column("total_budget_impact", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("changed_fields", sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("reason", sa.Column("reason", sa.String(500), nullable=True)),
        ("created_by", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_by", sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for col_name, col_def in columns_to_add:
        if not _column_exists(conn, table, col_name):
            op.add_column(table, col_def)


def upgrade() -> None:
    conn = op.get_bind()
    _upgrade_aop_project_audit_logs(conn)

    if _table_exists(conn, 'budget_allocation_audit_logs'):
        return  # Already created (e.g. by a previous run)

    op.create_table(
        'budget_allocation_audit_logs',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('entity_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('action', sa.String(50), nullable=False),
        sa.Column('performed_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('changed_fields', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('reason', sa.String(500), nullable=True),
        sa.Column('ip_address', sa.String(45), nullable=True),
        sa.Column('user_agent', sa.String(500), nullable=True),
        sa.Column('request_id', sa.String(100), nullable=True),
        sa.Column('session_id', sa.String(100), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('fiscal_year', sa.Integer(), nullable=True),
        sa.Column('entity_type', sa.String(50), nullable=True),
        sa.Column('total_budget', sa.Numeric(20, 2), nullable=True),
        sa.Column('budget_display', sa.String(120), nullable=True),
        sa.ForeignKeyConstraint(['entity_id'], ['budget_allocations.id'], name='fk_budget_allocation_audit_entity', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_budget_allocation_audit_user', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_budget_allocation_audit_logs'),
        comment='Audit trail for budget allocation changes',
    )
    op.create_index('ix_budget_allocation_audit_entity_id', 'budget_allocation_audit_logs', ['entity_id'], unique=False)
    op.create_index('ix_budget_allocation_audit_performed_at', 'budget_allocation_audit_logs', ['performed_at'], unique=False)
    op.create_index('ix_budget_allocation_audit_entity_time', 'budget_allocation_audit_logs', ['entity_id', 'performed_at'], unique=False)
    op.create_index('ix_budget_allocation_audit_account_fy', 'budget_allocation_audit_logs', ['account_id', 'fiscal_year', 'performed_at'], unique=False)


def downgrade() -> None:
    # Drop budget_allocation_audit_logs
    if _table_exists(op.get_bind(), 'budget_allocation_audit_logs'):
        op.drop_index('ix_budget_allocation_audit_account_fy', table_name='budget_allocation_audit_logs')
        op.drop_index('ix_budget_allocation_audit_entity_time', table_name='budget_allocation_audit_logs')
        op.drop_index('ix_budget_allocation_audit_performed_at', table_name='budget_allocation_audit_logs')
        op.drop_index('ix_budget_allocation_audit_entity_id', table_name='budget_allocation_audit_logs')
        op.drop_table('budget_allocation_audit_logs')

    # Remove columns added to aop_project_audit_logs (do not rename back to aop_project_audit)
    conn = op.get_bind()
    if _table_exists(conn, 'aop_project_audit_logs'):
        table = 'aop_project_audit_logs'
        for col in [
            "account_id", "project_no", "project_name", "department_id", "workspace_id", "playbook_id",
            "status_change", "priority_change", "fiscal_year", "affected_proposals_count", "total_budget_impact",
            "changed_fields", "reason", "created_by", "updated_by", "updated_at",
        ]:
            if _column_exists(conn, table, col):
                op.drop_column(table, col)
