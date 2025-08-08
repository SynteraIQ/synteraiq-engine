"""Add approval and workflow execution tables

Revision ID: add_approval_tables
Revises: 
Create Date: 2024-01-08
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = 'add_approval_tables'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    """Create approval and workflow execution tables."""
    
    # Create approval status enum
    op.execute("CREATE TYPE approvalstatus AS ENUM ('pending', 'approved', 'rejected', 'timeout', 'escalated', 'cancelled')")
    
    # Create workflow_approval_requests table
    op.create_table(
        'workflow_approval_requests',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('workflow_run_id', sa.String(255), nullable=False),
        sa.Column('step_id', sa.String(255), nullable=False),
        sa.Column('approver', sa.String(255), nullable=False),
        sa.Column('approver_role', sa.String(100), nullable=True),
        sa.Column('amount', sa.Float, nullable=True),
        sa.Column('currency', sa.String(3), nullable=True, server_default='INR'),
        sa.Column('status', postgresql.ENUM('pending', 'approved', 'rejected', 'timeout', 'escalated', 'cancelled', name='approvalstatus'), nullable=False, server_default='pending'),
        sa.Column('decision', sa.Boolean, nullable=True),
        sa.Column('decision_by', sa.String(255), nullable=True),
        sa.Column('decision_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('decision_comment', sa.String(1000), nullable=True),
        sa.Column('timeout_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('escalation_path', sa.JSON, nullable=True),
        sa.Column('escalation_level', sa.Integer, nullable=True, server_default='0'),
        sa.Column('context', sa.JSON, nullable=False, server_default='{}'),
        sa.Column('metadata', sa.JSON, nullable=True, server_default='{}'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_polled_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('poll_count', sa.Integer, nullable=True, server_default='0')
    )
    
    # Create indexes for approval table
    op.create_index('idx_pending_approvals', 'workflow_approval_requests', ['status', 'timeout_at'])
    op.create_index('idx_workflow_approvals', 'workflow_approval_requests', ['workflow_run_id', 'status'])
    op.create_index('idx_approver_pending', 'workflow_approval_requests', ['approver', 'status', 'created_at'])
    op.create_index('idx_polling', 'workflow_approval_requests', ['status', 'last_polled_at'])
    
    # Create workflow_executions table
    op.create_table(
        'workflow_executions',
        sa.Column('id', sa.String(255), primary_key=True),
        sa.Column('workflow_name', sa.String(255), nullable=False),
        sa.Column('workflow_definition', sa.JSON, nullable=True),
        sa.Column('state', sa.String(50), nullable=False),
        sa.Column('context', sa.JSON, nullable=False, server_default='{}'),
        sa.Column('pending_steps', sa.JSON, nullable=True, server_default='[]'),
        sa.Column('pending_approval_ids', sa.JSON, nullable=True, server_default='[]'),
        sa.Column('resume_from_step', sa.String(255), nullable=True),
        sa.Column('resume_from_group', sa.Integer, nullable=True),
        sa.Column('started_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('paused_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('resumed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('last_updated', sa.DateTime(timezone=True), nullable=True, server_default=sa.func.now())
    )
    
    # Create indexes for execution table
    op.create_index('idx_execution_state', 'workflow_executions', ['state', 'last_updated'])
    op.create_index('idx_paused_executions', 'workflow_executions', ['state', 'paused_at'])


def downgrade():
    """Drop approval and workflow execution tables."""
    op.drop_index('idx_paused_executions', 'workflow_executions')
    op.drop_index('idx_execution_state', 'workflow_executions')
    op.drop_table('workflow_executions')
    
    op.drop_index('idx_polling', 'workflow_approval_requests')
    op.drop_index('idx_approver_pending', 'workflow_approval_requests')
    op.drop_index('idx_workflow_approvals', 'workflow_approval_requests')
    op.drop_index('idx_pending_approvals', 'workflow_approval_requests')
    op.drop_table('workflow_approval_requests')
    
    op.execute("DROP TYPE approvalstatus")