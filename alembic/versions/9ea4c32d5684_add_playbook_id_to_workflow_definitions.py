"""add_playbook_id_to_workflow_definitions

Revision ID: 9ea4c32d5684
Revises: 771575e33abf
Create Date: 2025-10-26 23:54:53.951351

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9ea4c32d5684'
down_revision: Union[str, None] = '771575e33abf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add playbook_id column to workflow_definitions table
    op.add_column('workflow_definitions', 
        sa.Column('playbook_id', sa.UUID(), nullable=True)
    )
    
    # Add foreign key constraint to playbooks table
    op.create_foreign_key(
        'fk_workflow_definitions_playbook_id',
        'workflow_definitions', 
        'playbooks',
        ['playbook_id'], 
        ['id'],
        ondelete='CASCADE'
    )
    
    # Create index for better query performance
    op.create_index(
        'ix_workflow_definitions_playbook_id',
        'workflow_definitions',
        ['playbook_id']
    )


def downgrade() -> None:
    # Drop index
    op.drop_index('ix_workflow_definitions_playbook_id', table_name='workflow_definitions')
    
    # Drop foreign key constraint
    op.drop_constraint('fk_workflow_definitions_playbook_id', 'workflow_definitions', type_='foreignkey')
    
    # Drop column
    op.drop_column('workflow_definitions', 'playbook_id')
