"""sync all audit log tables with ORM models

Revision ID: 20250323_sync_audit_all
Revises: 20250323_acct_audit_cols
Create Date: 2025-03-23

Adds BaseEntity / BaseAuditLog columns (created_by, updated_by, updated_at,
changed_fields, reason) and entity-specific columns to every audit table
whose DB schema is behind the SQLAlchemy model.

Tables fixed:
  - budget_allocation_audit_logs   (missing created_by, updated_by, updated_at)
  - account_membership_audit_logs  (missing many — remapped from old schema)
  - workspace_membership_audit_logs
  - workspace_audit_logs
  - aop_project_year_audit  → renamed to aop_project_year_audit_logs + add cols
  - approval_threshold_audit → renamed to approval_threshold_audits + add cols
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = '20250323_sync_audit_all'
down_revision: Union[str, None] = '20250323_acct_audit_cols'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _col_exists(conn, table: str, column: str) -> bool:
    result = conn.execute(sa.text(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = :t AND column_name = :c"
    ), {"t": table, "c": column})
    return result.fetchone() is not None


def _table_exists(conn, table: str) -> bool:
    return conn.dialect.has_table(conn, table)


# Columns every audit table inherits from BaseEntity + BaseAuditLog
_BASE_COLUMNS = [
    ("changed_fields", sa.Column("changed_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
    ("reason", sa.Column("reason", sa.String(500), nullable=True)),
    ("created_by", sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True)),
    ("updated_by", sa.Column("updated_by", postgresql.UUID(as_uuid=True), nullable=True)),
    ("updated_at", sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True)),
]


def _add_missing(table: str, columns: list) -> None:
    """Add columns that don't yet exist in *table*."""
    conn = op.get_bind()
    if not _table_exists(conn, table):
        return
    for col_name, col_def in columns:
        if not _col_exists(conn, table, col_name):
            op.add_column(table, col_def)


