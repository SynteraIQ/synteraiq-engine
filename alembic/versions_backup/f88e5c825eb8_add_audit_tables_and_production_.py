"""Add audit tables and production constraints

Revision ID: f88e5c825eb8
Revises: 968440d0d960
Create Date: 2025-08-24 12:44:35.097894

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql as psql


# revision identifiers, used by Alembic.
revision: str = 'f88e5c825eb8'
down_revision: Union[str, None] = '968440d0d960'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # =========================
    # CAPEX PROPOSAL AUDIT TABLE
    # =========================
    op.create_table(
        "capex_proposal_audits",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Entity reference
        sa.Column("proposal_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposal_no", sa.String(50), nullable=False),
        
        # Audit action
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("action_description", sa.Text(), nullable=True),
        
        # User context
        sa.Column("performed_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("performed_by_email", sa.String(255), nullable=True),
        sa.Column("performed_role", sa.String(100), nullable=True),
        sa.Column("on_behalf_of", psql.UUID(as_uuid=True), nullable=True),
        
        # Session context
        sa.Column("session_id", sa.String(128), nullable=True),
        sa.Column("request_id", sa.String(128), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        
        # Change details
        sa.Column("field_changes", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("previous_values", sa.JSON(), nullable=True),
        sa.Column("new_values", sa.JSON(), nullable=True),
        
        # Business context
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        
        # Status tracking
        sa.Column("old_status", sa.String(50), nullable=True),
        sa.Column("new_status", sa.String(50), nullable=True),
        
        # Amount tracking
        sa.Column("old_amount", sa.JSON(), nullable=True),
        sa.Column("new_amount", sa.JSON(), nullable=True),
        
        # Workflow context
        sa.Column("workflow_instance_id", sa.String(100), nullable=True),
        sa.Column("workflow_step", sa.String(100), nullable=True),
        
        # Performance metrics
        sa.Column("operation_duration_ms", sa.Integer(), nullable=True),
        sa.Column("validation_duration_ms", sa.Integer(), nullable=True),
        
        # Compliance & Security
        sa.Column("compliance_flags", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("data_classification", sa.String(50), nullable=False, server_default="internal"),
        sa.Column("checksum", sa.String(64), nullable=True),
        
        # Error tracking
        sa.Column("error_code", sa.String(50), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        
        # Additional context
        sa.Column("tags", sa.JSON(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("metadata", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        
        # Constraints
        sa.CheckConstraint("created_at = updated_at", name="ck_audit_immutable"),
        sa.CheckConstraint(
            "action IN ('create', 'update', 'delete', 'restore', 'submit', "
            "'approve', 'reject', 'lock', 'unlock', 'workflow_start', "
            "'workflow_complete', 'status_change', 'amount_change', "
            "'attachment_add', 'attachment_remove')",
            name="ck_audit_valid_action"
        ),
        sa.ForeignKeyConstraint(["proposal_id"], ["capex_proposals.id"], name="fk_capex_audit_proposal", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["performed_by"], ["users.id"], name="fk_capex_audit_performed_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["on_behalf_of"], ["users.id"], name="fk_capex_audit_on_behalf", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_capex_audit_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_capex_audit_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_capex_audit_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_capex_audit_updated_by", ondelete="SET NULL"),
    )
    
    # Indexes for capex_proposal_audits
    op.create_index("ix_capex_audit_proposal", "capex_proposal_audits", ["proposal_id", "created_at"])
    op.create_index("ix_capex_audit_user", "capex_proposal_audits", ["performed_by", "created_at"])
    op.create_index("ix_capex_audit_action", "capex_proposal_audits", ["action", "created_at"])
    op.create_index("ix_capex_audit_timestamp", "capex_proposal_audits", ["created_at"])
    op.create_index("ix_capex_audit_session", "capex_proposal_audits", ["session_id"])
    op.create_index("ix_capex_audit_request", "capex_proposal_audits", ["request_id"])
    
    # =========================
    # APPROVAL THRESHOLD AUDIT TABLE
    # =========================
    op.create_table(
        "approval_threshold_audits",
        sa.Column("id", psql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("created_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("updated_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Entity reference
        sa.Column("threshold_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("workspace_id", psql.UUID(as_uuid=True), nullable=False),
        sa.Column("account_id", psql.UUID(as_uuid=True), nullable=False),
        
        # Action details
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("change_summary", sa.Text(), nullable=False),
        
        # User context
        sa.Column("performed_by", psql.UUID(as_uuid=True), nullable=True),
        sa.Column("performed_by_email", sa.String(255), nullable=True),
        sa.Column("performed_role", sa.String(100), nullable=True),
        sa.Column("approval_required", sa.String(100), nullable=True),
        sa.Column("approved_by", psql.UUID(as_uuid=True), nullable=True),
        
        # Amount range changes
        sa.Column("old_min_amount", sa.DECIMAL(15, 2), nullable=True),
        sa.Column("new_min_amount", sa.DECIMAL(15, 2), nullable=True),
        sa.Column("old_max_amount", sa.DECIMAL(15, 2), nullable=True),
        sa.Column("new_max_amount", sa.DECIMAL(15, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="USD"),
        
        # Role changes
        sa.Column("old_approval_role", sa.String(50), nullable=True),
        sa.Column("new_approval_role", sa.String(50), nullable=True),
        sa.Column("old_approval_level", sa.Integer(), nullable=True),
        sa.Column("new_approval_level", sa.Integer(), nullable=True),
        
        # SLA changes
        sa.Column("old_sla_hours", sa.Integer(), nullable=True),
        sa.Column("new_sla_hours", sa.Integer(), nullable=True),
        
        # Complete change tracking
        sa.Column("field_changes", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("previous_config", sa.JSON(), nullable=True),
        sa.Column("new_config", sa.JSON(), nullable=True),
        
        # Impact analysis
        sa.Column("affected_proposals_count", sa.Integer(), nullable=True),
        sa.Column("affected_proposals", sa.JSON(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        
        # Compliance
        sa.Column("change_reason", sa.Text(), nullable=True),
        sa.Column("change_ticket", sa.String(50), nullable=True),
        sa.Column("compliance_review", sa.JSON(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("risk_assessment", sa.String(20), nullable=True),
        
        # Session context
        sa.Column("session_id", sa.String(128), nullable=True),
        sa.Column("request_id", sa.String(128), nullable=True),
        sa.Column("ip_address", sa.String(45), nullable=True),
        
        # Validation
        sa.Column("validation_errors", sa.JSON(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=True),
        
        # Constraints
        sa.CheckConstraint("created_at = updated_at", name="ck_threshold_audit_immutable"),
        sa.ForeignKeyConstraint(["threshold_id"], ["approval_thresholds.id"], name="fk_threshold_audit_threshold", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], name="fk_threshold_audit_workspace", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], name="fk_threshold_audit_account", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["performed_by"], ["users.id"], name="fk_threshold_audit_performed_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], name="fk_threshold_audit_approved_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], name="fk_threshold_audit_created_by", ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], name="fk_threshold_audit_updated_by", ondelete="SET NULL"),
    )
    
    # Indexes for approval_threshold_audits
    op.create_index("ix_threshold_audit_threshold", "approval_threshold_audits", ["threshold_id", "created_at"])
    op.create_index("ix_threshold_audit_workspace", "approval_threshold_audits", ["workspace_id", "created_at"])
    op.create_index("ix_threshold_audit_action", "approval_threshold_audits", ["action", "created_at"])
    op.create_index("ix_threshold_audit_user", "approval_threshold_audits", ["performed_by", "created_at"])
    
    # =========================
    # ADD PRODUCTION CONSTRAINTS TO EXISTING TABLES
    # =========================
    
    # Add unique constraint for proposal number within workspace
    op.create_unique_constraint(
        "uq_capex_proposal_workspace_no",
        "capex_proposals",
        ["workspace_id", "proposal_no"]
    )
    
    # Add check constraints for capex_proposals
    op.create_check_constraint(
        "ck_capex_positive_budget",
        "capex_proposals",
        "budget_requested > 0"
    )
    
    op.create_check_constraint(
        "ck_capex_positive_exchange",
        "capex_proposals",
        "exchange_rate > 0"
    )
    
    op.create_check_constraint(
        "ck_capex_positive_base",
        "capex_proposals",
        "budget_base > 0"
    )
    
    op.create_check_constraint(
        "ck_capex_valid_status",
        "capex_proposals",
        "status IN ('draft', 'submitted', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled')"
    )
    
    op.create_check_constraint(
        "ck_capex_valid_priority",
        "capex_proposals",
        "priority IN ('low', 'medium', 'high', 'critical')"
    )
    
    op.create_check_constraint(
        "ck_capex_valid_category",
        "capex_proposals",
        "category IN ('budgeted', 'unbudgeted')"
    )
    
    # Add partial indexes for common queries
    op.execute("""
        CREATE INDEX ix_capex_pending_approval 
        ON capex_proposals (workspace_id, status, priority) 
        WHERE status = 'pending_approval';
    """)
    
    op.execute("""
        CREATE INDEX ix_capex_draft 
        ON capex_proposals (workspace_id, created_by) 
        WHERE status = 'draft';
    """)
    
    op.execute("""
        CREATE INDEX ix_capex_approved 
        ON capex_proposals (workspace_id, approved_at) 
        WHERE status = 'approved';
    """)
    
    # Add partial index for active approval thresholds
    op.execute("""
        CREATE INDEX ix_threshold_active_workspace 
        ON approval_thresholds (workspace_id, min_amount, approval_level) 
        WHERE is_active = true AND deleted_at IS NULL;
    """)
    
    # Triggers for updated_at (audit tables should not have these)
    op.execute("""
        CREATE TRIGGER update_capex_proposal_audits_updated_at BEFORE UPDATE ON capex_proposal_audits
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)
    
    op.execute("""
        CREATE TRIGGER update_approval_threshold_audits_updated_at BEFORE UPDATE ON approval_threshold_audits
        FOR EACH ROW EXECUTE PROCEDURE update_updated_at_column();
    """)


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_index("ix_threshold_active_workspace", "approval_thresholds")
    op.drop_index("ix_capex_approved", "capex_proposals")
    op.drop_index("ix_capex_draft", "capex_proposals")
    op.drop_index("ix_capex_pending_approval", "capex_proposals")
    
    # Drop check constraints
    op.drop_constraint("ck_capex_valid_category", "capex_proposals", type_="check")
    op.drop_constraint("ck_capex_valid_priority", "capex_proposals", type_="check")
    op.drop_constraint("ck_capex_valid_status", "capex_proposals", type_="check")
    op.drop_constraint("ck_capex_positive_base", "capex_proposals", type_="check")
    op.drop_constraint("ck_capex_positive_exchange", "capex_proposals", type_="check")
    op.drop_constraint("ck_capex_positive_budget", "capex_proposals", type_="check")
    op.drop_constraint("uq_capex_proposal_workspace_no", "capex_proposals", type_="unique")
    
    # Drop audit tables
    op.drop_table("approval_threshold_audits")
    op.drop_table("capex_proposal_audits")