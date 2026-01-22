"""add_workspace_id_to_capex_attachments

Revision ID: add_workspace_id_to_capex_attachments
Revises: fix_capex_attachments_timezone
Create Date: 2025-08-28 17:45:00.000000

Add workspace_id column to capex_attachments table for proper workspace scoping.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'add_workspace_workspace_id'
down_revision: Union[str, None] = 'fix_capex_attachments_timezone'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add workspace_id column to capex_attachments table"""
    
    # Add workspace_id column
    op.add_column('capex_attachments', sa.Column('workspace_id', sa.UUID(), nullable=True))
    
    # Create index for workspace_id
    op.create_index('ix_capex_attachments_workspace', 'capex_attachments', ['workspace_id'])
    
    # Create foreign key constraint
    op.create_foreign_key(
        'fk_capex_attachments_workspace',
        'capex_attachments', 'workspaces',
        ['workspace_id'], ['id']
    )
    
    # Update existing records to set workspace_id based on the proposal's workspace
    op.execute("""
        UPDATE capex_attachments 
        SET workspace_id = (
            SELECT workspace_id 
            FROM capex_proposals 
            WHERE capex_proposals.id = capex_attachments.proposal_id
        )
        WHERE workspace_id IS NULL
    """)
    
    # Make workspace_id not nullable after populating data
    op.alter_column('capex_attachments', 'workspace_id', nullable=False)


def downgrade() -> None:
    """Remove workspace_id column from capex_attachments table"""
    
    # Drop foreign key constraint
    op.drop_constraint('fk_capex_attachments_workspace', 'capex_attachments', type_='foreignkey')
    
    # Drop index
    op.drop_index('ix_capex_attachments_workspace', 'capex_attachments')
    
    # Drop column
    op.drop_column('capex_attachments', 'workspace_id')