def upgrade() -> None:
    conn = op.get_bind()

    # ── budget_allocation_audit_logs ──────────────────────────────────────
    _add_missing("budget_allocation_audit_logs", _BASE_COLUMNS)

    # ── account_membership_audit_logs ─────────────────────────────────────
    _add_missing("account_membership_audit_logs", _BASE_COLUMNS + [
        ("account_id", sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("member_user_id", sa.Column("member_user_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("member_email", sa.Column("member_email", sa.String(255), nullable=True)),
        ("role_assigned", sa.Column("role_assigned", sa.String(100), nullable=True)),
        ("is_primary", sa.Column("is_primary", sa.Boolean(), nullable=True)),
        ("invitation_status", sa.Column("invitation_status", sa.String(50), nullable=True)),
        ("invited_by", sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("removal_reason", sa.Column("removal_reason", sa.String(500), nullable=True)),
        ("performed_by", sa.Column("performed_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("performed_at", sa.Column("performed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True)),
    ])

    # ── workspace_membership_audit_logs ───────────────────────────────────
    _add_missing("workspace_membership_audit_logs", _BASE_COLUMNS + [
        ("workspace_id", sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("workspace_name", sa.Column("workspace_name", sa.String(255), nullable=True)),
        ("account_id", sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("member_user_id", sa.Column("member_user_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("member_email", sa.Column("member_email", sa.String(255), nullable=True)),
        ("role_assigned", sa.Column("role_assigned", sa.String(100), nullable=True)),
        ("permissions_granted", sa.Column("permissions_granted", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("access_level", sa.Column("access_level", sa.String(50), nullable=True)),
        ("is_active", sa.Column("is_active", sa.Boolean(), nullable=True)),
        ("invited_by", sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("removal_reason", sa.Column("removal_reason", sa.String(500), nullable=True)),
        ("performed_by", sa.Column("performed_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("performed_at", sa.Column("performed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=True)),
    ])

    # ── workspace_audit_logs ──────────────────────────────────────────────
    _add_missing("workspace_audit_logs", _BASE_COLUMNS + [
        ("account_id", sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("workspace_slug", sa.Column("workspace_slug", sa.String(100), nullable=True)),
        ("workspace_name", sa.Column("workspace_name", sa.String(255), nullable=True)),
        ("member_count", sa.Column("member_count", sa.Integer(), nullable=True)),
    ])

    # ── aop_project_year_audit (ORM expects aop_project_year_audit_logs) ──
    if _table_exists(conn, "aop_project_year_audit") and not _table_exists(conn, "aop_project_year_audit_logs"):
        op.rename_table("aop_project_year_audit", "aop_project_year_audit_logs")

    _add_missing("aop_project_year_audit_logs", _BASE_COLUMNS + [
        ("project_id", sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("project_no", sa.Column("project_no", sa.String(50), nullable=True)),
        ("fiscal_year", sa.Column("fiscal_year", sa.Integer(), nullable=True)),
        ("workspace_id", sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("account_id", sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("planned_change", sa.Column("planned_change", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("actuals_change", sa.Column("actuals_change", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
        ("estimate_change", sa.Column("estimate_change", postgresql.JSONB(astext_type=sa.Text()), nullable=True)),
    ])

    # ── approval_threshold_audit (ORM expects approval_threshold_audits) ──
    if _table_exists(conn, "approval_threshold_audit") and not _table_exists(conn, "approval_threshold_audits"):
        op.rename_table("approval_threshold_audit", "approval_threshold_audits")

    _add_missing("approval_threshold_audits", _BASE_COLUMNS + [
        ("threshold_id", sa.Column("threshold_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("workspace_id", sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("account_id", sa.Column("account_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("playbook_id", sa.Column("playbook_id", postgresql.UUID(as_uuid=True), nullable=True)),
        ("change_summary", sa.Column("change_summary", sa.Text(), nullable=True)),
        ("performed_by_email", sa.Column("performed_by_email", sa.String(255), nullable=True)),
        ("performed_role", sa.Column("performed_role", sa.String(100), nullable=True)),
        ("approval_required", sa.Column("approval_required", sa.String(100), nullable=True)),
        ("approved_by", sa.Column("approved_by", postgresql.UUID(as_uuid=True), nullable=True)),
        ("old_min_amount", sa.Column("old_min_amount", sa.DECIMAL(15, 2), nullable=True)),
        ("new_min_amount", sa.Column("new_min_amount", sa.DECIMAL(15, 2), nullable=True)),
        ("old_max_amount", sa.Column("old_max_amount", sa.DECIMAL(15, 2), nullable=True)),
        ("new_max_amount", sa.Column("new_max_amount", sa.DECIMAL(15, 2), nullable=True)),
        ("currency", sa.Column("currency", sa.String(3), nullable=True)),
        ("old_approval_role", sa.Column("old_approval_role", sa.String(50), nullable=True)),
        ("new_approval_role", sa.Column("new_approval_role", sa.String(50), nullable=True)),
        ("old_approval_level", sa.Column("old_approval_level", sa.Integer(), nullable=True)),
        ("new_approval_level", sa.Column("new_approval_level", sa.Integer(), nullable=True)),
        ("old_sla_hours", sa.Column("old_sla_hours", sa.Integer(), nullable=True)),
        ("new_sla_hours", sa.Column("new_sla_hours", sa.Integer(), nullable=True)),
        ("field_changes", sa.Column("field_changes", sa.JSON(), nullable=True)),
        ("previous_config", sa.Column("previous_config", sa.JSON(), nullable=True)),
        ("new_config", sa.Column("new_config", sa.JSON(), nullable=True)),
        ("affected_proposals_count", sa.Column("affected_proposals_count", sa.Integer(), nullable=True)),
        ("affected_proposals", sa.Column("affected_proposals", sa.JSON(), nullable=True)),
        ("change_reason", sa.Column("change_reason", sa.Text(), nullable=True)),
        ("change_ticket", sa.Column("change_ticket", sa.String(50), nullable=True)),
        ("compliance_review", sa.Column("compliance_review", sa.JSON(), nullable=True)),
        ("risk_assessment", sa.Column("risk_assessment", sa.String(20), nullable=True)),
        ("validation_errors", sa.Column("validation_errors", sa.JSON(), nullable=True)),
        ("warnings", sa.Column("warnings", sa.JSON(), nullable=True)),
    ])


def downgrade() -> None:
    conn = op.get_bind()

    # Reverse table renames
    if _table_exists(conn, "aop_project_year_audit_logs") and not _table_exists(conn, "aop_project_year_audit"):
        op.rename_table("aop_project_year_audit_logs", "aop_project_year_audit")
    if _table_exists(conn, "approval_threshold_audits") and not _table_exists(conn, "approval_threshold_audit"):
        op.rename_table("approval_threshold_audits", "approval_threshold_audit")

    # Not dropping columns in downgrade to avoid data loss — tables existed prior.
