"""Add CapEx proposal and attachment entities

Revision ID: 272a1ddf6e8d
Revises: b183dc170ec5
Create Date: 2025-08-06 17:12:40.873588

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '272a1ddf6e8d'
down_revision: Union[str, None] = 'b183dc170ec5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Create ENUMs for CapEx entities (with existence check)
    connection = op.get_bind()
    
    # Check and create proposalcategory
    result = connection.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'proposalcategory')"
    ))
    if not result.scalar():
        op.execute("CREATE TYPE proposalcategory AS ENUM ('BUDGETED', 'UNBUDGETED')")
    
    # Check and create proposalstatus
    result = connection.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'proposalstatus')"
    ))
    if not result.scalar():
        op.execute("CREATE TYPE proposalstatus AS ENUM ('DRAFT', 'SUBMITTED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'ON_HOLD', 'CANCELLED')")
    
    # Check and create attachmenttype
    result = connection.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'attachmenttype')"
    ))
    if not result.scalar():
        op.execute("CREATE TYPE attachmenttype AS ENUM ('SOW', 'ESTIMATE', 'SUPPORTING', 'OTHER')")
    
    # Create capex_proposals table
    op.create_table('capex_proposals',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('account_id', sa.UUID(), nullable=False),
        sa.Column('proposal_no', sa.String(length=50), nullable=False),
        
        # Basic Information
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('justification', sa.Text(), nullable=True),
        sa.Column('payback_roi', sa.Text(), nullable=True),
        
        # Category and linking
        sa.Column('category', postgresql.ENUM('BUDGETED', 'UNBUDGETED', name='proposalcategory', create_type=False), nullable=False),
        sa.Column('aop_project_id', sa.UUID(), nullable=True),
        
        # Department
        sa.Column('department_id', sa.UUID(), nullable=True),
        
        # Status and workflow
        sa.Column('status', postgresql.ENUM('DRAFT', 'SUBMITTED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'ON_HOLD', 'CANCELLED', name='proposalstatus', create_type=False), nullable=False),
        sa.Column('submitted_by', sa.UUID(), nullable=True),
        sa.Column('submitted_at', sa.TIMESTAMP(timezone=True), nullable=True),
        
        # Multi-Currency Budget Fields
        sa.Column('budget_requested_currency', sa.String(length=3), nullable=False, server_default='USD'),
        sa.Column('exchange_rate', sa.DECIMAL(precision=10, scale=6), nullable=False, server_default='1.0'),
        sa.Column('budget_requested_in_currency', sa.DECIMAL(precision=15, scale=2), nullable=False),
        sa.Column('budget_requested_in_base', sa.DECIMAL(precision=15, scale=2), nullable=False),
        
        # Cost Breakdown (JSON)
        sa.Column('cost_breakdown', sa.JSON(), nullable=False, server_default='{}'),
        sa.Column('total_capex', sa.DECIMAL(precision=15, scale=2), nullable=False, server_default='0'),
        sa.Column('total_opex', sa.DECIMAL(precision=15, scale=2), nullable=False, server_default='0'),
        sa.Column('total_cost', sa.DECIMAL(precision=15, scale=2), nullable=False, server_default='0'),
        
        # Approval
        sa.Column('approved_by', sa.UUID(), nullable=True),
        sa.Column('approved_at', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('approval_notes', sa.Text(), nullable=True),
        sa.Column('rejection_reason', sa.Text(), nullable=True),
        
        # Additional fields
        sa.Column('priority', sa.String(length=20), nullable=False, server_default='medium'),
        sa.Column('expected_completion_date', sa.TIMESTAMP(timezone=True), nullable=True),
        sa.Column('vendor_details', sa.JSON(), nullable=False, server_default='{}'),
        
        # Workflow
        sa.Column('workflow_instance_id', sa.String(length=100), nullable=True),
        sa.Column('workflow_state', sa.JSON(), nullable=False, server_default='{}'),
        
        # Timestamps
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('deleted_at', sa.TIMESTAMP(timezone=True), nullable=True),
        
        # Constraints
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ),
        sa.ForeignKeyConstraint(['aop_project_id'], ['aop_projects.id'], ),
        sa.ForeignKeyConstraint(['department_id'], ['workspaces.id'], ),
        sa.ForeignKeyConstraint(['submitted_by'], ['users.id'], ),
        sa.ForeignKeyConstraint(['approved_by'], ['users.id'], ),
        sa.UniqueConstraint('account_id', 'proposal_no', name='uq_capex_proposal_no')
    )
    
    # Create indexes for capex_proposals
    op.create_index('ix_capex_proposals_account_id', 'capex_proposals', ['account_id'])
    op.create_index('ix_capex_proposals_status', 'capex_proposals', ['status'])
    op.create_index('ix_capex_proposals_category', 'capex_proposals', ['category'])
    op.create_index('ix_capex_proposals_aop_project_id', 'capex_proposals', ['aop_project_id'])
    op.create_index('ix_capex_proposals_department_id', 'capex_proposals', ['department_id'])
    op.create_index('ix_capex_proposals_submitted_at', 'capex_proposals', ['submitted_at'])
    
    # Create capex_proposal_attachments table
    op.create_table('capex_proposal_attachments',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('proposal_id', sa.UUID(), nullable=False),
        
        # File information
        sa.Column('file_name', sa.String(length=255), nullable=False),
        sa.Column('file_type', postgresql.ENUM('SOW', 'ESTIMATE', 'SUPPORTING', 'OTHER', name='attachmenttype', create_type=False), nullable=False),
        sa.Column('file_size', sa.BigInteger(), nullable=False),
        sa.Column('mime_type', sa.String(length=100), nullable=False),
        sa.Column('file_path', sa.String(length=500), nullable=False),
        
        # Metadata
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('is_primary', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('is_confidential', sa.Boolean(), nullable=False, server_default='false'),
        sa.Column('version', sa.Integer(), nullable=False, server_default='1'),
        
        # Security
        sa.Column('checksum', sa.String(length=64), nullable=True),
        sa.Column('scan_status', sa.String(length=20), nullable=False, server_default='pending'),
        sa.Column('scan_result', sa.Text(), nullable=True),
        
        # Upload information
        sa.Column('uploaded_by', sa.UUID(), nullable=False),
        sa.Column('uploaded_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('NOW()')),
        
        # Storage
        sa.Column('storage_provider', sa.String(length=50), nullable=False, server_default='local'),
        sa.Column('storage_metadata', sa.JSON(), nullable=False, server_default='{}'),
        
        # Timestamps
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('updated_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('NOW()')),
        sa.Column('deleted_at', sa.TIMESTAMP(timezone=True), nullable=True),
        
        # Constraints
        sa.PrimaryKeyConstraint('id'),
        sa.ForeignKeyConstraint(['proposal_id'], ['capex_proposals.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], )
    )
    
    # Create indexes for capex_proposal_attachments
    op.create_index('ix_capex_attachments_proposal_id', 'capex_proposal_attachments', ['proposal_id'])
    op.create_index('ix_capex_attachments_file_type', 'capex_proposal_attachments', ['file_type'])
    op.create_index('ix_capex_attachments_uploaded_at', 'capex_proposal_attachments', ['uploaded_at'])
    
    # Add relationship column to aop_project_years table for CapEx proposals
    op.add_column('aop_project_years', 
        sa.Column('capex_proposal_id', sa.UUID(), nullable=True)
    )
    op.create_foreign_key(
        'fk_aop_year_capex_proposal',
        'aop_project_years', 
        'capex_proposals',
        ['capex_proposal_id'], 
        ['id']
    )


def downgrade() -> None:
    # Drop foreign key and column from aop_project_years
    op.drop_constraint('fk_aop_year_capex_proposal', 'aop_project_years', type_='foreignkey')
    op.drop_column('aop_project_years', 'capex_proposal_id')
    
    # Drop indexes for attachments
    op.drop_index('ix_capex_attachments_uploaded_at', table_name='capex_proposal_attachments')
    op.drop_index('ix_capex_attachments_file_type', table_name='capex_proposal_attachments')
    op.drop_index('ix_capex_attachments_proposal_id', table_name='capex_proposal_attachments')
    
    # Drop attachments table
    op.drop_table('capex_proposal_attachments')
    
    # Drop indexes for proposals
    op.drop_index('ix_capex_proposals_submitted_at', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_department_id', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_aop_project_id', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_category', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_status', table_name='capex_proposals')
    op.drop_index('ix_capex_proposals_account_id', table_name='capex_proposals')
    
    # Drop proposals table
    op.drop_table('capex_proposals')
    
    # Drop ENUMs
    op.execute("DROP TYPE IF EXISTS attachmenttype")
    op.execute("DROP TYPE IF EXISTS proposalstatus")
    op.execute("DROP TYPE IF EXISTS proposalcategory")