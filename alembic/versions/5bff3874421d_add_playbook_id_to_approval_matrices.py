"""add_playbook_id_to_approval_matrices

Revision ID: 5bff3874421d
Revises: 294095267bfb
Create Date: 2025-10-27 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5bff3874421d'
down_revision: Union[str, None] = '294095267bfb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add playbook_id column to approval_matrices table
    op.add_column('approval_matrices', 
        sa.Column('playbook_id', sa.UUID(), nullable=True)
    )
    
    # Add foreign key constraint to playbooks table
    op.create_foreign_key(
        'fk_approval_matrices_playbook_id',
        'approval_matrices', 
        'playbooks',
        ['playbook_id'], 
        ['id'],
        ondelete='CASCADE'
    )
    
    # Create index for better query performance
    op.create_index(
        'ix_approval_matrices_playbook_id',
        'approval_matrices',
        ['playbook_id']
    )


def downgrade() -> None:
    # Drop index
    op.drop_index('ix_approval_matrices_playbook_id', table_name='approval_matrices')
    
    # Drop foreign key constraint
    op.drop_constraint('fk_approval_matrices_playbook_id', 'approval_matrices', type_='foreignkey')
    
    # Drop column
    op.drop_column('approval_matrices', 'playbook_id')
