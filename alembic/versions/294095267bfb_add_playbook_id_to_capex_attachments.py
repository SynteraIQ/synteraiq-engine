"""add_playbook_id_to_capex_attachments

Revision ID: 294095267bfb
Revises: 9ea4c32d5684
Create Date: 2025-10-27 00:59:30.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '294095267bfb'
down_revision: Union[str, None] = '9ea4c32d5684'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add playbook_id column to capex_attachments table
    op.add_column('capex_attachments', 
        sa.Column('playbook_id', sa.UUID(), nullable=True)
    )
    
    # Add foreign key constraint to playbooks table
    op.create_foreign_key(
        'fk_capex_attachments_playbook_id',
        'capex_attachments', 
        'playbooks',
        ['playbook_id'], 
        ['id'],
        ondelete='CASCADE'
    )
    
    # Create index for better query performance
    op.create_index(
        'ix_capex_attachments_playbook_id',
        'capex_attachments',
        ['playbook_id']
    )


def downgrade() -> None:
    # Drop index
    op.drop_index('ix_capex_attachments_playbook_id', table_name='capex_attachments')
    
    # Drop foreign key constraint
    op.drop_constraint('fk_capex_attachments_playbook_id', 'capex_attachments', type_='foreignkey')
    
    # Drop column
    op.drop_column('capex_attachments', 'playbook_id')
