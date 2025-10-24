"""make workflow_tracking_events.workspace_id nullable

Revision ID: make_tracking_workspace_nullable
Revises: make_workspace_nullable
Create Date: 2025-10-24 13:35:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'make_tracking_workspace_nullable'
down_revision = 'make_workspace_nullable'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Make workspace_id nullable in workflow_tracking_events table.
    This allows tracking events for account-level workflow runs.
    """
    
    # Step 1: Find and drop the foreign key constraint
    # Query to find the actual constraint name
    conn = op.get_bind()
    result = conn.execute(sa.text("""
        SELECT conname 
        FROM pg_constraint 
        WHERE conrelid = 'workflow_tracking_events'::regclass 
        AND contype = 'f' 
        AND confrelid = 'workspaces'::regclass
    """))
    constraint_name = result.scalar()
    
    if constraint_name:
        op.drop_constraint(constraint_name, 'workflow_tracking_events', type_='foreignkey')
    
    # Step 2: Alter the column to be nullable
    op.alter_column('workflow_tracking_events', 'workspace_id',
                    existing_type=postgresql.UUID(),
                    nullable=True)
    
    # Step 3: Recreate the foreign key constraint (now allows NULL)
    op.create_foreign_key(
        'fk_workflow_tracking_events_workspaces',
        'workflow_tracking_events', 'workspaces',
        ['workspace_id'], ['id'],
        ondelete='CASCADE'
    )
    
    # Step 4: Update the workspace index to handle NULL values
    # Check if index exists before dropping
    inspector = sa.inspect(conn)
    indexes = [idx['name'] for idx in inspector.get_indexes('workflow_tracking_events')]
    
    if 'idx_tracking_events_workspace_time' in indexes:
        op.drop_index('idx_tracking_events_workspace_time', table_name='workflow_tracking_events')
    
    # Recreate it with a WHERE clause that handles NULL workspace_id
    op.create_index(
        'idx_tracking_events_workspace_time',
        'workflow_tracking_events',
        ['workspace_id', 'timestamp'],
        unique=False,
        postgresql_where=sa.text("workspace_id IS NOT NULL")
    )


def downgrade() -> None:
    """
    Revert workspace_id back to non-nullable.
    WARNING: This will fail if there are any NULL workspace_id values in the database.
    """
    
    # Step 1: Drop the foreign key constraint
    op.drop_constraint('fk_workflow_tracking_events_workspaces', 'workflow_tracking_events', type_='foreignkey')
    
    # Step 2: Alter the column back to non-nullable
    # This will fail if there are NULL values
    op.alter_column('workflow_tracking_events', 'workspace_id',
                    existing_type=postgresql.UUID(),
                    nullable=False)
    
    # Step 3: Recreate the foreign key constraint
    op.create_foreign_key(
        'workflow_tracking_events_workspace_id_fkey',
        'workflow_tracking_events', 'workspaces',
        ['workspace_id'], ['id'],
        ondelete='CASCADE'
    )
    
    # Step 4: Update the workspace index back to original
    op.drop_index('idx_tracking_events_workspace_time', table_name='workflow_tracking_events')
    
    op.create_index(
        'idx_tracking_events_workspace_time',
        'workflow_tracking_events',
        ['workspace_id', 'timestamp'],
        unique=False
    )

