"""Fix unique constraints for account-level roles

Revision ID: 54ca7665deb8
Revises: 6e45d8ff6030
Create Date: 2025-09-22 15:28:55.897073

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '54ca7665deb8'
down_revision: Union[str, None] = '6e45d8ff6030'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Drop the existing unique constraints that don't handle NULL workspace_id properly
    op.drop_constraint('uq_roles_account_workspace_slug', 'roles', type_='unique')
    op.drop_constraint('uq_roles_account_workspace_name', 'roles', type_='unique')

    # Create partial unique indexes for account-level roles (workspace_id IS NULL)
    op.create_index(
        'uq_roles_account_slug_null_workspace',
        'roles',
        ['account_id', 'slug'],
        unique=True,
        postgresql_where=sa.text('workspace_id IS NULL')
    )

    op.create_index(
        'uq_roles_account_name_null_workspace',
        'roles',
        ['account_id', 'name'],
        unique=True,
        postgresql_where=sa.text('workspace_id IS NULL')
    )

    # Create partial unique indexes for workspace-level roles (workspace_id IS NOT NULL)
    op.create_index(
        'uq_roles_workspace_slug',
        'roles',
        ['account_id', 'workspace_id', 'slug'],
        unique=True,
        postgresql_where=sa.text('workspace_id IS NOT NULL')
    )

    op.create_index(
        'uq_roles_workspace_name',
        'roles',
        ['account_id', 'workspace_id', 'name'],
        unique=True,
        postgresql_where=sa.text('workspace_id IS NOT NULL')
    )


def downgrade() -> None:
    # Drop the partial unique indexes
    op.drop_index('uq_roles_account_slug_null_workspace', table_name='roles')
    op.drop_index('uq_roles_account_name_null_workspace', table_name='roles')
    op.drop_index('uq_roles_workspace_slug', table_name='roles')
    op.drop_index('uq_roles_workspace_name', table_name='roles')

    # Recreate the original unique constraints
    op.create_unique_constraint('uq_roles_account_workspace_slug', 'roles', ['account_id', 'workspace_id', 'slug'])
    op.create_unique_constraint('uq_roles_account_workspace_name', 'roles', ['account_id', 'workspace_id', 'name'])