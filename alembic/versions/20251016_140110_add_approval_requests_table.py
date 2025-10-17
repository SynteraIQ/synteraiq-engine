"""add_approval_requests_table

Revision ID: 20251016140110
Revises: visual_workflow_001
Create Date: 2025-10-16 14:01:10.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '20251016140110'
down_revision = 'visual_workflow_001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create approval_requests table."""
    op.create_table(
        'approval_requests',
        sa.Column('id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workflow_run_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('step_id', sa.String(length=255), nullable=False),
        sa.Column('status', sa.String(length=50), nullable=False, server_default='pending'),
        sa.Column('priority', sa.String(length=50), nullable=False, server_default='normal'),
        sa.Column('assigned_to', postgresql.ARRAY(sa.String()), nullable=False),
        sa.Column('decided_by', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision', sa.String(length=50), nullable=True),
        sa.Column('comment', sa.Text(), nullable=True),
        sa.Column('title', sa.String(length=500), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('timeout_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('additional_metadata', postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default='{}'),
        sa.Column('entity_type', sa.String(length=100), nullable=True),
        sa.Column('entity_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('account_id', sa.String(length=255), nullable=False),
        sa.Column('workspace_id', sa.String(length=255), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    
    # Create indexes for common queries
    op.create_index('ix_approval_requests_workflow_run_id', 'approval_requests', ['workflow_run_id'])
    op.create_index('ix_approval_requests_step_id', 'approval_requests', ['step_id'])
    op.create_index('ix_approval_requests_status', 'approval_requests', ['status'])
    op.create_index('ix_approval_requests_decided_by', 'approval_requests', ['decided_by'])
    op.create_index('ix_approval_requests_decided_at', 'approval_requests', ['decided_at'])
    op.create_index('ix_approval_requests_timeout_at', 'approval_requests', ['timeout_at'])
    op.create_index('ix_approval_requests_workspace_id', 'approval_requests', ['workspace_id'])
    op.create_index('ix_approval_requests_account_id', 'approval_requests', ['account_id'])
    
    # Composite index for pending approvals lookup
    op.create_index(
        'ix_approval_requests_workspace_status',
        'approval_requests',
        ['workspace_id', 'status']
    )


def downgrade() -> None:
    """Drop approval_requests table."""
    op.drop_index('ix_approval_requests_workspace_status', table_name='approval_requests')
    op.drop_index('ix_approval_requests_account_id', table_name='approval_requests')
    op.drop_index('ix_approval_requests_workspace_id', table_name='approval_requests')
    op.drop_index('ix_approval_requests_timeout_at', table_name='approval_requests')
    op.drop_index('ix_approval_requests_decided_at', table_name='approval_requests')
    op.drop_index('ix_approval_requests_decided_by', table_name='approval_requests')
    op.drop_index('ix_approval_requests_status', table_name='approval_requests')
    op.drop_index('ix_approval_requests_step_id', table_name='approval_requests')
    op.drop_index('ix_approval_requests_workflow_run_id', table_name='approval_requests')
    op.drop_table('approval_requests')

