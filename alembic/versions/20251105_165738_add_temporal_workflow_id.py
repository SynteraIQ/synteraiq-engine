"""add temporal_workflow_id to workflow_runs

Revision ID: add_temporal_workflow_id
Revises: 
Create Date: 2025-11-05 16:50:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_temporal_workflow_id'
down_revision = None  # Update this to point to the latest migration
branch_labels = None
depends_on = None


def upgrade():
    # Add temporal_workflow_id column
    op.add_column(
        'workflow_runs',
        sa.Column(
            'temporal_workflow_id',
            sa.String(255),
            nullable=True,
            comment='Temporal workflow ID (for signal routing) - format: {entity_type}-{entity_number}-{workflow_run_id}'
        )
    )
    
    # Create index for faster lookups
    op.create_index(
        'ix_workflow_runs_temporal_id',
        'workflow_runs',
        ['temporal_workflow_id'],
        unique=False
    )


def downgrade():
    # Drop index
    op.drop_index('ix_workflow_runs_temporal_id', table_name='workflow_runs')
    
    # Drop column
    op.drop_column('workflow_runs', 'temporal_workflow_id')
