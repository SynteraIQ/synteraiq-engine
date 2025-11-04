"""Add foreign key constraints for workflow integrity

Revision ID: 20251104_add_workflow_fks
Revises: fix_capex_attachments_timezone
Create Date: 2025-11-04

Critical Fix #4: Add Foreign Key Constraints

Adds foreign key constraints to prevent orphaned records:
1. capex_proposals.workflow_run_id → workflow_runs.id (ON DELETE SET NULL)
2. workflow_runs.workflow_definition_id → workflow_definitions.id (ON DELETE RESTRICT)

Also adds lock_timeout column to capex_proposals for auto-recovery.

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '20251104_add_workflow_fks'
down_revision = 'fix_capex_attachments_timezone'
branch_labels = None
depends_on = None


def upgrade():
    """Add foreign key constraints and lock_timeout column."""
    
    # Add lock_timeout column to capex_proposals (for auto-recovery)
    op.add_column('capex_proposals', 
        sa.Column('lock_timeout', sa.DateTime(), nullable=True)
    )
    
    # Add foreign key: capex_proposals.workflow_run_id → workflow_runs.id
    # ON DELETE SET NULL: If workflow run is deleted, set proposal's FK to NULL
    # This allows manual cleanup while preserving proposal
    op.create_foreign_key(
        'fk_capex_proposals_workflow_run',  # Constraint name
        'capex_proposals',  # Source table
        'workflow_runs',  # Target table
        ['workflow_run_id'],  # Source column
        ['id'],  # Target column
        ondelete='SET NULL'  # If workflow_run deleted, set FK to NULL
    )
    
    # Add foreign key: workflow_runs.workflow_definition_id → workflow_definitions.id
    # ON DELETE RESTRICT: Prevent deletion of workflow definitions that have runs
    # This protects historical workflow data
    op.create_foreign_key(
        'fk_workflow_runs_definition',  # Constraint name
        'workflow_runs',  # Source table
        'workflow_definitions',  # Target table
        ['workflow_definition_id'],  # Source column
        ['id'],  # Target column
        ondelete='RESTRICT'  # Prevent deletion if runs exist
    )
    
    # Add index on workflow_run_id for query performance
    op.create_index(
        'idx_capex_proposals_workflow_run_id',
        'capex_proposals',
        ['workflow_run_id'],
        unique=False
    )


def downgrade():
    """Remove foreign key constraints and lock_timeout column."""
    
    # Drop index
    op.drop_index('idx_capex_proposals_workflow_run_id', table_name='capex_proposals')
    
    # Drop foreign keys
    op.drop_constraint('fk_workflow_runs_definition', 'workflow_runs', type_='foreignkey')
    op.drop_constraint('fk_capex_proposals_workflow_run', 'capex_proposals', type_='foreignkey')
    
    # Drop lock_timeout column
    op.drop_column('capex_proposals', 'lock_timeout')

