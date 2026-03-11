"""add missing columns to capex_proposal_audits

Revision ID: 20250310_capex_audit_cols
Revises: 20250310_capex_audit
Create Date: 2025-03-10

Adds columns required by CapExProposalAudit ORM that may be missing after
rename from capex_proposal_audit (migration 004 had minimal schema).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250310_capex_audit_cols'
down_revision: Union[str, None] = '20250310_capex_audit'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _column_exists(conn, table: str, column: str) -> bool:
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
    ), {"t": table, "c": column})
    row = result.fetchone()
    return row is not None


def upgrade() -> None:
    conn = op.get_bind()
    if not conn.dialect.has_table(conn, 'capex_proposal_audits'):
        return
    table = 'capex_proposal_audits'

    # Add each column only if missing (nullable or with default so existing rows work)
    columns_to_add = [
        ("playbook_id", sa.Column("playbook_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("action_description", sa.Column("action_description", sa.Text(), nullable=True)),
        ("performed_by_email", sa.Column("performed_by_email", sa.String(255), nullable=True)),
        ("performed_role", sa.Column("performed_role", sa.String(100), nullable=True)),
        ("on_behalf_of", sa.Column("on_behalf_of", postgresql.UUID(as_uuid=True), nullable=True)),
        ("old_status", sa.Column("old_status", sa.String(50), nullable=True)),
        ("new_status", sa.Column("new_status", sa.String(50), nullable=True)),
        ("old_amount", sa.Column("old_amount", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("new_amount", sa.Column("new_amount", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("workflow_instance_id", sa.Column("workflow_instance_id", sa.String(100), nullable=True)),
        ("workflow_step", sa.Column("workflow_step", sa.String(100), nullable=True)),
        ("operation_duration_ms", sa.Column("operation_duration_ms", sa.Integer(), nullable=True)),
        ("validation_duration_ms", sa.Column("validation_duration_ms", sa.Integer(), nullable=True)),
        ("compliance_flags", sa.Column("compliance_flags", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default=sa.text("'{}'::jsonb"))),
        ("data_classification", sa.Column("data_classification", sa.String(50), nullable=True, server_default=sa.text("'internal'"))),
        ("checksum_value", sa.Column("checksum_value", sa.String(64), nullable=True)),
        ("error_code", sa.Column("error_code", sa.String(50), nullable=True)),
        ("error_message", sa.Column("error_message", sa.Text(), nullable=True)),
        ("tags", sa.Column("tags", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default=sa.text("'[]'::jsonb"))),
        ("changed_fields", sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("reason", sa.Column("reason", sa.String(500), nullable=True)),
        ("created_by", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_by", sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True)),
    ]
    for col_name, col_def in columns_to_add:
        if not _column_exists(conn, table, col_name):
            op.add_column(table, col_def)
    # metadata column (entity maps as audit_metadata -> "metadata")
    if not _column_exists(conn, table, "metadata"):
        op.add_column(table, sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default=sa.text("'{}'::jsonb")))

    # Indexes for common filters (idempotent: create only if not exist)
    try:
        op.create_index('ix_capex_proposal_audits_playbook_id', table, ['playbook_id'], unique=False)
    except Exception:
        pass


def downgrade() -> None:
    conn = op.get_bind()
    if not conn.dialect.has_table(conn, 'capex_proposal_audits'):
        return
    table = 'capex_proposal_audits'
    cols_to_drop = [
        "playbook_id", "action_description", "performed_by_email", "performed_role", "on_behalf_of",
        "old_status", "new_status", "old_amount", "new_amount", "workflow_instance_id", "workflow_step",
        "operation_duration_ms", "validation_duration_ms", "compliance_flags", "data_classification",
        "checksum_value", "error_code", "error_message", "tags", "changed_fields", "reason",
        "created_by", "updated_by", "updated_at", "metadata"
    ]
    for col in cols_to_drop:
        if _column_exists(conn, table, col):
            op.drop_column(table, col)
    try:
        op.drop_index('ix_capex_proposal_audits_playbook_id', table_name=table)
    except Exception:
        pass
