"""add approval sequence number

Revision ID: 20251016160000
Revises: 20251016140110
Create Date: 2025-10-16 16:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '20251016160000'
down_revision = '20251016140110'
branch_labels = None
depends_on = None


def upgrade():
    # Add sequence_number column
    op.add_column('approval_requests', 
        sa.Column('sequence_number', sa.Integer(), nullable=False, server_default='1'))
    
    # Create index for querying by sequence
    op.create_index('idx_approval_requests_sequence', 'approval_requests', 
        ['workflow_run_id', 'sequence_number'], unique=False)


def downgrade():
    op.drop_index('idx_approval_requests_sequence', table_name='approval_requests')
    op.drop_column('approval_requests', 'sequence_number')

