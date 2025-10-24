"""make workflow_runs.workspace_id nullable

Revision ID: make_workspace_nullable
Revises: f18ba5bdc6d1
Create Date: 2025-10-24 13:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'make_workspace_nullable'
down_revision = 'f18ba5bdc6d1'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """
    Make workspace_id nullable in workflow_runs table.
    This allows workflow runs to be associated with account-level operations
    when no specific workspace is involved.
    """
    
    # Step 1: Drop the unique constraint that includes workspace_id
    # The constraint name is 'uq_workflow_runs_workspace_number'
    op.drop_constraint('uq_workflow_runs_workspace_number', 'workflow_runs', type_='unique')
    
    # Step 2: Drop the foreign key constraint
    op.drop_constraint('fk_workflow_runs_workspace', 'workflow_runs', type_='foreignkey')
    
    # Step 3: Alter the column to be nullable
    op.alter_column('workflow_runs', 'workspace_id',
                    existing_type=postgresql.UUID(),
                    nullable=True)
    
    # Step 4: Recreate the foreign key constraint (now allows NULL)
    op.create_foreign_key(
        'fk_workflow_runs_workspace',
        'workflow_runs', 'workspaces',
        ['workspace_id'], ['id'],
        ondelete='CASCADE'
    )
    
    # Step 5: Recreate the unique constraint allowing NULL values
    # In PostgreSQL, NULL values are considered distinct in unique constraints,
    # so this will allow multiple NULL workspace_id values with the same run_number
    op.create_unique_constraint(
        'uq_workflow_runs_workspace_number',
        'workflow_runs',
        ['workspace_id', 'run_number']
    )
    
    # Step 6: Update the partial index that filters on workspace_id
    # First drop the old index
    op.drop_index('ix_workflow_runs_active', table_name='workflow_runs')
    
    # Recreate it with a WHERE clause that handles NULL workspace_id
    op.create_index(
        'ix_workflow_runs_active',
        'workflow_runs',
        ['workspace_id', 'status'],
        unique=False,
        postgresql_where=sa.text("status IN ('running', 'paused') AND workspace_id IS NOT NULL")
    )


def downgrade() -> None:
    """
    Revert workspace_id back to non-nullable.
    WARNING: This will fail if there are any NULL workspace_id values in the database.
    """
    
    # Step 1: Drop the unique constraint
    op.drop_constraint('uq_workflow_runs_workspace_number', 'workflow_runs', type_='unique')
    
    # Step 2: Drop the foreign key constraint
    op.drop_constraint('fk_workflow_runs_workspace', 'workflow_runs', type_='foreignkey')
    
    # Step 3: Alter the column back to non-nullable
    # This will fail if there are NULL values
    op.alter_column('workflow_runs', 'workspace_id',
                    existing_type=postgresql.UUID(),
                    nullable=False)
    
    # Step 4: Recreate the foreign key constraint
    op.create_foreign_key(
        'fk_workflow_runs_workspace',
        'workflow_runs', 'workspaces',
        ['workspace_id'], ['id'],
        ondelete='CASCADE'
    )
    
    # Step 5: Recreate the unique constraint
    op.create_unique_constraint(
        'uq_workflow_runs_workspace_number',
        'workflow_runs',
        ['workspace_id', 'run_number']
    )
    
    # Step 6: Update the partial index back to original
    op.drop_index('ix_workflow_runs_active', table_name='workflow_runs')
    
    op.create_index(
        'ix_workflow_runs_active',
        'workflow_runs',
        ['workspace_id', 'status'],
        unique=False,
        postgresql_where=sa.text("status IN ('running', 'paused')")
    )

