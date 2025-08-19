"""003_capex_entities - AOP Projects, CapEx Proposals, Approval Thresholds

Revision ID: 38712229ca10
Revises: ed86b3328b74
Create Date: 2025-08-18 20:56:42.636105

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '38712229ca10'
down_revision: Union[str, None] = 'ed86b3328b74'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create approval_thresholds table
    op.create_table('approval_thresholds',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('min_amount', sa.DECIMAL(15, 2), nullable=False),
        sa.Column('max_amount', sa.DECIMAL(15, 2), nullable=True),
        sa.Column('approval_role', sa.String(50), nullable=False),
        sa.Column('approval_level', sa.Integer(), nullable=False),
        sa.Column('approval_title', sa.String(100), nullable=False),
        sa.Column('sla_hours', sa.Integer(), nullable=False, default=48),
        sa.Column('can_delegate', sa.Boolean(), nullable=False, default=True),
        sa.Column('auto_approve_below', sa.DECIMAL(15, 2), nullable=True),
        sa.Column('skip_if_budgeted', sa.Boolean(), nullable=False, default=False),
        sa.Column('is_active', sa.Boolean(), nullable=False, default=True),
        sa.Column('notification_template', sa.String(50), nullable=True),
        sa.CheckConstraint('min_amount <= max_amount', name='check_valid_range'),
        sa.CheckConstraint('min_amount >= 0', name='check_positive_amounts'),
        sa.CheckConstraint('approval_level > 0 AND approval_level <= 10', name='check_approval_level'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('workspace_id', 'min_amount', 'max_amount', name='uq_threshold_range'),
        sa.UniqueConstraint('workspace_id', 'approval_level', name='uq_threshold_level'),
        sa.Index('ix_threshold_workspace_amount', 'workspace_id', 'min_amount', 'max_amount'),
        sa.Index('ix_threshold_active', 'is_active')
    )

    # Create aop_projects table
    op.create_table('aop_projects',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('department', sa.String(100), nullable=False),
        sa.Column('department_id', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('project_no', sa.String(50), nullable=False),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('type', sa.String(100), nullable=False, default=''),
        sa.Column('nature', sa.String(100), nullable=False, default=''),
        sa.Column('priority', sa.String(50), nullable=False, default='medium'),
        sa.Column('category', sa.String(100), nullable=True),
        sa.Column('io_wbs_issued', sa.Boolean(), nullable=False, default=False),
        sa.Column('wbs_number', sa.String(100), nullable=True),
        sa.Column('covered_in_mytp', sa.Boolean(), nullable=False, default=False),
        sa.Column('status', sa.String(100), nullable=False, default='draft'),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['department_id'], ['departments.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('account_id', 'workspace_id', 'project_no', name='uq_aop_project_tenant_workspace_no'),
        sa.Index('ix_aop_project_status', 'status'),
        sa.Index('ix_aop_projects_account_workspace', 'account_id', 'workspace_id'),
        sa.Index('ix_aop_projects_project_no', 'project_no')
    )

    # Create aop_project_years table
    op.create_table('aop_project_years',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('project_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('fiscal_year', sa.Integer(), nullable=False),
        sa.Column('currency', sa.String(3), nullable=False, default='USD'),
        sa.Column('exchange_rate', sa.DECIMAL(10, 6), nullable=False, default=1.0),
        sa.Column('amount_in_currency', sa.DECIMAL(15, 2), nullable=True),
        sa.Column('amount_in_base', sa.DECIMAL(15, 2), nullable=True),
        sa.Column('planned', sa.DECIMAL(15, 2), nullable=False, default=0),
        sa.Column('actuals_till_date', sa.DECIMAL(15, 2), nullable=False, default=0),
        sa.Column('estimate', sa.DECIMAL(15, 2), nullable=False, default=0),
        sa.Column('likely', sa.DECIMAL(15, 2), nullable=False, default=0),
        sa.Column('approved', sa.DECIMAL(15, 2), nullable=False, default=0),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['project_id'], ['aop_projects.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('project_id', 'fiscal_year', name='uq_project_year'),
        sa.Index('ix_project_year_fiscal', 'fiscal_year')
    )

    # Create capex_proposals table
    op.create_table('capex_proposals',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('proposal_no', sa.String(50), nullable=False),
        sa.Column('category', sa.String(50), nullable=False, default='budgeted'),
        sa.Column('aop_project_id', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('name', sa.String(255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        sa.Column('payback_roi', sa.Text(), nullable=True),
        sa.Column('instructions', sa.Text(), nullable=True),
        sa.Column('status', sa.String(50), nullable=False, default='DRAFT'),
        sa.Column('submitted_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('currency', sa.String(3), nullable=False, default='USD'),
        sa.Column('budget_requested', sa.DECIMAL(15, 2), nullable=False),
        sa.Column('exchange_rate', sa.DECIMAL(10, 6), nullable=False, default=1.0),
        sa.Column('budget_base', sa.DECIMAL(15, 2), nullable=False),
        sa.Column('cost_breakdown', sa.JSON(), nullable=False, default={}),
        sa.Column('approved_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('approved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('approval_notes', sa.Text(), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        sa.Column('priority', sa.String(20), nullable=False, default='medium'),
        sa.Column('expected_completion_date', sa.DateTime(timezone=True), nullable=True),
        sa.Column('vendor_details', sa.JSON(), nullable=False, default={}),
        sa.Column('workflow_definition_id', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('workflow_instance_id', sa.String(100), nullable=True),
        sa.Column('workflow_state', sa.JSON(), nullable=False, default={}),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['aop_project_id'], ['aop_projects.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workflow_definition_id'], ['workflow_definitions.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_capex_proposals_account_status', 'account_id', 'status'),
        sa.Index('ix_capex_proposals_aop_project', 'aop_project_id'),
        sa.Index('ix_capex_proposals_proposal_no', 'proposal_no'),
        sa.Index('ix_capex_proposals_submitted_by', 'submitted_by')
    )

    # Create capex_attachments table
    op.create_table('capex_attachments',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('proposal_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('original_filename', sa.String(255), nullable=False),
        sa.Column('file_path', sa.String(500), nullable=True),
        sa.Column('file_size', sa.BigInteger(), nullable=False),
        sa.Column('content_type', sa.String(100), nullable=False),
        sa.Column('attachment_type', sa.String(50), nullable=False, default='DOCUMENT'),
        sa.Column('status', sa.String(20), nullable=False, default='ACTIVE'),
        sa.Column('uploaded_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('checksum', sa.String(64), nullable=True),
        sa.Column('metadata_json', sa.JSON(), nullable=False, default={}),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['proposal_id'], ['capex_proposals.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_capex_attachments_proposal', 'proposal_id'),
        sa.Index('ix_capex_attachments_type', 'attachment_type'),
        sa.Index('ix_capex_attachments_status', 'status')
    )

    # Create aop_upload_history table
    op.create_table('aop_upload_history',
        sa.Column('id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('created_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('updated_by', sa.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('filename', sa.String(255), nullable=False),
        sa.Column('original_filename', sa.String(255), nullable=False),
        sa.Column('file_type', sa.String(50), nullable=False, default='CSV'),
        sa.Column('file_size', sa.BigInteger(), nullable=False),
        sa.Column('uploaded_by', sa.UUID(as_uuid=True), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('status', sa.String(20), nullable=False, default='PROCESSING'),
        sa.Column('projects_created', sa.Integer(), nullable=False, default=0),
        sa.Column('projects_updated', sa.Integer(), nullable=False, default=0),
        sa.Column('projects_skipped', sa.Integer(), nullable=False, default=0),
        sa.Column('error_details', sa.JSON(), nullable=False, default=[]),
        sa.Column('processing_notes', sa.Text(), nullable=True),
        sa.Column('processed_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id']),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.Index('ix_aop_upload_history_account_workspace', 'account_id', 'workspace_id'),
        sa.Index('ix_aop_upload_history_status', 'status'),
        sa.Index('ix_aop_upload_history_uploaded_at', 'uploaded_at')
    )


def downgrade() -> None:
    op.drop_table('aop_upload_history')
    op.drop_table('capex_attachments')
    op.drop_table('capex_proposals')
    op.drop_table('aop_project_years')
    op.drop_table('aop_projects')
    op.drop_table('approval_thresholds')
