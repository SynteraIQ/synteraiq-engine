"""Add workspace hierarchy fields

Revision ID: 96dea54e0426
Revises: 008_chat_session_management
Create Date: 2025-10-17 16:27:59.819620

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '96dea54e0426'
down_revision: Union[str, None] = '008_chat_session_management'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add hierarchy fields to workspaces table
    op.add_column('workspaces', sa.Column('parent_id', sa.UUID(), nullable=True))
    op.add_column('workspaces', sa.Column('manager_id', sa.UUID(), nullable=True))
    op.add_column('workspaces', sa.Column('annual_budget', sa.Numeric(precision=15, scale=2), nullable=True))

    # Add foreign key constraints
    op.create_foreign_key(
        'fk_workspaces_parent_id', 'workspaces', 'workspaces',
        ['parent_id'], ['id'], ondelete='SET NULL'
    )
    op.create_foreign_key(
        'fk_workspaces_manager_id', 'workspaces', 'users',
        ['manager_id'], ['id'], ondelete='SET NULL'
    )

    # Add performance indexes for hierarchy fields
    op.create_index('ix_workspaces_parent_id', 'workspaces', ['parent_id'])
    op.create_index('ix_workspaces_manager_id', 'workspaces', ['manager_id'])
    op.create_index('ix_workspaces_type', 'workspaces', ['type'])

    # Update type field to be NOT NULL with default
    op.execute("UPDATE workspaces SET type = 'business_unit' WHERE type IS NULL")
    op.alter_column('workspaces', 'type', nullable=False, server_default='business_unit')

    # Add check constraint for valid workspace types
    op.create_check_constraint(
        'ck_workspace_type_valid',
        'workspaces',
        "type IN ('location', 'division', 'business_unit', 'department', 'team', 'function', 'cost_center')"
    )


def downgrade() -> None:
    # Remove check constraint
    op.drop_constraint('ck_workspace_type_valid', 'workspaces', type_='check')

    # Revert type field to nullable
    op.alter_column('workspaces', 'type', nullable=True, server_default=None)

    # Remove indexes
    op.drop_index('ix_workspaces_type', 'workspaces')
    op.drop_index('ix_workspaces_manager_id', 'workspaces')
    op.drop_index('ix_workspaces_parent_id', 'workspaces')

    # Remove foreign key constraints
    op.drop_constraint('fk_workspaces_manager_id', 'workspaces', type_='foreignkey')
    op.drop_constraint('fk_workspaces_parent_id', 'workspaces', type_='foreignkey')

    # Remove hierarchy columns
    op.drop_column('workspaces', 'annual_budget')
    op.drop_column('workspaces', 'manager_id')
    op.drop_column('workspaces', 'parent_id')
