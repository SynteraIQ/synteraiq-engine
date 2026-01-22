"""004_finance_entities

Revision ID: f3bf3d6db79a
Revises: 35e8e8e2afd0
Create Date: 2025-08-23 22:00:06.489678

Finance entities for Capital Expenditure (CapEx) management with audit logs:
- aop_projects: Annual Operating Plan projects  
- aop_project_years: Yearly budget allocations
- aop_upload_history: Track AOP file upload history and validation errors
- capex_proposals: Capital expenditure proposals
- capex_approval_history: Detailed approval tracking
- capex_attachments: File attachments for proposals
- approval_thresholds: Approval rules based on amount ranges
- *_audit: Audit trail for finance entities

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'f3bf3d6db79a'
down_revision: Union[str, None] = '35e8e8e2afd0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create aop_projects table
    op.create_table('aop_projects',
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('project_no', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('type', sa.String(length=100), nullable=False),
        sa.Column('nature', sa.String(length=100), nullable=False),
        sa.Column('category', sa.String(length=100), nullable=True),
        sa.Column('location', sa.String(length=200), nullable=True),
        sa.Column('priority', sa.String(length=20), nullable=True),
        sa.Column('status', sa.String(length=50), server_default=sa.text("'active'"), nullable=False),
        sa.Column('start_date', sa.Date(), nullable=True),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('total_budget', sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column('currency', sa.String(length=3), server_default=sa.text("'INR'"), nullable=False),
        sa.Column('department_id', sa.UUID(), nullable=False),
        sa.Column('io_wbs_issued', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('wbs_number', sa.String(length=100), nullable=True),
        sa.Column('covered_in_mytp', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('fiscal_year IS NULL OR fiscal_year >= 2020', name='ck_aop_project_valid_fiscal_year'),
        sa.CheckConstraint('total_budget >= 0', name='ck_aop_budget_nonnegative'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_aop_projects_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_aop_projects_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name='fk_aop_projects_department', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_aop_projects_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_aop_projects'),
        sa.UniqueConstraint('account_id', 'workspace_id', 'project_no', name='uq_aop_project_tenant_workspace_no'),
        comment='Annual Operating Plan projects for budget tracking'
    )
    op.create_index('ix_aop_projects_account_id', 'aop_projects', ['account_id'], unique=False)
    op.create_index('ix_aop_projects_active', 'aop_projects', ['workspace_id', 'status', 'deleted_at'], unique=False)
    op.create_index('ix_aop_projects_created_at', 'aop_projects', ['created_at'], unique=False)
    op.create_index('ix_aop_projects_created_by', 'aop_projects', ['created_by'], unique=False)
    op.create_index('ix_aop_projects_deleted_at', 'aop_projects', ['deleted_at'], unique=False)
    op.create_index('ix_aop_projects_department_id', 'aop_projects', ['department_id'], unique=False)
    op.create_index('ix_aop_projects_project_no', 'aop_projects', ['project_no'], unique=False)
    op.create_index('ix_aop_projects_fiscal_year', 'aop_projects', ['fiscal_year'], unique=False)
    op.create_index('ix_aop_projects_account_workspace', 'aop_projects', ['account_id', 'workspace_id'], unique=False)
    op.create_index('ix_aop_projects_status', 'aop_projects', ['status'], unique=False)
    op.create_index('ix_aop_projects_updated_by', 'aop_projects', ['updated_by'], unique=False)
    op.create_index('ix_aop_projects_workspace_id', 'aop_projects', ['workspace_id'], unique=False)
    
    # Create aop_project_years table
    op.create_table('aop_project_years',
        sa.Column('project_id', sa.UUID(), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('planned', sa.Numeric(precision=15, scale=2), server_default=sa.text('0'), nullable=False),
        sa.Column('actuals_till_date', sa.Numeric(precision=15, scale=2), server_default=sa.text('0'), nullable=False),
        sa.Column('estimate', sa.Numeric(precision=15, scale=2), server_default=sa.text('0'), nullable=False),
        sa.Column('likely', sa.Numeric(precision=15, scale=2), server_default=sa.text('0'), nullable=False),
        sa.Column('approved', sa.Numeric(precision=15, scale=2), server_default=sa.text('0'), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('fiscal_year >= 2020 AND fiscal_year <= 2100', name='ck_project_year_valid_fiscal'),
        sa.CheckConstraint('planned >= 0', name='ck_project_year_non_negative_planned'),
        sa.CheckConstraint('actuals_till_date >= 0', name='ck_project_year_non_negative_actuals'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_aop_project_years_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['project_id'], ['aop_projects.id'], name='fk_aop_project_years_project', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_aop_project_years_deleted_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_aop_project_years'),
        sa.UniqueConstraint('project_id', 'fiscal_year', name='uq_project_year'),
        comment='Yearly budget allocations for AOP projects'
    )
    op.create_index('ix_aop_project_years_account_id', 'aop_project_years', ['account_id'], unique=False)
    op.create_index('ix_project_year_project', 'aop_project_years', ['project_id'], unique=False)
    op.create_index('ix_aop_project_years_created_at', 'aop_project_years', ['created_at'], unique=False)
    op.create_index('ix_aop_project_years_created_by', 'aop_project_years', ['created_by'], unique=False)
    op.create_index('ix_aop_project_years_deleted_at', 'aop_project_years', ['deleted_at'], unique=False)
    op.create_index('ix_project_year_fiscal', 'aop_project_years', ['fiscal_year'], unique=False)
    op.create_index('ix_aop_project_years_updated_by', 'aop_project_years', ['updated_by'], unique=False)
    
    # Create capex_proposals table
    op.create_table('capex_proposals',
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('proposal_no', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        sa.Column('priority', sa.String(length=20), server_default=sa.text("'medium'"), nullable=False),
        sa.Column('status', sa.String(length=50), server_default=sa.text("'draft'"), nullable=False),
        sa.Column('category', sa.String(length=50), server_default=sa.text("'budgeted'"), nullable=False),
        sa.Column('payback_roi', sa.Text(), nullable=True),
        sa.Column('notes_for_approval', sa.Text(), nullable=True),
        sa.Column('amount', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('cost_breakdown', postgresql.JSON(astext_type=sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column('department_id', sa.UUID(), nullable=True),
        sa.Column('submitted_by', sa.UUID(), nullable=True),
        sa.Column('aop_project_id', sa.UUID(), nullable=True),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('submission_count', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('workflow_definition_id', sa.UUID(), nullable=True),
        sa.Column('workflow_run_id', sa.UUID(), nullable=True),
        sa.Column('workflow_state', postgresql.JSON(astext_type=sa.Text()), server_default=sa.text("'{}'"), nullable=False),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_by', sa.UUID(), nullable=True),
        sa.Column('approval_notes', sa.Text(), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('is_locked', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('locked_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('locked_by', sa.UUID(), nullable=True),
        sa.Column('lock_reason', sa.String(length=200), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('amount > 0', name='ck_capex_positive_amount'),
        sa.CheckConstraint("category IN ('budgeted', 'unbudgeted')", name='ck_capex_valid_category'),
        sa.CheckConstraint('fiscal_year >= 2020 AND fiscal_year <= 2100', name='ck_capex_valid_year'),
        sa.CheckConstraint("priority IN ('low', 'medium', 'high', 'critical')", name='ck_capex_priority_valid'),
        sa.CheckConstraint("status IN ('draft', 'submitted', 'pending_approval', 'approved', 'rejected', 'on_hold', 'cancelled')", name='ck_capex_valid_status'),
        sa.CheckConstraint("(status = 'draft' AND is_locked = false) OR (status != 'draft')", name='ck_capex_draft_not_locked'),
        sa.CheckConstraint("(status IN ('approved', 'cancelled') AND is_locked = true) OR (status NOT IN ('approved', 'cancelled'))", name='ck_capex_final_locked'),
        sa.CheckConstraint('submission_count >= 0', name='ck_capex_non_negative_submission'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_capex_proposals_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['aop_project_id'], ['aop_projects.id'], name='fk_capex_proposals_aop_project', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], name='fk_capex_proposals_approved_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_capex_proposals_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], name='fk_capex_proposals_department', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], name='fk_capex_proposals_submitted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workflow_definition_id'], ['workflow_definitions.id'], name='fk_capex_proposals_workflow_def', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['locked_by'], ['users.id'], name='fk_capex_proposals_locked_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_capex_proposals_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_capex_proposals'),
        sa.UniqueConstraint('workspace_id', 'proposal_no', name='uq_capex_proposal_workspace_no'),
        comment='Capital expenditure proposals requiring approval'
    )
    # Performance indexes for CapEx proposals
    op.create_index('ix_capex_account_id', 'capex_proposals', ['account_id'], unique=False)
    op.create_index('ix_capex_aop_project', 'capex_proposals', ['aop_project_id'], unique=False)
    op.create_index('ix_capex_created_at', 'capex_proposals', ['created_at'], unique=False)
    op.create_index('ix_capex_created_by', 'capex_proposals', ['created_by'], unique=False)
    op.create_index('ix_capex_deleted_at', 'capex_proposals', ['deleted_at'], unique=False)
    op.create_index('ix_capex_department', 'capex_proposals', ['department_id'], unique=False)
    op.create_index('ix_capex_fiscal_year', 'capex_proposals', ['fiscal_year'], unique=False)
    op.create_index('ix_capex_pending_approval', 'capex_proposals', ['workspace_id', 'status', 'priority'],
                   postgresql_where=sa.text("status = 'pending_approval'"), unique=False)
    op.create_index('ix_capex_proposal_no', 'capex_proposals', ['proposal_no'], unique=False)
    op.create_index('ix_capex_submitted_by', 'capex_proposals', ['submitted_by'], unique=False)
    op.create_index('ix_capex_status', 'capex_proposals', ['status'], unique=False)
    op.create_index('ix_capex_updated_by', 'capex_proposals', ['updated_by'], unique=False)
    op.create_index('ix_capex_workflow_definition', 'capex_proposals', ['workflow_definition_id'], unique=False)
    op.create_index('ix_capex_account_status', 'capex_proposals', ['account_id', 'status'], unique=False)
    op.create_index('ix_capex_draft', 'capex_proposals', ['workspace_id', 'created_by'],
                   postgresql_where=sa.text("status = 'draft'"), unique=False)
    op.create_index('ix_capex_approved', 'capex_proposals', ['workspace_id', 'approved_at'],
                   postgresql_where=sa.text("status = 'approved'"), unique=False)
    op.create_index('ix_capex_workspace', 'capex_proposals', ['workspace_id'], unique=False)
    
    # Create approval_thresholds table
    op.create_table('approval_thresholds',
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('min_amount', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('max_amount', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('approval_role', sa.String(length=50), nullable=False),
        sa.Column('approval_level', sa.Integer(), nullable=False),
        sa.Column('approval_title', sa.String(length=100), nullable=False),
        sa.Column('auto_approve_below', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('skip_if_budgeted', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('skip_if_recurring', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('description', sa.String(length=500), nullable=True),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record (no FK constraint)'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record (no FK constraint)'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('approval_level > 0 AND approval_level <= 10', name='ck_threshold_valid_level'),
        sa.CheckConstraint('max_amount IS NULL OR max_amount > min_amount', name='ck_threshold_max_greater_min'),
        sa.CheckConstraint('min_amount >= 0', name='ck_threshold_min_nonnegative'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_approval_thresholds_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_approval_thresholds_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_approval_thresholds_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_approval_thresholds'),
        comment='Approval threshold rules for different budget ranges'
    )
    op.create_index('ix_approval_thresholds_account_id', 'approval_thresholds', ['account_id'], unique=False)
    op.create_index('ix_approval_thresholds_active', 'approval_thresholds', ['workspace_id', 'is_active', 'deleted_at'], unique=False)
    op.create_index('ix_approval_thresholds_amounts', 'approval_thresholds', ['min_amount', 'max_amount'], unique=False)
    op.create_index('ix_approval_thresholds_created_at', 'approval_thresholds', ['created_at'], unique=False)
    op.create_index('ix_approval_thresholds_created_by', 'approval_thresholds', ['created_by'], unique=False)
    op.create_index('ix_approval_thresholds_deleted_at', 'approval_thresholds', ['deleted_at'], unique=False)
    op.create_index('ix_approval_thresholds_updated_by', 'approval_thresholds', ['updated_by'], unique=False)
    op.create_index('ix_approval_thresholds_workspace_id', 'approval_thresholds', ['workspace_id'], unique=False)
    
    # Create capex_approval_history table (detailed approval tracking)
    op.create_table('capex_approval_history',
        sa.Column('proposal_id', sa.UUID(), nullable=False, comment='Link to the CapEx proposal'),
        sa.Column('step_sequence', sa.Integer(), nullable=False, comment='Order in the approval chain (1, 2, 3, etc.)'),
        sa.Column('step_name', sa.String(length=255), nullable=False, comment='Name of this approval step'),
        sa.Column('action', sa.String(length=50), nullable=False, comment='Primary action: approve, reject, hold, etc.'),
        sa.Column('action_context', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb"), comment='Structured context for the action'),
        sa.Column('action_by', sa.UUID(), nullable=True, comment='User who took the action'),
        sa.Column('action_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False, comment='When the action was taken'),
        sa.Column('role_required', sa.String(length=100), nullable=False, comment='Role that was required for this approval'),
        sa.Column('notes', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'{}'::jsonb"), comment='Structured notes: approval_notes, conditions, private_notes, follow_up_actions'),
        sa.Column('amount_reviewed', sa.Numeric(precision=15, scale=2), nullable=False, comment='Amount reviewed at this step (in account base currency)'),
        sa.Column('amount_approved', sa.Numeric(precision=15, scale=2), nullable=True, comment='Amount approved (in account base currency)'),
        sa.Column('is_auto_approved', sa.Boolean(), server_default=sa.text('false'), nullable=False, comment='Whether this was auto-approved by the system'),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False, comment='Tenant/Account owner'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('step_sequence > 0', name='ck_approval_positive_step'),
        sa.CheckConstraint('amount_approved IS NULL OR amount_approved <= amount_reviewed', name='ck_approval_amount_valid'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_capex_approval_history_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['action_by'], ['users.id'], name='fk_capex_approval_history_action_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_capex_approval_history_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['proposal_id'], ['capex_proposals.id'], name='fk_capex_approval_history_proposal', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_capex_approval_history'),
        comment='Simplified approval history for CapEx proposals - audit trail only'
    )
    op.create_index('ix_capex_approval_action', 'capex_approval_history', ['action'], unique=False)
    op.create_index('ix_capex_approval_actor', 'capex_approval_history', ['action_by'], unique=False)
    op.create_index('ix_capex_approval_account_id', 'capex_approval_history', ['account_id'], unique=False)
    op.create_index('ix_capex_approval_created_by', 'capex_approval_history', ['created_by'], unique=False)
    op.create_index('ix_capex_approval_deleted_at', 'capex_approval_history', ['deleted_at'], unique=False)
    op.create_index('ix_capex_approval_updated_by', 'capex_approval_history', ['updated_by'], unique=False)
    op.create_index('ix_capex_approval_proposal', 'capex_approval_history', ['proposal_id'], unique=False)
    op.create_index('ix_capex_approval_step', 'capex_approval_history', ['proposal_id', 'step_sequence'], unique=False)
    op.create_index('ix_capex_approval_timestamp', 'capex_approval_history', ['action_at'], unique=False)
    
    # GIN indexes for JSON fields
    op.execute("CREATE INDEX ix_capex_approval_action_context_gin ON capex_approval_history USING gin (action_context)")
    op.execute("CREATE INDEX ix_capex_approval_notes_gin ON capex_approval_history USING gin (notes)")
    
    # Create capex_attachments table (file attachments for proposals)
    op.create_table('capex_attachments',
        sa.Column('proposal_id', sa.UUID(), nullable=False, comment='Reference to the CapEx proposal'),
        sa.Column('file_name', sa.String(length=255), nullable=False, comment='Original file name'),
        sa.Column('file_type', sa.String(length=50), nullable=False, comment='MIME type of the file'),
        sa.Column('file_size', sa.Integer(), nullable=False, comment='File size in bytes'),
        sa.Column('storage_path', sa.String(length=500), nullable=True, comment='Path in external storage'),
        sa.Column('storage_url', sa.Text(), nullable=True, comment='Pre-signed URL for access'),
        sa.Column('uploaded_by', sa.UUID(), nullable=True, comment='User who uploaded the file'),
        sa.Column('uploaded_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False, comment='Upload timestamp'),
        sa.Column('description', sa.Text(), nullable=True, comment='Optional description'),
        sa.Column('attachment_type', sa.String(length=50), nullable=True, comment='Type: quote, spec, approval, etc.'),
        sa.Column('created_by', sa.UUID(), nullable=True, comment='User ID who created this record'),
        sa.Column('updated_by', sa.UUID(), nullable=True, comment='User ID who last updated this record'),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False, comment='Tenant/Account owner'),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True, comment='Soft delete timestamp'),
        sa.Column('deleted_by', sa.UUID(), nullable=True, comment='User who deleted this record'),
        sa.Column('delete_reason', sa.String(length=500), nullable=True, comment='Reason for deletion'),
        sa.CheckConstraint('file_size > 0', name='ck_attachment_positive_size'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_capex_attachments_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_capex_attachments_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['proposal_id'], ['capex_proposals.id'], name='fk_capex_attachments_proposal', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], name='fk_capex_attachments_uploaded_by', ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id', name='pk_capex_attachments'),
        comment='File attachments for CapEx proposals'
    )
    op.create_index('ix_capex_attachments_account', 'capex_attachments', ['account_id'], unique=False)
    op.create_index('ix_capex_attachments_created_by', 'capex_attachments', ['created_by'], unique=False)
    op.create_index('ix_capex_attachments_deleted_at', 'capex_attachments', ['deleted_at'], unique=False)
    op.create_index('ix_capex_attachments_proposal', 'capex_attachments', ['proposal_id'], unique=False)
    op.create_index('ix_capex_attachments_type', 'capex_attachments', ['attachment_type'], unique=False)
    op.create_index('ix_capex_attachments_updated_by', 'capex_attachments', ['updated_by'], unique=False)
    op.create_index('ix_capex_attachments_uploaded_by', 'capex_attachments', ['uploaded_by'], unique=False)
    
    # Create capex_proposal_audit table
    op.create_table('capex_proposal_audit',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('approval_notes', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_capex_audit_user', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['entity_id'], ['capex_proposals.id'], name='fk_capex_audit_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_capex_proposal_audit'),
        comment='Audit trail for CapEx proposal changes'
    )
    op.create_index('ix_capex_audit_action', 'capex_proposal_audit', ['action'], unique=False)
    op.create_index('ix_capex_audit_performed_at', 'capex_proposal_audit', ['performed_at'], unique=False)
    op.create_index('ix_capex_audit_performed_by', 'capex_proposal_audit', ['performed_by'], unique=False)
    op.create_index('ix_capex_audit_entity_id', 'capex_proposal_audit', ['entity_id'], unique=False)
    
    # Create aop_project_audit table
    op.create_table('aop_project_audit',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_aop_project_audit_user', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['entity_id'], ['aop_projects.id'], name='fk_aop_project_audit_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_aop_project_audit'),
        comment='Audit trail for AOP project changes'
    )
    op.create_index('ix_aop_project_audit_action', 'aop_project_audit', ['action'], unique=False)
    op.create_index('ix_aop_project_audit_performed_at', 'aop_project_audit', ['performed_at'], unique=False)
    op.create_index('ix_aop_project_audit_performed_by', 'aop_project_audit', ['performed_by'], unique=False)
    op.create_index('ix_aop_project_audit_entity_id', 'aop_project_audit', ['entity_id'], unique=False)
    
    # Create aop_project_year_audit table
    op.create_table('aop_project_year_audit',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_aop_year_audit_user', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['entity_id'], ['aop_project_years.id'], name='fk_aop_year_audit_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_aop_project_year_audit'),
        comment='Audit trail for AOP project year changes'
    )
    op.create_index('ix_aop_year_audit_action', 'aop_project_year_audit', ['action'], unique=False)
    op.create_index('ix_aop_year_audit_performed_at', 'aop_project_year_audit', ['performed_at'], unique=False)
    op.create_index('ix_aop_year_audit_performed_by', 'aop_project_year_audit', ['performed_by'], unique=False)
    op.create_index('ix_aop_year_audit_entity_id', 'aop_project_year_audit', ['entity_id'], unique=False)
    
    # Create approval_threshold_audit table
    op.create_table('approval_threshold_audit',
        sa.Column('entity_id', sa.UUID(), nullable=False),
        sa.Column('action', sa.String(length=50), nullable=False),
        sa.Column('performed_by', sa.UUID(), nullable=True),
        sa.Column('performed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column('metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('session_id', sa.String(length=100), nullable=True),
        sa.Column('request_id', sa.String(length=100), nullable=True),
        sa.Column('ip_address', sa.String(length=45), nullable=True),
        sa.Column('user_agent', sa.Text(), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['performed_by'], ['users.id'], name='fk_threshold_audit_user', ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['entity_id'], ['approval_thresholds.id'], name='fk_threshold_audit_entity', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_approval_threshold_audit'),
        comment='Audit trail for approval threshold changes'
    )
    op.create_index('ix_threshold_audit_action', 'approval_threshold_audit', ['action'], unique=False)
    op.create_index('ix_threshold_audit_performed_at', 'approval_threshold_audit', ['performed_at'], unique=False)
    op.create_index('ix_threshold_audit_performed_by', 'approval_threshold_audit', ['performed_by'], unique=False)
    op.create_index('ix_threshold_audit_entity_id', 'approval_threshold_audit', ['entity_id'], unique=False)


    # Create aop_upload_history table
    op.create_table('aop_upload_history',
        sa.Column('workspace_id', sa.UUID(), nullable=False),
        sa.Column('filename', sa.String(length=255), nullable=False),
        sa.Column('original_filename', sa.String(length=255), nullable=False),
        sa.Column('file_size', sa.BigInteger(), nullable=False),
        sa.Column('file_type', sa.String(length=50), server_default=sa.text("'CSV'"), nullable=False),
        sa.Column('status', sa.String(length=20), server_default=sa.text("'PROCESSING'"), nullable=False),
        sa.Column('projects_created', sa.Integer(), server_default='0', nullable=False),
        sa.Column('projects_updated', sa.Integer(), server_default='0', nullable=False),
        sa.Column('projects_skipped', sa.Integer(), server_default='0', nullable=False),
        sa.Column('total_rows', sa.Integer(), server_default='0', nullable=False),
        sa.Column('total_successful', sa.Integer(), server_default='0', nullable=False),
        sa.Column('total_failed', sa.Integer(), server_default='0', nullable=False),
        sa.Column('success_rate', sa.Integer(), server_default='0', nullable=False),
        sa.Column('error_details', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column('error_count', sa.Integer(), server_default='0', nullable=False),
        sa.Column('processing_notes', sa.Text(), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('processing_time', sa.Integer(), nullable=True),
        sa.Column('uploaded_by', sa.UUID(), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.UUID(), nullable=True),
        sa.Column('updated_by', sa.UUID(), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', sa.UUID(), nullable=True),
        sa.Column('delete_reason', sa.String(length=500), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], name='fk_aop_upload_history_account', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], name='fk_aop_upload_history_created_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name='fk_aop_upload_history_updated_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['deleted_by'], ['users.id'], name='fk_aop_upload_history_deleted_by', ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], name='fk_aop_upload_history_uploaded_by', ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], name='fk_aop_upload_history_workspace', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_aop_upload_history'),
        comment='Track AOP file upload history and validation errors'
    )
    op.create_index('ix_aop_upload_history_account_id', 'aop_upload_history', ['account_id'], unique=False)
    op.create_index('ix_aop_upload_history_status', 'aop_upload_history', ['status'], unique=False)
    op.create_index('ix_aop_upload_history_uploaded_at', 'aop_upload_history', ['uploaded_at'], unique=False)
    op.create_index('ix_aop_upload_history_uploaded_by', 'aop_upload_history', ['uploaded_by'], unique=False)
    op.create_index('ix_aop_upload_history_deleted_at', 'aop_upload_history', ['deleted_at'], unique=False)


def downgrade() -> None:
    # Drop audit tables first
    op.drop_table('approval_threshold_audit')
    op.drop_table('aop_project_year_audit')
    op.drop_table('aop_project_audit')
    
    # Drop aop_upload_history table
    op.drop_table('aop_upload_history')
    op.drop_table('capex_proposal_audit')
    
    # Drop additional CapEx tables
    op.drop_table('capex_attachments')
    op.drop_table('capex_approval_history')
    
    # Drop main tables in reverse order of creation
    op.drop_table('approval_thresholds')
    op.drop_table('capex_proposals')
    op.drop_table('aop_project_years')
    op.drop_table('aop_projects')
