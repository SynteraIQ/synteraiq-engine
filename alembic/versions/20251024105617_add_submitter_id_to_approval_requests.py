"""add_submitter_id_to_approval_requests

Revision ID: 20251024105617
Revises: 
Create Date: 2025-10-24 10:56:17.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '20251024105617'
down_revision = '49075fa5c569'
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add submitter_id column to approval_requests table."""
    
    # Add submitter_id column (nullable initially for backwards compatibility)
    op.add_column(
        'approval_requests',
        sa.Column(
            'submitter_id',
            postgresql.UUID(as_uuid=True),
            nullable=True,
            comment='User who submitted the workflow (workflow_run.started_by)'
        )
    )
    
    # Add foreign key constraint to users table
    op.create_foreign_key(
        'fk_approval_requests_submitter_id',
        'approval_requests',
        'users',
        ['submitter_id'],
        ['id'],
        ondelete='SET NULL'
    )
    
    # Create index for efficient queries by submitter
    op.create_index(
        'ix_approval_requests_submitter_id',
        'approval_requests',
        ['submitter_id']
    )
    
    # Backfill existing records: populate submitter_id from workflow_runs.started_by
    op.execute("""
        UPDATE approval_requests ar
        SET submitter_id = wr.started_by
        FROM workflow_runs wr
        WHERE ar.workflow_run_id = wr.id
        AND ar.submitter_id IS NULL
    """)


def downgrade() -> None:
    """Remove submitter_id column from approval_requests table."""
    
    # Drop index
    op.drop_index('ix_approval_requests_submitter_id', table_name='approval_requests')
    
    # Drop foreign key
    op.drop_constraint('fk_approval_requests_submitter_id', 'approval_requests', type_='foreignkey')
    
    # Drop column
    op.drop_column('approval_requests', 'submitter_id')

