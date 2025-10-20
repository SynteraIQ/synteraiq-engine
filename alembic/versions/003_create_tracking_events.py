"""Create workflow tracking events table

Revision ID: 003_tracking_events
Revises: 002_entity_snapshot
Create Date: 2025-10-20 00:00:00.000000

This migration creates comprehensive event tracking for workflows:
- workflow_tracking_events table: Complete audit trail of all state changes
- 20+ event types: workflow lifecycle, steps, approvals, SLA events
- Time-series data: Enables analytics and debugging
- Actor tracking: Who did what and when

This is Step 1.3 of the enterprise architecture migration.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '003_tracking_events'
down_revision = '002_entity_snapshot'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Create workflow tracking events table for complete observability.
    This enables comprehensive audit trail and workflow analytics.
    """
    
    # Check if enum type already exists
    connection = op.get_bind()
    result = connection.execute(sa.text("""
        SELECT EXISTS (
            SELECT 1 
            FROM pg_type 
            WHERE typname = 'tracking_event_type'
        );
    """))
    enum_exists = result.scalar()
    
    # Create enum for event types only if it doesn't exist
    if not enum_exists:
        tracking_event_type = postgresql.ENUM(
            'workflow_started', 'workflow_paused', 'workflow_resumed', 
            'workflow_completed', 'workflow_failed', 'workflow_cancelled',
            'step_started', 'step_completed', 'step_failed', 
            'step_skipped', 'step_retried', 'step_timeout',
            'approval_requested', 'approval_approved', 'approval_rejected', 
            'approval_delegated', 'approval_timeout',
            'sla_warning', 'sla_breached',
            'error_occurred', 'retry_attempted',
            name='tracking_event_type',
            create_type=True
        )
        tracking_event_type.create(op.get_bind(), checkfirst=False)
    
    # Check if table already exists
    inspector = sa.inspect(connection)
    if 'workflow_tracking_events' in inspector.get_table_names():
        print("Table workflow_tracking_events already exists, skipping creation")
        return
    
    # Use the enum type - either existing or just created
    # When enum already exists, use it without create_type flag
    event_type_column = postgresql.ENUM(
        'workflow_started', 'workflow_paused', 'workflow_resumed', 
        'workflow_completed', 'workflow_failed', 'workflow_cancelled',
        'step_started', 'step_completed', 'step_failed', 
        'step_skipped', 'step_retried', 'step_timeout',
        'approval_requested', 'approval_approved', 'approval_rejected', 
        'approval_delegated', 'approval_timeout',
        'sla_warning', 'sla_breached',
        'error_occurred', 'retry_attempted',
        name='tracking_event_type',
        create_type=False  # Don't try to create it again
    )
    
    # Create workflow_tracking_events table
    op.create_table(
        'workflow_tracking_events',
        
        # Primary key
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        
        # Workflow reference
        sa.Column('workflow_run_id', postgresql.UUID(as_uuid=True), nullable=False),
        
        # Event details
        sa.Column('event_type', event_type_column, nullable=False),
        sa.Column('timestamp', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('now()')),
        
        # Actor (who triggered this event)
        sa.Column('actor_id', postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column('actor_type', sa.String(50), nullable=True, comment='user, system, or integration'),
        
        # Step context (if event is step-related)
        sa.Column('step_id', sa.String(100), nullable=True),
        sa.Column('step_name', sa.String(200), nullable=True),
        
        # Event data
        sa.Column('previous_state', postgresql.JSONB, nullable=True),
        sa.Column('new_state', postgresql.JSONB, nullable=True),
        sa.Column('metadata', postgresql.JSONB, nullable=False, server_default='{}'),
        
        # Multi-tenancy
        sa.Column('account_id', postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column('workspace_id', postgresql.UUID(as_uuid=True), nullable=False),
        
        # Audit
        sa.Column('created_at', sa.TIMESTAMP(timezone=True), nullable=False, server_default=sa.text('now()')),
        
        # Foreign keys
        sa.ForeignKeyConstraint(['workflow_run_id'], ['workflow_runs.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['actor_id'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['account_id'], ['accounts.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id'], ondelete='CASCADE'),
    )
    
    # Create indexes for performance
    # Index 1: Query events for a specific workflow run (most common query)
    op.create_index(
        'idx_tracking_events_workflow_time',
        'workflow_tracking_events',
        ['workflow_run_id', 'timestamp'],
        postgresql_using='btree',
        postgresql_ops={'timestamp': 'DESC'}
    )
    
    # Index 2: Query events by workspace (for workspace-wide analytics)
    op.create_index(
        'idx_tracking_events_workspace_time',
        'workflow_tracking_events',
        ['workspace_id', 'timestamp'],
        postgresql_using='btree',
        postgresql_ops={'timestamp': 'DESC'}
    )
    
    # Index 3: Query events by type (for specific event analytics)
    op.create_index(
        'idx_tracking_events_type_time',
        'workflow_tracking_events',
        ['event_type', 'timestamp'],
        postgresql_using='btree',
        postgresql_ops={'timestamp': 'DESC'}
    )
    
    # Index 4: Query events by actor (for user activity tracking)
    op.create_index(
        'idx_tracking_events_actor',
        'workflow_tracking_events',
        ['actor_id', 'timestamp'],
        postgresql_where=sa.text('actor_id IS NOT NULL'),
        postgresql_using='btree',
        postgresql_ops={'timestamp': 'DESC'}
    )
    
    # Add table comment
    op.execute("""
        COMMENT ON TABLE workflow_tracking_events IS 
            'Complete audit trail of all workflow state changes - enables debugging, analytics, and compliance';
    """)
    
    # Add column comments
    op.execute("""
        COMMENT ON COLUMN workflow_tracking_events.event_type IS 
            'Type of event that occurred (workflow lifecycle, step events, approvals, SLA events)';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_tracking_events.actor_type IS 
            'Type of actor: user (human), system (automated), integration (external system)';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_tracking_events.previous_state IS 
            'State before the event occurred (for state transitions)';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_tracking_events.new_state IS 
            'State after the event occurred (for state transitions)';
    """)
    
    op.execute("""
        COMMENT ON COLUMN workflow_tracking_events.metadata IS 
            'Additional event-specific data (duration_ms, error details, approval comments, etc.)';
    """)


def downgrade() -> None:
    """
    Rollback: Remove workflow tracking events table.
    This will restore the database to Step 1.2 state.
    """
    
    # Drop indexes
    op.drop_index('idx_tracking_events_actor', table_name='workflow_tracking_events')
    op.drop_index('idx_tracking_events_type_time', table_name='workflow_tracking_events')
    op.drop_index('idx_tracking_events_workspace_time', table_name='workflow_tracking_events')
    op.drop_index('idx_tracking_events_workflow_time', table_name='workflow_tracking_events')
    
    # Drop table
    op.drop_table('workflow_tracking_events')
    
    # Drop enum type
    tracking_event_type = postgresql.ENUM(name='tracking_event_type')
    tracking_event_type.drop(op.get_bind(), checkfirst=True)

