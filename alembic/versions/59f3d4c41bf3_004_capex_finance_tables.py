"""004_capex - finance tables

Revision ID: 59f3d4c41bf3
Revises: 66b3807169f7
Create Date: 2025-01-10 15:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '59f3d4c41bf3'
down_revision: Union[str, Sequence[str], None] = '66b3807169f7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create aop_projects table first (referenced by capex_proposals)
    op.create_table('aop_projects',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('version', sa.String(length=20), server_default='1.0.0', nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        # is_draft removed - use version_status instead
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_reason', sa.Text(), nullable=True),
        sa.Column('version_metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('version_status', sa.String(length=20), server_default='draft', nullable=False),
        sa.Column('parent_version_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('department', sa.String(length=100), nullable=False),
        sa.Column('project_no', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('type', sa.String(length=100), server_default='', nullable=False),
        sa.Column('nature', sa.String(length=100), server_default='', nullable=False),
        sa.Column('priority', sa.String(length=50), server_default='MEDIUM', nullable=False),
        sa.Column('category', sa.String(length=100), nullable=True),
        sa.Column('io_wbs_issued', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('wbs_number', sa.String(length=100), nullable=True),
        sa.Column('covered_in_mytp', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        sa.Column('status', sa.String(length=100), server_default='draft', nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_aop_projects_workspace_code', 'aop_projects', ['workspace_id', 'project_no'], unique=False)
    op.create_index('idx_aop_projects_version_status', 'aop_projects', ['version_status'], unique=False)
    op.create_index('idx_aop_projects_is_current', 'aop_projects', ['is_current'], unique=False)
    op.create_index('idx_aop_projects_parent_version', 'aop_projects', ['parent_version_id'], unique=False)
    op.create_index('ix_aop_project_status', 'aop_projects', ['status'], unique=False)
    
    # Create aop_project_years table
    op.create_table('aop_project_years',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('project_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(length=3), server_default='USD', nullable=False),
        sa.Column('exchange_rate', sa.Numeric(precision=10, scale=6), server_default='1.0', nullable=False),
        sa.Column('amount_in_currency', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('amount_in_base', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('planned', sa.Numeric(precision=15, scale=2), server_default='0', nullable=False),
        sa.Column('actuals_till_date', sa.Numeric(precision=15, scale=2), server_default='0', nullable=False),
        sa.Column('estimate', sa.Numeric(precision=15, scale=2), server_default='0', nullable=False),
        sa.Column('likely', sa.Numeric(precision=15, scale=2), server_default='0', nullable=False),
        sa.Column('approved', sa.Numeric(precision=15, scale=2), server_default='0', nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['project_id'], ['aop_projects.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'fiscal_year', name='uq_project_year')
    )
    op.create_index('ix_project_year_fiscal', 'aop_project_years', ['fiscal_year'], unique=False)

    # Create capex_proposals table (depends on aop_projects)
    op.create_table('capex_proposals',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        # Versioning fields
        sa.Column('version', sa.String(length=20), server_default='1.0.0', nullable=False),
        sa.Column('is_current', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        # is_draft removed - use version_status instead
        sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('published_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('archived_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('archived_reason', sa.Text(), nullable=True),
        sa.Column('version_metadata', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column('version_status', sa.String(length=20), server_default='draft', nullable=False),
        sa.Column('parent_version_id', postgresql.UUID(as_uuid=True), nullable=True),
        # Basic Information
        sa.Column('proposal_no', sa.String(length=50), nullable=False),
        sa.Column('name', sa.String(length=255), nullable=False),  # Changed from title
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('category', sa.String(length=50), nullable=False),  # Budgeted/Unbudgeted
        sa.Column('aop_project_id', postgresql.UUID(as_uuid=True), nullable=True),
        # Financial Details  
        sa.Column('currency', sa.String(length=3), server_default='USD', nullable=False),
        sa.Column('budget_requested', sa.Numeric(precision=15, scale=2), nullable=False),  # Changed from amount_requested
        sa.Column('exchange_rate', sa.Numeric(precision=10, scale=6), server_default='1.0', nullable=False),
        sa.Column('budget_base', sa.Numeric(precision=15, scale=2), nullable=False),  # Changed from amount_approved
        sa.Column('cost_breakdown', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        # Business Case
        sa.Column('justification', sa.Text(), nullable=True),
        sa.Column('payback_roi', sa.Text(), nullable=True),
        sa.Column('priority', sa.String(length=20), server_default='MEDIUM', nullable=False),
        # Timeline & Vendor
        sa.Column('expected_completion_date', sa.Date(), nullable=True),
        sa.Column('vendor_details', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        # Workflow & Status
        sa.Column('status', sa.String(length=50), server_default='draft', nullable=False),
        sa.Column('submitted_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approved_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approval_notes', sa.Text(), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        # Workflow integration fields
        sa.Column('workflow_template_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('workflow_definition_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('workflow_instance_id', sa.String(length=255), nullable=True),
        sa.Column('workflow_state', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['aop_project_id'], ['aop_projects.id'], ),
        sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_capex_proposals_account_proposal_no', 'capex_proposals', ['account_id', 'proposal_no'], unique=False)
    op.create_index('idx_capex_proposals_status', 'capex_proposals', ['status'], unique=False)
    op.create_index('idx_capex_proposals_version_status', 'capex_proposals', ['version_status'], unique=False)
    op.create_index('idx_capex_proposals_is_current', 'capex_proposals', ['is_current'], unique=False)
    op.create_index('idx_capex_proposals_parent_version', 'capex_proposals', ['parent_version_id'], unique=False)
    op.create_index('ix_capex_proposals_proposal_no', 'capex_proposals', ['proposal_no'], unique=False)
    op.create_index('ix_capex_proposals_version', 'capex_proposals', ['version'], unique=False)
    op.create_index('ix_capex_proposals_account_status', 'capex_proposals', ['account_id', 'status'], unique=False)
    op.create_index('ix_capex_proposals_aop_project', 'capex_proposals', ['aop_project_id'], unique=False)
    op.create_index('ix_capex_proposals_submitted_by', 'capex_proposals', ['submitted_by'], unique=False)

    # Note: capex_approval_rules table removed - not in entities

    # Create approval_thresholds table
    op.create_table('approval_thresholds',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('deleted_by', postgresql.UUID(as_uuid=True), nullable=True),
        # Amount Range
        sa.Column('min_amount', sa.Numeric(precision=15, scale=2), nullable=False),
        sa.Column('max_amount', sa.Numeric(precision=15, scale=2), nullable=True),
        # Approval Configuration
        sa.Column('approval_role', sa.String(length=50), nullable=False),
        sa.Column('approval_level', sa.Integer(), nullable=False),
        sa.Column('approval_title', sa.String(length=100), nullable=False),
        # SLA Configuration
        sa.Column('sla_hours', sa.Integer(), server_default='48', nullable=False),
        # Delegation
        sa.Column('can_delegate', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        # Skip Conditions
        sa.Column('auto_approve_below', sa.Numeric(precision=15, scale=2), nullable=True),
        sa.Column('skip_if_budgeted', sa.Boolean(), server_default=sa.text('false'), nullable=False),
        # Status
        sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        # Notification Template
        sa.Column('notification_template', sa.String(length=50), nullable=True),
        sa.CheckConstraint('min_amount <= max_amount', name='check_valid_range'),
        sa.CheckConstraint('min_amount >= 0', name='check_positive_amounts'),
        sa.CheckConstraint('approval_level > 0 AND approval_level <= 10', name='check_approval_level'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'min_amount', 'max_amount', name='uq_threshold_range'),
        sa.UniqueConstraint('workspace_id', 'approval_level', name='uq_threshold_level')
    )
    op.create_index('ix_threshold_workspace_amount', 'approval_thresholds', ['workspace_id', 'min_amount', 'max_amount'], unique=False)
    op.create_index('ix_threshold_active', 'approval_thresholds', ['is_active'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_threshold_active', table_name='approval_thresholds')
    op.drop_index('ix_threshold_workspace_amount', table_name='approval_thresholds')
    op.drop_table('approval_thresholds')
    
    # capex_approval_rules table was removed
    
    op.drop_index('ix_capex_proposals_submitted_by', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_aop_project', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_account_status', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_version', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_proposal_no', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_parent_version', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_is_current', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_version_status', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_status', table_name='capex_proposals')
    op.drop_index('idx_capex_proposals_account_proposal_no', table_name='capex_proposals')
    op.drop_table('capex_proposals')
    
    op.drop_index('ix_project_year_fiscal', table_name='aop_project_years')
    op.drop_table('aop_project_years')
    
    op.drop_index('ix_aop_project_status', table_name='aop_projects')
    op.drop_index('idx_aop_projects_parent_version', table_name='aop_projects')
    op.drop_index('idx_aop_projects_is_current', table_name='aop_projects')
    op.drop_index('idx_aop_projects_version_status', table_name='aop_projects')
    op.drop_index('idx_aop_projects_workspace_code', table_name='aop_projects')
    op.drop_table('aop_projects')